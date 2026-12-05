#!/bin/sh
cd "$(dirname "$0")" || exit 1
export NEEL_SUPERVISED=1
while :; do
  rm -f .restart
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
  code=$?
  [ -f .restart ] || exit $code
done
