from __future__ import annotations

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


if __name__ == "__main__":
    unittest.main()
