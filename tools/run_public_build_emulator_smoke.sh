#!/usr/bin/env bash
set -euo pipefail

test -s dist/Humshri.apk
test -s SOURCE_REVISION.txt

exec python3 tools/android_emulator_smoke.py \
  --apk dist/Humshri.apk \
  --application-id com.humshri.geckospike.publicbuild2 \
  --activity com.humshri.geckospike.HumshriBrowserActivity \
  --source-revision SOURCE_REVISION.txt \
  --report dist/ANDROID_EMULATOR_SMOKE.json
