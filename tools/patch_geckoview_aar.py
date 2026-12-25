#!/usr/bin/env python3
"""Patch the GeckoView 163 PiP actor inside the published AAR's optimized omni.ja."""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import shutil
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
EXPECTED_PATCHED_ACTOR_SHA256 = "bbdee0027eca3b7d4fc58833723587f7864f579645979cad8a5823481c6207a9"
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


def apply_actor_patch(original_actor: bytes) -> bytes:
    text = original_actor.decode("utf-8")
    replacements = [
        (
            """  async closePictureInPicture({ reason }) {
    let video = this.getWeakVideo();""",
            """  async closePictureInPicture({ reason }) {
    if (this.frameReadyReject) {
      this.frameReadyReject(new Error(`PiP closed before first frame: ${reason}`));
    }
    if (this.lastFrameFreeze) {
      this.lastFrameFreeze();
    }
    if (this.lastFrameCleanup) {
      this.lastFrameCleanup();
    }
    let video = this.getWeakVideo();""",
            "closePictureInPicture cancellation hook",
        ),
        (
            """    this.setTextTrackFontSize();

    originatingVideo.cloneElementVisually(playerVideo);""",
            """    this.setTextTrackFontSize();

    // Snapshot the real source video: Gecko's visual-clone target has no media
    // readyState, so Canvas 2D cannot draw from playerVideo. A cross-origin
    // canvas may be tainted, but remains displayable.
    const snapshotCanvas = doc.createElement("canvas");
    const snapshotContext = snapshotCanvas.getContext("2d", { alpha: false });
    snapshotCanvas.setAttribute("aria-hidden", "true");
    snapshotCanvas.style.cssText =
      "position:absolute;top:0;left:0;width:100vw;height:100vh;" +
      "object-fit:contain;object-position:center;background:#000;" +
      "z-index:1;pointer-events:none;display:none;";
    doc.body.insertBefore(snapshotCanvas, textTracks);

    let snapshotFrozen = false;
    let snapshotVisible = false;
    let snapshotHasFrame = false;
    let snapshotDisposed = false;
    let snapshotFrameCallbackId = null;
    let lastSnapshotAt = -Infinity;

    const showLastFrame = () => {
      snapshotFrozen = true;
      if (snapshotHasFrame) {
        snapshotCanvas.style.display = "block";
        snapshotVisible = true;
      }
    };
    const resumeLastFrame = () => {
      snapshotFrozen = false;
    };
    const captureLastFrame = now => {
      if (snapshotDisposed) {
        return;
      }
      if (
        !snapshotFrozen &&
        snapshotContext &&
        originatingVideo.readyState >= 2 &&
        originatingVideo.videoWidth > 0 &&
        originatingVideo.videoHeight > 0 &&
        now - lastSnapshotAt >= 250
      ) {
        const sourceWidth = originatingVideo.videoWidth;
        const sourceHeight = originatingVideo.videoHeight;
        const scale = Math.min(1, 960 / Math.max(sourceWidth, sourceHeight));
        const width = Math.max(1, Math.round(sourceWidth * scale));
        const height = Math.max(1, Math.round(sourceHeight * scale));
        try {
          if (snapshotCanvas.width !== width || snapshotCanvas.height !== height) {
            snapshotCanvas.width = width;
            snapshotCanvas.height = height;
          }
          snapshotContext.drawImage(originatingVideo, 0, 0, width, height);
          snapshotHasFrame = true;
          lastSnapshotAt = now;
          if (snapshotVisible) {
            snapshotCanvas.style.display = "none";
            snapshotVisible = false;
          }
        } catch (error) {
          // Do not read back or export pixels; tainted canvases can still be shown.
        }
      }
      if (!snapshotDisposed && typeof playerVideo.requestVideoFrameCallback === "function") {
        try {
          snapshotFrameCallbackId = playerVideo.requestVideoFrameCallback(captureLastFrame);
        } catch (error) {
          snapshotFrameCallbackId = null;
        }
      }
    };
    const cleanupLastFrame = () => {
      if (snapshotDisposed) {
        return;
      }
      snapshotDisposed = true;
      if (
        snapshotFrameCallbackId !== null &&
        typeof playerVideo.cancelVideoFrameCallback === "function"
      ) {
        try {
          playerVideo.cancelVideoFrameCallback(snapshotFrameCallbackId);
        } catch (error) {}
        snapshotFrameCallbackId = null;
      }
      originatingVideo.removeEventListener("emptied", showLastFrame);
      originatingVideo.removeEventListener("error", showLastFrame);
      originatingVideo.removeEventListener("playing", resumeLastFrame);
      if (this.lastFrameFreeze === showLastFrame) {
        this.lastFrameFreeze = null;
      }
      if (this.lastFrameCleanup === cleanupLastFrame) {
        this.lastFrameCleanup = null;
      }
    };
    this.lastFrameFreeze = showLastFrame;
    this.lastFrameCleanup = cleanupLastFrame;
    originatingVideo.addEventListener("emptied", showLastFrame);
    originatingVideo.addEventListener("error", showLastFrame);
    originatingVideo.addEventListener("playing", resumeLastFrame);

    // The clone promise for decoder-backed video confirms that its secondary
    // VideoFrameContainer is installed, not that the target has received a frame.
    // Register the target callback first and make setupPlayer resolve only after
    // both milestones have completed.
    let frameCallbackId = null;
    let frameTimeoutId = null;
    let rejectFirstFrame = null;
    const firstFramePromise = new Promise((resolve, reject) => {
      const cleanup = () => {
        if (frameTimeoutId !== null) {
          this.contentWindow.clearTimeout(frameTimeoutId);
          frameTimeoutId = null;
        }
        if (frameCallbackId !== null) {
          if (typeof playerVideo.cancelVideoFrameCallback === "function") {
            playerVideo.cancelVideoFrameCallback(frameCallbackId);
          }
          frameCallbackId = null;
        }
        if (this.frameReadyReject === rejectFirstFrame) {
          this.frameReadyReject = null;
        }
      };
      rejectFirstFrame = error => {
        cleanup();
        reject(error);
      };
      this.frameReadyReject = rejectFirstFrame;
      frameTimeoutId = this.contentWindow.setTimeout(() => {
        rejectFirstFrame(new Error("Timed out waiting for first PiP video frame"));
      }, 5000);
      if (typeof playerVideo.requestVideoFrameCallback !== "function") {
        rejectFirstFrame(
          new Error("requestVideoFrameCallback is unavailable on PiP target")
        );
        return;
      }
      try {
        frameCallbackId = playerVideo.requestVideoFrameCallback((...frame) => {
          frameCallbackId = null;
          captureLastFrame(frame[0]);
          cleanup();
          resolve(frame[1]);
        });
      } catch (error) {
        rejectFirstFrame(error);
      }
    });
    firstFramePromise.catch(() => undefined);

    let clonePromise;
    try {
      clonePromise = originatingVideo.cloneElementVisually(playerVideo);
    } catch (error) {
      rejectFirstFrame(error);
      throw error;
    }""",
            "first-frame promise and visual clone await",
        ),
        (
            """    this.contentWindow.addEventListener(
      "unload",
      () => {
        let v = this.getWeakVideo();
        if (v) {
          this.untrackOriginatingVideo(v);
          v.stopCloningElementVisually();
        }
        this.weakVideo = null;
      },
      { once: true }
    );""",
            """    this.contentWindow.addEventListener(
      "unload",
      () => {
        let v = this.getWeakVideo();
        if (v) {
          this.untrackOriginatingVideo(v);
          v.stopCloningElementVisually();
        }
        this.weakVideo = null;
      },
      { once: true }
    );

    try {
      await Promise.all([clonePromise, firstFramePromise]);
    } catch (error) {
      if (this.frameReadyReject) {
        this.frameReadyReject(error);
      }
      throw error;
    }""",
            "setupPlayer readiness barrier",
        ),
        (
            """    this.stylePlayerVideo(originatingVideo, playerVideo);

    this.onCueChange = this.onCueChange.bind(this);""",
            """    this.stylePlayerVideo(originatingVideo, playerVideo);
    snapshotCanvas.style.transform = playerVideo.style.transform;
    snapshotCanvas.style.transformOrigin = playerVideo.style.transformOrigin;
    snapshotCanvas.style.objectFit = playerVideo.style.objectFit || "contain";
    snapshotCanvas.style.objectPosition = playerVideo.style.objectPosition || "center";

    this.onCueChange = this.onCueChange.bind(this);""",
            "copy playerVideo styles to snapshot",
        ),
        (
            """    this.contentWindow.addEventListener(
      "unload",
      () => {
        let v = this.getWeakVideo();
        if (v) {
          this.untrackOriginatingVideo(v);
          v.stopCloningElementVisually();
        }
        this.weakVideo = null;
      },
      { once: true }
    );""",
            """    this.contentWindow.addEventListener(
      "unload",
      () => {
        if (this.lastFrameCleanup) {
          this.lastFrameCleanup();
        }
        let v = this.getWeakVideo();
        if (v) {
          this.untrackOriginatingVideo(v);
          v.stopCloningElementVisually();
        }
        this.weakVideo = null;
      },
      { once: true }
    );""",
            "cleanup snapshot on unload",
        ),
    ]
    for old, new, label in replacements:
        count = text.count(old)
        if count != 1:
            raise RuntimeError(f"Expected exactly one source anchor for {label}, found {count}")
        text = text.replace(old, new, 1)

    if (
        "originatingVideo.readyState >= 2" not in text
        or "snapshotContext.drawImage(originatingVideo," not in text
        or "snapshotContext.drawImage(playerVideo," in text
        or "playerVideo.readyState >= 2" in text
    ):
        raise RuntimeError("PiP last-frame snapshot must use the real source video")

    return text.encode("utf-8")


