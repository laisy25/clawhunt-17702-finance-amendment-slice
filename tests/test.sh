#!/bin/bash
set -u

mkdir -p /logs/verifier
rm -f /logs/verifier/reward.txt

python -I -S /tests/run_verifier.py > /logs/verifier/verifier.log 2>&1
status=$?

if [ "$status" -eq 0 ]; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi

cat /logs/verifier/verifier.log
exit 0
