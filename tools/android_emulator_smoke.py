#!/usr/bin/env python3
"""Install and launch the exact Humshri APK on an Android emulator.

This is a startup/UI smoke test only. It does not certify media playback,
Picture-in-Picture rendering, OEM lifecycle behavior, or physical-device performance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import time
from datetime import datetime, timezone


FATAL_PATTERNS = (
    "FATAL EXCEPTION",
    "Fatal signal",
    "ANR in ",
)


def run(command: list[str], *, timeout: int = 30, check: bool = True) -> str:
    try:
        result = subprocess.run(
            command,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        output = error.stdout if error.stdout is not None else error.output
        if isinstance(output, bytes):
            output = output.decode("utf-8", errors="replace")
        output = output or ""
        raise RuntimeError(
            f"Command timed out after {timeout}s: {' '.join(command)}\n"
            f"Captured output:\n{output[-5000:]}"
        ) from error
    if check and result.returncode != 0:
        raise RuntimeError(
            f"Command failed ({result.returncode}): {' '.join(command)}\n"
            f"{result.stdout[-5000:]}"
        )
    return result.stdout.strip()


def adb(*args: str, timeout: int = 30, check: bool = True) -> str:
    return run(["adb", *args], timeout=timeout, check=check)


def sha256(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_source_revision(path: pathlib.Path | None) -> dict[str, str]:
    if path is None or not path.is_file():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def wait_for_boot(timeout_seconds: int = 120) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if adb("shell", "getprop", "sys.boot_completed", check=False).strip() == "1":
            return
        time.sleep(2)
    raise RuntimeError("Android emulator did not finish booting within 120 seconds")


def wait_for_process(package: str, timeout_seconds: int = 45) -> str:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        pid = adb("shell", "pidof", package, check=False).strip()
        if pid:
            return pid.split()[0]
        time.sleep(1)
    raise RuntimeError(f"Application process did not appear: {package}")


def visible_ui_text() -> str:
    dump = adb(
        "shell",
        "uiautomator",
        "dump",
        "/sdcard/humshri-window.xml",
        timeout=30,
        check=False,
    )
    if "dumped to" not in dump.lower() and "window hierarchy" not in dump.lower():
        # Some platform builds print the destination to stderr, which adb merges
        # into stdout. Read the file as the authoritative result either way.
        pass
    return adb("shell", "cat", "/sdcard/humshri-window.xml", timeout=15, check=False)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apk", required=True, type=pathlib.Path)
    parser.add_argument("--application-id", required=True)
    parser.add_argument("--activity", required=True, help="Fully-qualified Activity class")
    parser.add_argument("--source-revision", type=pathlib.Path)
    parser.add_argument("--request-metadata", type=pathlib.Path)
    parser.add_argument("--report", type=pathlib.Path, default=pathlib.Path("ANDROID_EMULATOR_SMOKE.json"))
    args = parser.parse_args()

    report: dict[str, object] = {
        "status": "failed",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "application_id": args.application_id,
        "activity": args.activity,
        "apk": str(args.apk),
    }
    try:
        if not args.apk.is_file() or args.apk.stat().st_size == 0:
            raise RuntimeError(f"APK is missing or empty: {args.apk}")
        report["apk_sha256"] = sha256(args.apk)
        report["apk_size_bytes"] = args.apk.stat().st_size
        report.update(read_source_revision(args.source_revision))
        if args.request_metadata:
            if not args.request_metadata.is_file():
                raise RuntimeError(f"Smoke request metadata is missing: {args.request_metadata}")
            request = json.loads(args.request_metadata.read_text(encoding="utf-8"))
            report["smoke_request"] = request
            expected_hash = request.get("expected_apk_sha256")
            request_id = request.get("request_id")
            build_run_id = request.get("build_run_id")
            if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", request_id):
                raise RuntimeError("Smoke request contains an invalid request_id")
            if not isinstance(build_run_id, int) or isinstance(build_run_id, bool) or build_run_id < 1:
                raise RuntimeError("Smoke request contains an invalid build_run_id")
            if not isinstance(expected_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
                raise RuntimeError("Smoke request contains an invalid expected_apk_sha256")
            if report["apk_sha256"] != expected_hash:
                raise RuntimeError(
                    f"APK SHA-256 mismatch: expected {expected_hash}, got {report['apk_sha256']}"
                )

        wait_for_boot()
        report["emulator_api"] = adb("shell", "getprop", "ro.build.version.sdk")
        report["emulator_abi"] = adb("shell", "getprop", "ro.product.cpu.abi")
        report["native_bridge"] = adb("shell", "getprop", "ro.dalvik.vm.native.bridge", check=False)

        adb("logcat", "-c")
        report["install_timeout_seconds"] = 300
        install_output = adb("install", "-r", str(args.apk), timeout=300)
        report["install"] = install_output
        adb("shell", "am", "force-stop", args.application_id, check=False)
        start_output = adb(
            "shell",
            "am",
            "start",
            "-W",
            "-n",
            f"{args.application_id}/{args.activity}",
            timeout=60,
        )
        report["activity_start"] = start_output

        pid = wait_for_process(args.application_id)
        report["process_id"] = pid

        required_markers = ("Humshri", "Поиск или адрес сайта")
        ui_dump = ""
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            ui_dump = visible_ui_text()
            if all(marker in ui_dump for marker in required_markers):
                break
            time.sleep(3)
        missing = [marker for marker in required_markers if marker not in ui_dump]
        if missing:
            raise RuntimeError(
                "Home screen did not expose expected accessibility text: "
                + ", ".join(missing)
                + f"\nUI hierarchy: {ui_dump[-5000:]}"
            )

        # A second process check catches immediate startup crashes after the first frame.
        time.sleep(5)
        current_pid = adb("shell", "pidof", args.application_id, check=False).strip()
        if not current_pid:
            raise RuntimeError("Application process exited after showing the home screen")

        app_log = adb("logcat", "-d", f"--pid={current_pid.split()[0]}", timeout=30, check=False)
        fatal = [line for line in app_log.splitlines() if any(p in line for p in FATAL_PATTERNS)]
        if fatal:
            raise RuntimeError("Fatal app log entries detected:\n" + "\n".join(fatal[-20:]))

        report["home_screen_markers"] = list(required_markers)
        report["fatal_log_entries"] = 0
        report["status"] = "passed"
        print(
            "ANDROID_EMULATOR_SMOKE=PASS "
            f"package={args.application_id} api={report['emulator_api']} "
            f"abi={report['emulator_abi']} apk_sha256={report['apk_sha256']}"
        )
        return 0
    except Exception as error:  # noqa: BLE001 - preserve failure in the report artifact
        report["error"] = str(error)
        print(f"ANDROID_EMULATOR_SMOKE=FAIL {error}", file=sys.stderr)
        return 1
    finally:
        report["completed_at"] = datetime.now(timezone.utc).isoformat()
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    raise SystemExit(main())
