#!/usr/bin/env python3
"""Exercise the Android smoke wrapper with a fake ADB endpoint."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
WRAPPER = ROOT / "run_android_emulator_smoke.sh"


def run_case(*, wait_exit: int, settings_exit: int) -> tuple[subprocess.CompletedProcess[str], dict, dict | None, str]:
    with tempfile.TemporaryDirectory(prefix="humshri-smoke-wrapper-") as tmp:
        work = Path(tmp)
        bin_dir = work / "bin"
        candidate = work / "candidate"
        dist = candidate / "dist"
        tools = work / "tools"
        for directory in (bin_dir, dist, tools):
            directory.mkdir(parents=True, exist_ok=True)

        (dist / "Humshri.apk").write_bytes(b"mock-apk")
        (candidate / "SOURCE_REVISION.txt").write_text("mock-source\n", encoding="utf-8")
        (candidate / "SMOKE_REQUEST.json").write_text("{}\n", encoding="utf-8")
        adb_log = work / "adb.log"

        adb = bin_dir / "adb"
        adb.write_text(
            "#!/usr/bin/env bash\n"
            'printf "%s\\n" "$*" >> "$ADB_LOG"\n'
            'case "$*" in\n'
            '  *wait-for-device*) exit "$WAIT_FOR_DEVICE_EXIT" ;;\n'
            '  *"settings get"*) exit "$SETTINGS_GET_EXIT" ;;\n'
            "  *) exit 0 ;;\n"
            "esac\n",
            encoding="utf-8",
        )
        adb.chmod(0o755)

        (tools / "android_emulator_smoke.py").write_text(
            "import json, sys\n"
            "report = sys.argv[sys.argv.index('--report') + 1]\n"
            "with open(report, 'w', encoding='utf-8') as stream:\n"
            "    json.dump({'status': 'mock_pass'}, stream)\n",
            encoding="utf-8",
        )

        fake_seq = bin_dir / "seq"
        fake_seq.write_text("#!/bin/sh\nprintf '1 2\\n'\n", encoding="utf-8")
        fake_seq.chmod(0o755)
        fake_sleep = bin_dir / "sleep"
        fake_sleep.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        fake_sleep.chmod(0o755)

        env = os.environ.copy()
        env.update(
            PATH=f"{bin_dir}:{env.get('PATH', '')}",
            ADB_LOG=str(adb_log),
            WAIT_FOR_DEVICE_EXIT=str(wait_exit),
            SETTINGS_GET_EXIT=str(settings_exit),
        )
        result = subprocess.run(
            ["bash", str(WRAPPER)],
            cwd=work,
            env=env,
            text=True,
            capture_output=True,
            check=False,
            timeout=30,
        )

        setup_path = candidate / "EMULATOR_SETUP.json"
        setup = json.loads(setup_path.read_text(encoding="utf-8")) if setup_path.exists() else {}
        smoke_path = candidate / "ANDROID_EMULATOR_SMOKE.json"
        smoke = json.loads(smoke_path.read_text(encoding="utf-8")) if smoke_path.exists() else None
        log = adb_log.read_text(encoding="utf-8") if adb_log.exists() else ""
        return result, setup, smoke, log


def main() -> None:
    result, setup, smoke, log = run_case(wait_exit=0, settings_exit=0)
    assert result.returncode == 0, result.stderr + result.stdout
    assert setup.get("phase") == "running_application_smoke", setup
    assert setup.get("settings_service_ready") is True, setup
    assert smoke == {"status": "mock_pass"}, smoke
    assert "settings put global animator_duration_scale 0.0" in log, log

    result, setup, smoke, log = run_case(wait_exit=0, settings_exit=1)
    assert result.returncode == 0, result.stderr + result.stdout
    assert setup.get("phase") == "running_application_smoke", setup
    assert setup.get("settings_service_ready") is False, setup
    assert smoke == {"status": "mock_pass"}, smoke
    assert "settings put" not in log, log
    assert "continuing without animation tuning" in result.stdout, result.stdout

    result, setup, smoke, _ = run_case(wait_exit=1, settings_exit=0)
    assert result.returncode != 0, result
    assert setup.get("phase") == "adb_device_unavailable", setup
    assert smoke is None, smoke

    print("ANDROID_EMULATOR_WRAPPER_MOCK_TESTS=OK")


if __name__ == "__main__":
    main()
