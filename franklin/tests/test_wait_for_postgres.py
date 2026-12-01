"""franklin/deploy/wait-for-postgres.sh: the unit's Postgres gate waits, bounded.

2026-11-30: after a reboot the old single `pg_isready` ran 2 s after
postgres-prod's container started, failed, and the calendar stayed down. These
run the real script against a fake `docker` that answers from a counter.
"""
import os
import pathlib
import stat
import subprocess

DEPLOY = pathlib.Path(__file__).resolve().parents[1] / "deploy"
SCRIPT = DEPLOY / "wait-for-postgres.sh"
UNIT = DEPLOY / "franklin-radicale.service"

FAKE = """#!/bin/bash
echo "$*" >> "$CALLS"
n=$(($(cat "$COUNT" 2>/dev/null || echo 0) + 1)); echo "$n" > "$COUNT"
[ "$n" -ge "$READY_AT" ] && exit 0 || exit 2
"""


def run(tmp_path, ready_at, tries=5):
    docker = tmp_path / "docker"
    docker.write_text(FAKE)
    docker.chmod(docker.stat().st_mode | stat.S_IEXEC)
    env = {**os.environ, "DOCKER": str(docker), "TRIES": str(tries), "INTERVAL": "0",
           "CALLS": str(tmp_path / "calls"), "COUNT": str(tmp_path / "count"), "READY_AT": str(ready_at)}
    r = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True, env=env, timeout=30)
    calls = (tmp_path / "calls").read_text().splitlines() if (tmp_path / "calls").exists() else []
    return r, calls


def test_ready_at_once_is_one_check(tmp_path):
    r, calls = run(tmp_path, ready_at=1)
    assert r.returncode == 0 and calls == ["exec postgres-prod pg_isready -h 127.0.0.1 -q"]


def test_a_database_still_starting_is_waited_for(tmp_path):
    # the 2026-11-30 boot: not ready on the first check(s), ready a little later
    r, calls = run(tmp_path, ready_at=3)
    assert r.returncode == 0 and len(calls) == 3, (r.stdout, r.stderr, calls)
    assert "ready after 3 checks" in r.stdout


def test_never_ready_fails_after_the_bound(tmp_path):
    r, calls = run(tmp_path, ready_at=99, tries=4)
    assert r.returncode == 1 and len(calls) == 4, (r.returncode, calls)
    assert "refusing to start" in r.stderr


def test_the_unit_gates_on_the_wait_not_a_single_check():
    unit = UNIT.read_text()
    pre = [l for l in unit.splitlines() if l.startswith("ExecStartPre=")]
    assert "ExecStartPre=/home/Franklin/franklin-radicale/franklin/deploy/wait-for-postgres.sh" in pre
    assert not any("pg_isready" in l for l in pre), pre
    # the gate runs BEFORE compose up, after the config render
    assert pre[0].endswith("render-config.sh") and pre[1].endswith("wait-for-postgres.sh")
    # the start timeout covers the 2-minute wait plus `up --wait`
    t = int([l for l in unit.splitlines() if l.startswith("TimeoutStartSec=")][0].split("=")[1])
    assert t >= 120 + 300


def test_the_defaults_are_two_minutes():
    s = SCRIPT.read_text()
    assert 'TRIES="${TRIES:-60}"' in s and 'INTERVAL="${INTERVAL:-2}"' in s
    assert os.access(SCRIPT, os.X_OK)
