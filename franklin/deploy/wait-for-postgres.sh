#!/usr/bin/env bash
# Wait for postgres-prod to accept connections, then exit 0; give up after
# TRIES x INTERVAL seconds (default 60 x 2 s = 2 minutes) and exit 1.
#
# WHY (2026-11-30): mac-pro rebooted at 6:09 PM PT. postgres-prod's container
# started at 18:10:16 and this unit's single `pg_isready` ran at 18:10:18,
# before Postgres was accepting connections. It failed once, the unit had no
# retry, and the calendar stayed down until someone started it by hand. On a
# boot both start together, so a single check races the database. The gate
# itself stays (see franklin-radicale.service: without it a broken deployment
# and a secured one both answer 401): it now waits, bounded, instead of
# deciding on one sample.
#
# DOCKER / TRIES / INTERVAL are overridable only so tests can drive it.
set -uo pipefail

DOCKER="${DOCKER:-/usr/bin/docker}"
TRIES="${TRIES:-60}"
INTERVAL="${INTERVAL:-2}"

for ((i = 1; i <= TRIES; i++)); do
    if "${DOCKER}" exec postgres-prod pg_isready -h 127.0.0.1 -q 2>/dev/null; then
        [ "${i}" -gt 1 ] && echo "postgres-prod ready after ${i} checks"
        exit 0
    fi
    [ "${i}" -lt "${TRIES}" ] && sleep "${INTERVAL}"
done
echo "postgres-prod not accepting connections after ${TRIES} checks, ${INTERVAL} s apart; refusing to start" >&2
exit 1
