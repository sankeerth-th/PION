#!/usr/bin/env bash
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT" || exit 1

echo "Local PO Invoice Checker is starting..."
echo "This app runs locally only."
echo "Do not close this window while using the app."

bash "$ROOT/scripts/setup_and_run_mac.sh"
STATUS=$?

if [ "$STATUS" -ne 0 ]; then
  echo
  echo "Startup failed. Review the messages above or logs/setup.log."
  read -r -p "Press Enter to close this window..."
fi

exit "$STATUS"
