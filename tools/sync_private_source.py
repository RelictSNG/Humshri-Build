#!/usr/bin/env python3
"""Create the allowlisted, analytics-disabled public Humshri test source snapshot."""
from __future__ import annotations

import pathlib
import re
import shutil
import stat
import sys

if len(sys.argv) != 3:
    raise SystemExit("usage: sync_private_source.py PRIVATE_GECKOVIEW_ROOT SOURCE_COMMIT")

source_arg = pathlib.Path(sys.argv[1])
if source_arg.is_symlink():
    raise SystemExit("Private source root must not be a symlink")
source = source_arg.resolve()
destination = pathlib.Path.cwd().resolve()
source_commit = sys.argv[2]

if not re.fullmatch(r"[0-9a-f]{40}", source_commit):
    raise SystemExit("Invalid private source commit SHA")

source_gradle = source / "app/build.gradle.kts"
if source_gradle.is_symlink() or not source_gradle.is_file():
    raise SystemExit("Private app/build.gradle.kts is missing or is not a regular file")

text = source_gradle.read_text(encoding="utf-8")

# Keep the public test app installable beside the private app.
text, count = re.subn(
    r'applicationId = "com\.humshri\.geckospike"',
    'applicationId = "com.humshri.geckospike.publicbuild"',
    text,
    count=1,
)
assert count == 1, "Expected exactly one private applicationId declaration"

# Remove private analytics configuration and all private signing-key references.
text, count = re.subn(
    r'^import java\.util\.Properties\n',
    '',
    text,
    count=1,
    flags=re.MULTILINE,
)
assert count == 1, "Could not remove Properties import"

text, count = re.subn(
    r'^val posthogLocalProperties = Properties\(\)\.apply \{.*?'
    r'^    \?: posthogLocalProperties\.getProperty\("posthog\.host"\)\.orEmpty\(\)\n',
    '',
    text,
    count=1,
    flags=re.MULTILINE | re.DOTALL,
)
assert count == 1, "Could not remove private analytics environment/local-properties lookup"

text, count = re.subn(
    r'^fun String\.asBuildConfigString\(\): String =\n    .*\n',
    '',
    text,
    count=1,
    flags=re.MULTILINE,
)
assert count == 1, "Could not remove private analytics string helper"

text, count = re.subn(
    r'^val geckoViewTestKeystore =.*\n',
    '',
    text,
    count=1,
    flags=re.MULTILINE,
)
assert count == 1, "Could not remove private signing-key path"

text, count = re.subn(
    r'^    signingConfigs \{.*?^    \}\n    buildTypes \{.*?^    \}\n',
    '',
    text,
    count=1,
    flags=re.MULTILINE | re.DOTALL,
)
assert count == 1, "Could not remove private signing configuration blocks"

for key in ("POSTHOG_PROJECT_TOKEN", "POSTHOG_HOST"):
    pattern = rf'^\s*buildConfigField\("String", "{key}", [^\n]+\)\n'
    text, count = re.subn(pattern, "", text, count=1, flags=re.MULTILINE)
    assert count == 1, f"Could not remove analytics BuildConfig field {key}"

text, count = re.subn(
    r'^\s*implementation\("com\.posthog:posthog-android:[^"]+"\)\n',
    "",
    text,
    count=1,
    flags=re.MULTILINE,
)
assert count == 1, "Could not remove PostHog Android SDK dependency"

forbidden = (
    "posthog",
    "geckoViewTestKeystore",
    "signingConfigs",
)
assert not any(item.lower() in text.lower() for item in forbidden), "Analytics or private signing reference remains"
assert 'applicationId = "com.humshri.geckospike.publicbuild"' in text


version_name = re.search(r'^\s*versionName = "([^"]+)"', text, re.MULTILINE)
version_code = re.search(r'^\s*versionCode = (\d+)', text, re.MULTILINE)
assert version_name and version_code, "Could not determine source version"

# Copy only the app source and Gradle inputs. Never mirror private docs, workflows,
# repository history, local.properties, signing files, agent state, or secrets.
app_source = source / "app/src"
if app_source.is_symlink() or not app_source.is_dir():
    raise SystemExit("Private app/src directory is missing or is not a real directory")

# Fail closed on links and special files anywhere in the exported source tree.
for current, dirs, files in __import__("os").walk(app_source, topdown=True, followlinks=False):
    current_path = pathlib.Path(current)
    for name in list(dirs):
        candidate = current_path / name
        if candidate.is_symlink():
            raise SystemExit(f"Symlink directory is forbidden in private app source: {candidate.relative_to(source)}")
        if not stat.S_ISDIR(candidate.lstat().st_mode):
            raise SystemExit(f"Non-directory entry is forbidden in private app source: {candidate.relative_to(source)}")
    for name in files:
        candidate = current_path / name
        mode = candidate.lstat().st_mode
        if not stat.S_ISREG(mode):
            raise SystemExit(f"Non-regular file is forbidden in private app source: {candidate.relative_to(source)}")

public_app_source = destination / "app/src"
if public_app_source.exists():
    shutil.rmtree(public_app_source)
