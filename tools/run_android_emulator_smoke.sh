#!/usr/bin/env bash
set -euo pipefail

APK="candidate/dist/Humshri.apk"
SOURCE_REVISION="candidate/SOURCE_REVISION.txt"
REQUEST_METADATA="candidate/SMOKE_REQUEST.json"
SETUP_REPORT="candidate/EMULATOR_SETUP.json"

test -s "$APK"
test -s "$SOURCE_REVISION"
test -s "$REQUEST_METADATA"

write_setup_report() {
  python3 - "$SETUP_REPORT" "$1" "$2" <<'PY'
import json
import sys
from datetime import datetime, timezone

ready = sys.argv[3].lower() == "true"
payload = {
    "status": "incomplete",
    "phase": sys.argv[2],
    "settings_service_ready": ready,
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "note": "Diagnostic emitted by the trusted wrapper. The application smoke report is written separately by android_emulator_smoke.py."
}
with open(sys.argv[1], "w", encoding="utf-8") as stream:
    json.dump(payload, stream, indent=2)
    stream.write("\n")
PY
}

write_setup_report "starting" "false"

if ! timeout 60s adb -s emulator-5554 wait-for-device; then
  write_setup_report "adb_device_unavailable" "false"
  echo "::error::Android Emulator did not remain available to ADB after boot."
  exit 1
fi

settings_ready=false
for attempt in $(seq 1 30); do
  if adb -s emulator-5554 shell settings get global window_animation_scale >/dev/null 2>&1; then
    settings_ready=true
    break
  fi
  echo "Android settings service is not ready (attempt $attempt/30); waiting 10 seconds."
  sleep 10
done

if [[ "$settings_ready" == "true" ]]; then
  for setting in window_animation_scale transition_animation_scale animator_duration_scale; do
    if adb -s emulator-5554 shell settings put global "$setting" 0.0; then
      echo "Disabled animation setting: $setting"
    else
      echo "::warning::Could not set $setting; continuing because animation tuning is optional."
    fi
  done
  write_setup_report "settings_ready" "true"
else
  echo "::warning::Settings service did not become available within 300 seconds; continuing without animation tuning."
  write_setup_report "settings_service_unavailable" "false"
fi

write_setup_report "running_application_smoke" "$settings_ready"

exec python3 tools/android_emulator_smoke.py \
  --apk "$APK" \
  --application-id com.humshri.geckospike.publicbuild2 \
  --activity com.humshri.geckospike.HumshriBrowserActivity \
  --source-revision "$SOURCE_REVISION" \
  --request-metadata "$REQUEST_METADATA" \
  --report candidate/ANDROID_EMULATOR_SMOKE.json
