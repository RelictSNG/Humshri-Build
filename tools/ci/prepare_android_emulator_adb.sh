#!/usr/bin/env bash
set -euo pipefail

SDK_ROOT="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}"
if [[ -z "$SDK_ROOT" ]]; then
  echo "::error::ANDROID_HOME and ANDROID_SDK_ROOT are both unset"
  exit 1
fi

ADB="$SDK_ROOT/platform-tools/adb"
if [[ ! -x "$ADB" ]]; then
  echo "::error::ADB executable is missing: $ADB"
  exit 1
fi

echo "ADB executable: $ADB"
"$ADB" version

# The pinned emulator action assumes an ADB server is already reachable.
# Start a clean server after SDK installation and before the emulator process.
"$ADB" kill-server || true
"$ADB" start-server
"$ADB" devices -l
echo "ADB_SERVER_READY=1"
