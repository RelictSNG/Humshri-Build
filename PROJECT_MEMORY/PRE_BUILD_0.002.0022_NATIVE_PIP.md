# Public validation build — Humshri 0.002.0022

Date: 2026-12-25

## Candidate
- Version name: 0.002.0022
- Version code: 25
- Package in this public validation build: com.humshri.geckospike.publicbuild
- Source revision: f78fc3330d7267f1ccc65ff483fa56fb6d6e06d8
- Change: synchronous Android PiP entry for the Home gesture, with Gecko compositor PiP-mode notification.
- The separate Gecko placement-token clone path remains for page-originated PiP.

## Validation boundary
- This workflow validates source synchronization, unit tests, Android compilation, APK metadata, signature and artifact packaging.
- It cannot prove PiP video rendering or OEM lifecycle behavior.
- Physical POCO X4 GT validation remains required before calling PiP fixed or promoting a release.

## Completed validation — 2026-12-25

- Workflow run #52 / ID: 51699263245 — SUCCESS.
- Source commit: f78fc3330d7267f1ccc65ff483fa56fb6d6e06d8.
- 36 unit tests passed across five suites; 0 failures/errors.
- APK metadata: package com.humshri.geckospike.publicbuild, versionName 0.002.0022, versionCode 25.
- APK size: 221,658,835 bytes.
- APK SHA-256: 3af36e4d534c0082318fce71cbf265c0842e682e729b714ff6506113ade4b703.
- Signing certificate SHA-256: ccdbff39fb2197e1c3d310df93340aaa90e400b13e3c5a962f01b707c9e00b15; matches validation runs #49 and #50.
- Artifact: Humshri-0.002.0022-native-pip (ID 17815251013).
- APK was extracted and checksum/ZIP integrity verified in the working container.
- Physical POCO X4 GT PiP acceptance is still pending.
