#!/usr/bin/env python3
"""Create the allowlisted, analytics-disabled public Humshri test source snapshot."""
from __future__ import annotations

import pathlib
import re
import shutil
import sys

if len(sys.argv) != 3:
    raise SystemExit("usage: sync_private_source.py PRIVATE_GECKOVIEW_ROOT SOURCE_COMMIT")

source = pathlib.Path(sys.argv[1]).resolve()
destination = pathlib.Path.cwd().resolve()
source_commit = sys.argv[2]

if not re.fullmatch(r"[0-9a-f]{40}", source_commit):
    raise SystemExit("Invalid private source commit SHA")

source_gradle = source / "app/build.gradle.kts"
if not source_gradle.is_file():
    raise SystemExit("Private app/build.gradle.kts is missing")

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

quote = chr(92) + '"'
for key in ("POSTHOG_PROJECT_TOKEN", "POSTHOG_HOST"):
    pattern = rf'buildConfigField\("String", "{key}", [^\n]+\)'
    replacement = f'buildConfigField("String", "{key}", "{quote}{quote}")'
    text, count = re.subn(pattern, lambda _: replacement, text, count=1)
    assert count == 1, f"Could not blank analytics field {key}"

forbidden = (
    "posthogLocalProperties",
    "posthogProjectToken",
    "posthogHost",
    "geckoViewTestKeystore",
    "signingConfigs",
)
assert not any(item in text for item in forbidden), "Private analytics or signing reference remains"
assert 'applicationId = "com.humshri.geckospike.publicbuild"' in text
for key in ("POSTHOG_PROJECT_TOKEN", "POSTHOG_HOST"):
    assert f'buildConfigField("String", "{key}", "{quote}{quote}")' in text

version_name = re.search(r'^\s*versionName = "([^"]+)"', text, re.MULTILINE)
version_code = re.search(r'^\s*versionCode = (\d+)', text, re.MULTILINE)
assert version_name and version_code, "Could not determine source version"

# Copy only the app source and Gradle inputs. Never mirror private docs, workflows,
# repository history, local.properties, signing files, agent state, or secrets.
app_source = source / "app/src"
if not app_source.is_dir():
    raise SystemExit("Private app/src directory is missing")

public_app_source = destination / "app/src"
if public_app_source.exists():
    shutil.rmtree(public_app_source)
shutil.copytree(app_source, public_app_source)

(destination / "app/build.gradle.kts").write_text(text, encoding="utf-8")
for filename in ("build.gradle.kts", "settings.gradle.kts", "gradle.properties"):
    path = source / filename
    if not path.is_file():
        raise SystemExit(f"Private Gradle input is missing: {filename}")
    shutil.copy2(path, destination / filename)

readme_path = destination / "README.md"
readme = readme_path.read_text(encoding="utf-8")
readme, count = re.subn(
    r'^- App version:.*$',
    f'- App version: {chr(96)}{version_name.group(1)}{chr(96)} (versionCode {version_code.group(1)}; synced from the private source branch)',
    readme,
    count=1,
    flags=re.MULTILINE,
)
assert count == 1, "Public README version line is missing"
readme_path.write_text(readme, encoding="utf-8")

(destination / "SOURCE_REVISION.txt").write_text(
    "source_repository=RelictSNG/Humshri-GPT\n"
    "source_branch=geckoview-spike\n"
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

print(f"source_commit={source_commit}")
print(f"version_name={version_name.group(1)}")
print(f"version_code={version_code.group(1)}")
print("public_application_id=com.humshri.geckospike.publicbuild")
print("analytics=disabled")
print("private_signing_material=excluded")
