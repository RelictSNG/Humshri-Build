"""Stable digest for the private Project Lifecycle schema.

Only the Project identity and Lifecycle field/options participate. Raw GraphQL
IDs are never emitted; callers receive a SHA-256 fingerprint only.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

PROJECT_TITLE = "Humshri Development"
PROJECT_NUMBER = 1
LIFECYCLE_FIELD = "Lifecycle"
_REQUIRED_OPTIONS = {"Backlog", "Ready", "In Progress", "Review", "Testing", "Done", "Release"}
_OPAQUE_ID = re.compile(r"^[A-Za-z0-9_+/=-]{1,256}$")


class ProjectSchemaFingerprintError(ValueError):
    """The Project Lifecycle schema cannot be fingerprinted safely."""


def build_project_schema_fingerprint(project: Any) -> str:
    """Return a deterministic SHA-256 digest of Project identity and Lifecycle schema."""
    if not isinstance(project, dict):
        raise ProjectSchemaFingerprintError("project_shape_invalid")
    project_id = project.get("id")
    if not isinstance(project_id, str) or not _OPAQUE_ID.fullmatch(project_id):
        raise ProjectSchemaFingerprintError("project_id_invalid")
    if project.get("title") != PROJECT_TITLE or project.get("closed") is not False or project.get("public") is not False:
        raise ProjectSchemaFingerprintError("project_identity_or_visibility_invalid")
    fields_container = project.get("fields")
    nodes = fields_container.get("nodes") if isinstance(fields_container, dict) else None
    if not isinstance(nodes, list) or len(nodes) > 100:
        raise ProjectSchemaFingerprintError("project_fields_invalid")
    matches = [
        item for item in nodes
        if isinstance(item, dict) and item.get("name") == LIFECYCLE_FIELD
    ]
    if len(matches) != 1:
        raise ProjectSchemaFingerprintError("lifecycle_field_not_unique")
    field = matches[0]
    field_id = field.get("id")
    if (
        field.get("__typename") != "ProjectV2SingleSelectField"
        or not isinstance(field_id, str)
        or not _OPAQUE_ID.fullmatch(field_id)
    ):
        raise ProjectSchemaFingerprintError("lifecycle_field_type_or_id_invalid")
    options = field.get("options")
    if not isinstance(options, list) or len(options) > 64:
        raise ProjectSchemaFingerprintError("lifecycle_options_invalid")
    normalized = []
    seen_ids = set()
    seen_names = set()
    for option in options:
        if not isinstance(option, dict):
            raise ProjectSchemaFingerprintError("lifecycle_option_invalid")
        option_id, name = option.get("id"), option.get("name")
        if (
            not isinstance(option_id, str) or not _OPAQUE_ID.fullmatch(option_id)
            or not isinstance(name, str) or not 1 <= len(name) <= 64
            or option_id in seen_ids or name in seen_names
        ):
            raise ProjectSchemaFingerprintError("lifecycle_option_invalid")
        seen_ids.add(option_id)
        seen_names.add(name)
        normalized.append({"id": option_id, "name": name})
    if seen_names != _REQUIRED_OPTIONS:
        raise ProjectSchemaFingerprintError("lifecycle_option_set_mismatch")
    payload = {
        "schema_version": 1,
        "project_id": project_id,
        "project_number": PROJECT_NUMBER,
        "project_title": PROJECT_TITLE,
        "lifecycle_field": {
            "id": field_id,
            "name": LIFECYCLE_FIELD,
            "type": field["__typename"],
            "options": sorted(normalized, key=lambda item: (item["name"], item["id"])),
        },
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
