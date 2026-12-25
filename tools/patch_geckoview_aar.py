#!/usr/bin/env python3
"""Patch the GeckoView 163 PiP actor inside the published AAR's optimized omni.ja."""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import subprocess
import tempfile
import zipfile
import sys

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR / "vendor"))
from mozjarr import JarReader, JarWriter  # noqa: E402

GECKOVIEW_VERSION = "163.0.20261218090400"
EXPECTED_AAR_SHA256 = "64ca4b505cd9262a38b57977b068577a99c108d30c6cc2f62c31fb49173c44d6"
EXPECTED_OMNI_SHA256 = "786c5433ee0ea05ecf3a0db3233b272cd7623c82f5e8364d244ff9ef7feaa203"
EXPECTED_ACTOR_SHA256 = "0493dffc7da44f0d7d026cb78cc7dd865b55fa0daa8f9b1d9f7026efe205f961"
OMNI_PATH = "assets/omni.ja"
ACTOR_PATH = "moz-src/toolkit/actors/PictureInPictureChild.sys.mjs"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_info(path: pathlib.Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            result[key.strip()] = value.strip()
    return result


def verify_apk(apk_path: pathlib.Path, info_path: pathlib.Path) -> None:
    info = read_info(info_path)
    expected_actor = info.get("actor_patched_sha256")
    if not expected_actor:
        raise RuntimeError("GECKOVIEW_PATCH_INFO.txt has no actor_patched_sha256")
    with zipfile.ZipFile(apk_path) as apk:
        names = apk.namelist()
        if OMNI_PATH not in names:
            raise RuntimeError(f"Built APK does not contain {OMNI_PATH}")
        omni = apk.read(OMNI_PATH)
    with tempfile.TemporaryDirectory(prefix="humshri-apk-omni-") as temp:
        omni_file = pathlib.Path(temp) / "omni.ja"
        omni_file.write_bytes(omni)
        jar = JarReader(file=str(omni_file))
        actor = jar[ACTOR_PATH].read()
    actual_actor = sha256(actor)
    if actual_actor != expected_actor:
        raise RuntimeError(
            "Built APK resolved an unpatched/different GeckoView actor: "
            f"expected={expected_actor} actual={actual_actor}"
        )
    print(f"APK_GECKOVIEW_ACTOR_SHA256={actual_actor}")
    print("APK_CONTAINS_PATCHED_GECKOVIEW_ACTOR=PASS")


def patch_aar(
    aar_path: pathlib.Path,
    patch_path: pathlib.Path,
    output_path: pathlib.Path,
    info_path: pathlib.Path,
) -> None:
    original_aar = aar_path.read_bytes()
    aar_sha = sha256(original_aar)
    if aar_sha != EXPECTED_AAR_SHA256:
        raise RuntimeError(
            f"Unexpected GeckoView AAR: expected {EXPECTED_AAR_SHA256}, got {aar_sha}"
        )

    with zipfile.ZipFile(aar_path) as aar:
        names = aar.namelist()
        if names.count(OMNI_PATH) != 1:
            raise RuntimeError(f"Expected exactly one {OMNI_PATH} in AAR")
        original_omni = aar.read(OMNI_PATH)

    original_omni_sha = sha256(original_omni)
    if original_omni_sha != EXPECTED_OMNI_SHA256:
        raise RuntimeError(
            f"Unexpected GeckoView omnijar: expected {EXPECTED_OMNI_SHA256}, got {original_omni_sha}"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="humshri-geckoview-patch-") as temp:
        temp_dir = pathlib.Path(temp)
        original_omni_path = temp_dir / "omni-original.ja"
        patched_omni_path = temp_dir / "omni-patched.ja"
        original_omni_path.write_bytes(original_omni)

        jar = JarReader(file=str(original_omni_path))
        if not jar.is_optimized:
            raise RuntimeError("GeckoView omnijar is not in the expected optimized layout")
        if ACTOR_PATH not in jar.entries:
            raise RuntimeError(f"PiP actor missing from omnijar: {ACTOR_PATH}")
        if len(jar.entries) != 5007:
            raise RuntimeError(f"Unexpected omnijar entry count: {len(jar.entries)}")

        original_actor = jar[ACTOR_PATH].read()
        actor_sha = sha256(original_actor)
        if actor_sha != EXPECTED_ACTOR_SHA256:
            raise RuntimeError(
                f"Unexpected GeckoView PiP actor: expected {EXPECTED_ACTOR_SHA256}, got {actor_sha}"
            )

        actor_file = temp_dir / ACTOR_PATH
        actor_file.parent.mkdir(parents=True, exist_ok=True)
        actor_file.write_bytes(original_actor)
        patch_result = subprocess.run(
            [
                "patch",
                "--batch",
                "--forward",
                "--fuzz=0",
                "-p1",
                "-i",
                str(patch_path.resolve()),
            ],
            cwd=temp_dir,
            check=False,
            capture_output=True,
            text=True,
        )
        if patch_result.returncode != 0:
            raise RuntimeError(
                "Exact GeckoView actor patch did not apply:\n"
                + patch_result.stdout
                + patch_result.stderr
            )
        patched_actor = actor_file.read_bytes()
        patched_actor_sha = sha256(patched_actor)
        if b"requestVideoFrameCallback" not in patched_actor:
            raise RuntimeError("Patched actor does not contain the first-frame callback")
        if b"await Promise.all" not in patched_actor:
            raise RuntimeError("Patched actor does not await clone and first-frame readiness")

        preload = list(jar.entries.keys())
        if jar.last_preloaded:
            preload = preload[: preload.index(jar.last_preloaded) + 1]

        with JarWriter(
            file=str(patched_omni_path),
            compress=jar.compression,
            compress_level=9,
            force_optimize=True,
        ) as writer:
            for entry in jar:
                data = patched_actor if entry.filename == ACTOR_PATH else entry
                writer.add(entry.filename, data, compress=entry.compress)
            if preload:
                writer.preload(preload)

        # Verify every decompressed entry, original order, and preload boundary.
        original_reader = JarReader(file=str(original_omni_path))
        patched_reader = JarReader(file=str(patched_omni_path))
        if not patched_reader.is_optimized:
            raise RuntimeError("Patched omnijar lost its optimized layout")
        if list(patched_reader.entries.keys()) != list(original_reader.entries.keys()):
            raise RuntimeError("Omnijar entry order changed")
        if patched_reader.last_preloaded != original_reader.last_preloaded:
            raise RuntimeError("Omnijar preload boundary changed")
        for name in original_reader.entries:
            expected = (
                patched_actor if name == ACTOR_PATH else original_reader[name].read()
            )
            if sha256(patched_reader[name].read()) != sha256(expected):
                raise RuntimeError(f"Omnijar round-trip mismatch: {name}")

        patched_omni = patched_omni_path.read_bytes()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(aar_path) as source, zipfile.ZipFile(output_path, "w") as target:
            target.comment = source.comment
            for entry_info in source.infolist():
                data = (
                    patched_omni
                    if entry_info.filename == OMNI_PATH
                    else source.read(entry_info.filename)
                )
                target.writestr(entry_info, data)

        # Verify AAR integrity and prove all non-omnijar AAR entries are unchanged.
        with zipfile.ZipFile(aar_path) as source, zipfile.ZipFile(output_path) as target:
            bad_entry = target.testzip()
            if bad_entry:
                raise RuntimeError(f"Patched AAR ZIP CRC failed at {bad_entry}")
            if source.namelist() != target.namelist():
                raise RuntimeError("AAR entry order changed")
            for name in source.namelist():
                if name == OMNI_PATH:
                    continue
                if source.read(name) != target.read(name):
                    raise RuntimeError(f"Non-omnijar AAR entry changed: {name}")
            final_omni = target.read(OMNI_PATH)

        final_omni_path = temp_dir / "omni-final.ja"
        final_omni_path.write_bytes(final_omni)
        final_reader = JarReader(file=str(final_omni_path))
        if sha256(final_reader[ACTOR_PATH].read()) != patched_actor_sha:
            raise RuntimeError("Patched actor was not preserved in the final AAR")

    info_lines = [
        f"geckoview_version={GECKOVIEW_VERSION}",
        f"aar_original_sha256={aar_sha}",
        f"omni_original_sha256={original_omni_sha}",
        f"omni_patched_sha256={sha256(patched_omni)}",
        f"actor_original_sha256={actor_sha}",
        f"actor_patched_sha256={patched_actor_sha}",
        f"patch_sha256={sha256(patch_path.read_bytes())}",
        "omni_entry_count=5007",
        f"omni_preload_last={jar.last_preloaded}",
        f"aar_patched_sha256={sha256(output_path.read_bytes())}",
        "all_omni_entries_verified=PASS",
        "omni_preload_boundary_preserved=PASS",
        "aar_zip_crc=PASS",
        "all_non_omni_aar_entries_unchanged=PASS",
    ]
    info_path.write_text("\n".join(info_lines) + "\n", encoding="utf-8")
    print("\n".join(info_lines))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--aar", type=pathlib.Path)
    parser.add_argument("--patch", type=pathlib.Path)
    parser.add_argument("--out", type=pathlib.Path)
    parser.add_argument("--info", type=pathlib.Path, required=True)
    parser.add_argument("--verify-apk", type=pathlib.Path)
    args = parser.parse_args()

    if args.verify_apk:
        verify_apk(args.verify_apk, args.info)
        return
    if not args.aar or not args.patch or not args.out:
        parser.error("--aar, --patch, and --out are required unless --verify-apk is used")
    patch_aar(args.aar, args.patch, args.out, args.info)


if __name__ == "__main__":
    main()
