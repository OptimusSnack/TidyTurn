#!/bin/bash
# Start this TidyTurn candidate on its own port with its own data folder.
# Port 8765 and data/ beside this file.
# Stop it with Control-C in the window it opened, or: ./start.sh stop
cd "$(dirname "$0")" || exit 1
PIDFILE="data/server.pid"

if [ "$1" = "stop" ]; then
  if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    kill "$(cat "$PIDFILE")" && echo "TidyTurn stopped."
  else
    echo "TidyTurn is not running."
  fi
  rm -f "$PIDFILE"
  exit 0
fi

if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "TidyTurn is already running at http://127.0.0.1:8765/"
  exit 0
fi

mkdir -p data
nohup python3 -m tidyturn.server --no-browser --port 8765 --data-dir data > data/server.log 2>&1 &
echo $! > "$PIDFILE"
sleep 1
if kill -0 "$(cat "$PIDFILE")" 2>/dev/null && grep -q "running" data/server.log; then
  echo "TidyTurn is running at http://127.0.0.1:8765/ (log: data/server.log)."
  open "http://127.0.0.1:8765/" 2>/dev/null
else
  echo "TidyTurn could not start. See data/server.log:"; cat data/server.log; rm -f "$PIDFILE"; exit 1
fi
