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
    def test_kvm_permissions_are_enabled_before_emulator_without_tcg_fallback(self) -> None:
        from pathlib import Path

        workflow = Path(".github/workflows/public-build.yml").read_text(encoding="utf-8")
        kvm_step = workflow.index("Enable KVM access for Android Emulator")
        smoke_step = workflow.index("Smoke-test the signed APK on Android API 35")
        self.assertLess(kvm_step, smoke_step)
        kvm_block = workflow[kvm_step:smoke_step]
        self.assertIn('KERNEL=="kvm", GROUP="kvm", MODE="0666"', kvm_block)
        self.assertIn("sudo udevadm trigger --name-match=kvm", kvm_block)
        self.assertIn("test -r /dev/kvm", kvm_block)
        self.assertIn("test -w /dev/kvm", kvm_block)

        smoke_block = workflow[smoke_step:]
        self.assertNotIn("ANDROID_I_WANT_MY_TCG", smoke_block)
        self.assertNotIn("disable-linux-hw-accel: true", smoke_block)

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
