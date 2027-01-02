# Public landing page cleanup (2027-01-02)

The root README now serves visitors rather than duplicating build history and internal automation instructions. It retains the experimental-status warning, features, Android requirements, download locations, security guidance and license terms.

Exact snapshot metadata remains in SOURCE_REVISION.txt. The source-export script no longer rewrites the curated README. The existing synchronization check retains its machine-readable marker without rendering it on the landing page.

Verification: 149 repository tests passed; the CI test suite ran 234 tests successfully (2 skipped). The public source and workflows are unchanged by this documentation cleanup.