shutil.copytree(app_source, public_app_source)

# Strip analytics from the public app source without changing the private source.
controller_path = public_app_source / "main/java/com/humshri/geckospike/BrowserController.kt"
if controller_path.is_symlink() or not controller_path.is_file():
    raise SystemExit("Public BrowserController source is missing or unsafe")
controller = controller_path.read_text(encoding="utf-8")
controller, count = re.subn(r'^import com\.posthog\.PostHog\n', "", controller, count=1, flags=re.MULTILINE)
assert count == 1, "Could not remove PostHog import from BrowserController"

controller, count = re.subn(
    r'^        if \(!privateMode && restoredId == null\) \{\n.*?^        \}\n',
    "",
    controller,
    count=1,
    flags=re.MULTILINE | re.DOTALL,
)
assert count == 1, "Could not remove tab-created/navigation analytics block"
controller, count = re.subn(
    r'^                if \(!tab\.isIncognito\) PostHog\.capture\("humshri_gecko_content_process_crashed"\)\n',
    "",
    controller,
    count=1,
    flags=re.MULTILINE,
)
assert count == 1, "Could not remove crash analytics event"
controller, count = re.subn(
    r'^        if \(!tab\.isIncognito\) \{\n            PostHog\.capture\("humshri_bookmark_toggled", properties = mapOf\("bookmarked" to bookmarked\)\)\n        \}\n',
    "",
    controller,
    count=1,
    flags=re.MULTILINE,
)
assert count == 1, "Could not remove bookmark analytics event"
controller, count = re.subn(
    r'^        if \(!tab\.isIncognito\) PostHog\.capture\("humshri_navigation_started"\)\n',
    "",
    controller,
    count=1,
    flags=re.MULTILINE,
)
assert count == 1, "Could not remove navigation analytics event"
controller, count = re.subn(
    r'^        if \(!tab\.isIncognito\) PostHog\.capture\("humshri_tab_closed"\)\n',
    "",
    controller,
    count=1,
    flags=re.MULTILINE,
)
assert count == 1, "Could not remove tab-closed analytics event"
assert "PostHog" not in controller, "PostHog reference remains in public BrowserController"
controller_path.write_text(controller, encoding="utf-8")

application_class = public_app_source / "main/java/com/humshri/geckospike/HumshriApplication.kt"
if application_class.is_symlink() or not application_class.is_file():
    raise SystemExit("Public analytics Application class is missing or unsafe")
application_class.unlink()

manifest_path = public_app_source / "main/AndroidManifest.xml"
manifest = manifest_path.read_text(encoding="utf-8")
manifest, count = re.subn(r'^\s*android:name="\.HumshriApplication"\n', "", manifest, count=1, flags=re.MULTILINE)
assert count == 1, "Could not remove analytics Application class from public manifest"
manifest_path.write_text(manifest, encoding="utf-8")
if 'android:name=".HumshriApplication"' in manifest:
    raise SystemExit("PostHog Application class remains in public manifest")
for exported_file in public_app_source.rglob("*"):
    if exported_file.is_file() and exported_file.suffix.lower() in {
        ".kt", ".kts", ".java", ".xml", ".gradle", ".properties"
    }:
        if "posthog" in exported_file.read_text(encoding="utf-8").lower():
            raise SystemExit(f"PostHog reference remains in public source: {exported_file.relative_to(public_app_source)}")


(destination / "app/build.gradle.kts").write_text(text, encoding="utf-8")
for filename in ("build.gradle.kts", "settings.gradle.kts", "gradle.properties"):
    path = source / filename
    if path.is_symlink() or not path.is_file() or not stat.S_ISREG(path.lstat().st_mode):
        raise SystemExit(f"Private Gradle input is missing or not a regular file: {filename}")
    shutil.copy2(path, destination / filename)

readme_path = destination / "README.md"
readme = readme_path.read_text(encoding="utf-8")
version_line = (
    f"**Current test build:** {chr(96)}{version_name.group(1)}{chr(96)} "
    f"(version code {version_code.group(1)})."
)
# Support both the previous metadata-style README and the visitor-facing README.
readme, count = re.subn(
    r"^- App version:.*$",
    f"- Current test build: {chr(96)}{version_name.group(1)}{chr(96)} (version code {version_code.group(1)}).",
    readme,
    count=1,
    flags=re.MULTILINE,
)
if count == 0:
    heading = "## Build status and source"
    if readme.count(heading) != 1:
        raise SystemExit("Public README build-status heading is missing or ambiguous")
    readme = readme.replace(heading, heading + chr(10) + chr(10) + version_line, 1)
readme_path.write_text(readme, encoding="utf-8")

(destination / "SOURCE_REVISION.txt").write_text(
    f"source_commit={source_commit}" + chr(10)
    + f"version_name={version_name.group(1)}" + chr(10)
    + f"version_code={version_code.group(1)}" + chr(10),
    encoding="utf-8",
)