def patch_aar(
    aar_path: pathlib.Path,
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

        patched_actor = apply_actor_patch(original_actor)
        patched_actor_sha = sha256(patched_actor)
        if patched_actor_sha != EXPECTED_PATCHED_ACTOR_SHA256:
            raise RuntimeError(
                "Unexpected patched actor output: "
                f"expected={EXPECTED_PATCHED_ACTOR_SHA256} actual={patched_actor_sha}"
            )
        actor_file = temp_dir / (pathlib.Path(ACTOR_PATH).name + ".mjs")
        actor_file.write_bytes(patched_actor)
        if shutil.which("node"):
            subprocess_result = subprocess.run(
                ["node", "--check", str(actor_file)],
                check=False,
                capture_output=True,
                text=True,
            )
            if subprocess_result.returncode != 0:
                raise RuntimeError(
                    "Patched PiP actor failed JavaScript syntax validation:\\n"
                    + subprocess_result.stdout
                    + subprocess_result.stderr
                )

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
        f"patcher_sha256={sha256(pathlib.Path(__file__).read_bytes())}",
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
    parser.add_argument("--out", type=pathlib.Path)
    parser.add_argument("--info", type=pathlib.Path, required=True)
    parser.add_argument("--verify-apk", type=pathlib.Path)
    args = parser.parse_args()

    if args.verify_apk:
        verify_apk(args.verify_apk, args.info)
        return
    if not args.aar or not args.out:
        parser.error("--aar and --out are required unless --verify-apk is used")
    patch_aar(args.aar, args.out, args.info)


if __name__ == "__main__":
    main()
