from __future__ import annotations

import re
import subprocess
import unittest
from unittest.mock import patch

from tools.android_emulator_smoke import run


class SmokeCommandTests(unittest.TestCase):
    def test_timeout_includes_partial_command_output(self) -> None:
        error = subprocess.TimeoutExpired(
            ["adb", "install", "Humshri.apk"],
            timeout=300,
            output=b"Performing Streamed Install\n[ 70%] copying",
        )
        with patch("subprocess.run", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "timed out after 300s") as raised:
                run(["adb", "install", "Humshri.apk"], timeout=300)
        self.assertIn("Performing Streamed Install", str(raised.exception))
        self.assertIn("[ 70%] copying", str(raised.exception))

    def test_nonzero_command_includes_captured_output(self) -> None:
        completed = subprocess.CompletedProcess(
            ["adb", "install", "Humshri.apk"],
            1,
            stdout="INSTALL_FAILED_INVALID_APK",
        )
        with patch("subprocess.run", return_value=completed):
            with self.assertRaisesRegex(RuntimeError, "INSTALL_FAILED_INVALID_APK"):
                run(["adb", "install", "Humshri.apk"], timeout=300)


class PublicBuildWorkflowContractTests(unittest.TestCase):
    def test_tcg_opt_in_is_explicit_for_hosted_linux_emulator(self) -> None:
        from pathlib import Path

        workflow = Path(".github/workflows/public-build.yml").read_text(encoding="utf-8")
        smoke_step = workflow.split("Smoke-test the signed APK on Android API 35", 1)[1]
        self.assertRegex(
            smoke_step,
            re.compile(r'(?m)^        env:\\n          ANDROID_I_WANT_MY_TCG: "yes"\\n        with:
    def test_public_build_uses_single_line_wrapper_with_dist_layout(self) -> None:
        from pathlib import Path

        workflow = Path(".github/workflows/public-build.yml").read_text(encoding="utf-8")
        smoke_step = workflow.split("Smoke-test the signed APK on Android API 35", 1)[1]
        self.assertIn("script: bash tools/run_public_build_emulator_smoke.sh", smoke_step)
        self.assertNotIn("script: |", smoke_step)

        wrapper = Path("tools/run_public_build_emulator_smoke.sh").read_text(encoding="utf-8")
        self.assertIn("--apk dist/Humshri.apk", wrapper)
        self.assertIn("--source-revision SOURCE_REVISION.txt", wrapper)
        self.assertIn("--report dist/ANDROID_EMULATOR_SMOKE.json", wrapper)


if __name__ == "__main__":
    unittest.main()
),
        )
        self.assertNotRegex(
            smoke_step,
            re.compile(r'(?m)^          env:\\n            ANDROID_I_WANT_MY_TCG:'),
        )

    def test_public_build_uses_single_line_wrapper_with_dist_layout(self) -> None:
        from pathlib import Path

        workflow = Path(".github/workflows/public-build.yml").read_text(encoding="utf-8")
        smoke_step = workflow.split("Smoke-test the signed APK on Android API 35", 1)[1]
        self.assertIn("script: bash tools/run_public_build_emulator_smoke.sh", smoke_step)
        self.assertNotIn("script: |", smoke_step)

        wrapper = Path("tools/run_public_build_emulator_smoke.sh").read_text(encoding="utf-8")
        self.assertIn("--apk dist/Humshri.apk", wrapper)
        self.assertIn("--source-revision SOURCE_REVISION.txt", wrapper)
        self.assertIn("--report dist/ANDROID_EMULATOR_SMOKE.json", wrapper)


if __name__ == "__main__":
    unittest.main()
