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
