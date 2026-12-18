#!/bin/bash
# Reward channel is sealed before any agent-authored code runs.
set -uo pipefail

mkdir -p /logs/verifier
chmod 0700 /logs/verifier
rm -f /logs/verifier/reward.json /logs/verifier/reward.txt

export PYTHONPATH="/tests:${PYTHONPATH:-}"
export PYTHONDONTWRITEBYTECODE=1

cd /tests || exit 1
python -m verify.run --workspace /app --logs /logs --tests /tests
status=$?

if [ "$status" -ne 0 ]; then
    echo "verifier failed with status $status" >&2
    exit "$status"
fi

test -s /logs/verifier/reward.json || exit 1
chmod 0644 /logs/verifier/reward.json
exit 0
