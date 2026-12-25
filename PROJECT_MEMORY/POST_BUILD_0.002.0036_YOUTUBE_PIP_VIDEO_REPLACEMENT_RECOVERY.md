# POST-BUILD 0.002.0036 — YouTube PiP video-element replacement recovery

- Final private source commit: 331bbec63055ab0cf563d0ca6813dd5d63436f59
- VersionName: 0.002.0036
- versionCode: 39
- Public workflow: run #61, ID 51775484025
- Workflow URL: https://github.com/RelictSNG/Humshri-Build/actions/runs/51775484025
- Result: success; Gradle BUILD SUCCESSFUL in 3m 42s.
- Tests: 41 passed, 0 failures, 0 errors, 0 skipped.
- Package ID: com.humshri.geckospike.publicbuild2
- APK size: 221,679,361 bytes
- APK SHA-256: d410f8dfaa7ca4210536cfa9573d188092a7b0dbf29e5a0e7a05495a78e12919
- Signing certificate SHA-256: ad962cfc3c83092eb9446a9cbe96d1d43f40077bf058fb43473eebf43b081a80
- Artifact ID: 17844923186
- Artifact name: Humshri-61-331bbec63055ab0cf563d0ca6813dd5d63436f59

The APK implements a bounded 5-second recovery when Gecko exits PiP because YouTube replaces the active video element. It waits for the replacement video's top-level video_playing event, requests a fresh Gecko PiP token, and swaps the clone in the existing Android PiP window. Manual close and timeout retain normal cleanup.

Physical POCO X4 GT validation is still pending. CI success does not prove that the PiP bug is fixed.
