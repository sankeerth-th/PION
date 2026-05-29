#!/usr/bin/env bash
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT" || exit 1

echo "Local PO Invoice Checker is starting..."
echo "This app runs locally only."
echo "Do not close this window while using the app."

bash "$ROOT/scripts/setup_and_run_linux.sh"
STATUS=$?

if [ "$STATUS" -ne 0 ]; then
  echo
  echo "Startup failed. Review the messages above or logs/setup.log."
  if [ -t 0 ]; then
    read -r -p "Press Enter to close this window..."
  fi
fi

exit "$STATUS"