public_roots = (destination / "app",)
public_files = (
    destination / "build.gradle.kts",
    destination / "settings.gradle.kts",
    destination / "gradle.properties",
    destination / "README.md",
    destination / "SOURCE_REVISION.txt",
)
for root in public_roots:
    candidates = root.rglob("*") if root.exists() else ()
    for path in candidates:
        if path.is_symlink() or (path.exists() and not (path.is_file() or path.is_dir())):
            raise SystemExit(f"Symlink or special file found in public app tree: {path}")
        if path.is_file() and (
            path.name == "local.properties"
            or path.suffix in (".jks", ".keystore")
            or path.name == ".env"
        ):
            raise SystemExit(f"Forbidden private file found in public app tree: {path}")
for path in public_files:
    if path.exists() and (
        path.name == "local.properties"
        or path.suffix in (".jks", ".keystore")
        or path.name == ".env"
    ):
        raise SystemExit(f"Forbidden private file found in public build inputs: {path}")

# High-confidence credential patterns only: avoid broad generic "token=" rules
# that would create false positives in ordinary application/test code.
secret_patterns = (
    ("private-key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("GitHub credential", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack credential", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b")),
)
text_extensions = {
    ".kt", ".kts", ".java", ".xml", ".json", ".properties", ".gradle",
    ".txt", ".md", ".pro", ".toml", ".yaml", ".yml", ".sh", ".py",
    ".html", ".js", ".css", ".cfg", ".ini", ".sql", ".svg",
}
scan_paths = []
for root in public_roots:
    scan_paths.extend(path for path in root.rglob("*") if path.is_file())
scan_paths.extend(path for path in public_files if path.is_file())
for path in scan_paths:
    if path.suffix.lower() not in text_extensions:
        continue
    try:
        content = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise SystemExit(f"Unexpected non-UTF-8 text file in public export: {path}") from exc
    for label, pattern in secret_patterns:
        if pattern.search(content):
            raise SystemExit(f"Potential {label} detected in public export: {path}")

print(f"source_commit={source_commit}")
print(f"version_name={version_name.group(1)}")
print(f"version_code={version_code.group(1)}")
print("public_application_id=com.humshri.geckospike.publicbuild")
print("analytics=disabled")
print("private_signing_material=excluded")
,
    f'- Current test build: {chr(96)}{version_name.group(1)}{chr(96)} (version code {version_code.group(1)}).',
    readme,
    count=1,
    flags=re.MULTILINE,
)
if count == 0:
    heading = "## Build status and source"
    if readme.count(heading) != 1:
        raise SystemExit("Public README build-status heading is missing or ambiguous")
    readme = readme.replace(heading, heading + "\n\n" + version_line, 1)
readme_path.write_text(readme, encoding="utf-8")

(destination / "SOURCE_REVISION.txt").write_text(
    f"source_commit={source_commit}\n"
    f"version_name={version_name.group(1)}\n"
    f"version_code={version_code.group(1)}\n",
    encoding="utf-8",
)

public_roots = (destination / "app",)
public_files = (
    destination / "build.gradle.kts",
    destination / "settings.gradle.kts",
    destination / "gradle.properties",
    destination / "README.md",
    destination / "SOURCE_REVISION.txt",
)
for root in public_roots:
    candidates = root.rglob("*") if root.exists() else ()
    for path in candidates:
        if path.is_symlink() or (path.exists() and not (path.is_file() or path.is_dir())):
            raise SystemExit(f"Symlink or special file found in public app tree: {path}")
        if path.is_file() and (
            path.name == "local.properties"
            or path.suffix in (".jks", ".keystore")
            or path.name == ".env"
        ):
            raise SystemExit(f"Forbidden private file found in public app tree: {path}")
for path in public_files:
    if path.exists() and (
        path.name == "local.properties"
        or path.suffix in (".jks", ".keystore")
        or path.name == ".env"
    ):
        raise SystemExit(f"Forbidden private file found in public build inputs: {path}")

# High-confidence credential patterns only: avoid broad generic "token=" rules
# that would create false positives in ordinary application/test code.
secret_patterns = (
    ("private-key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("GitHub credential", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack credential", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b")),
)
text_extensions = {
    ".kt", ".kts", ".java", ".xml", ".json", ".properties", ".gradle",
    ".txt", ".md", ".pro", ".toml", ".yaml", ".yml", ".sh", ".py",
    ".html", ".js", ".css", ".cfg", ".ini", ".sql", ".svg",
}
scan_paths = []
for root in public_roots:
    scan_paths.extend(path for path in root.rglob("*") if path.is_file())
scan_paths.extend(path for path in public_files if path.is_file())
for path in scan_paths:
    if path.suffix.lower() not in text_extensions:
        continue
    try:
        content = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise SystemExit(f"Unexpected non-UTF-8 text file in public export: {path}") from exc
    for label, pattern in secret_patterns:
        if pattern.search(content):
            raise SystemExit(f"Potential {label} detected in public export: {path}")

print(f"source_commit={source_commit}")
print(f"version_name={version_name.group(1)}")
print(f"version_code={version_code.group(1)}")
print("public_application_id=com.humshri.geckospike.publicbuild")
print("analytics=disabled")
print("private_signing_material=excluded")
