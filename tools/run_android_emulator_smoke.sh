#!/usr/bin/env bash
set -euo pipefail

test -s candidate/dist/Humshri.apk
test -s candidate/SOURCE_REVISION.txt
test -s candidate/SMOKE_REQUEST.json

exec python3 tools/android_emulator_smoke.py \
  --apk candidate/dist/Humshri.apk \
  --application-id com.humshri.geckospike.publicbuild2 \
  --activity com.humshri.geckospike.HumshriBrowserActivity \
  --source-revision candidate/SOURCE_REVISION.txt \
  --request-metadata candidate/SMOKE_REQUEST.json \
  --report candidate/ANDROID_EMULATOR_SMOKE.json
