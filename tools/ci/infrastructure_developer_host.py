"""Trusted-host orchestration for the isolated Infrastructure Developer.

This module belongs in the public Build repository. It never imports private
source code. The only private code it executes is the fixed JSON worker inside
a hardened Docker container. Provider and private-sink callbacks stay on the
trusted host and are injected explicitly.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
import re
import selectors
import subprocess
import tempfile
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable, Mapping

MAX_ENVELOPE_BYTES = 1024 * 1024
MAX_OUTPUT_BYTES = 1024 * 1024
SANDBOX_TIMEOUT_SECONDS = 60
_IMAGE_DIGEST = re.compile(r"^[A-Za-z0-9._/:+-]+@sha256:[0-9a-f]{64}$")
_SHA40 = re.compile(r"^[0-9a-f]{40}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_GATE_ID = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")


class HostBoundaryError(RuntimeError):
    """Fail-closed host/sandbox boundary error with a safe public code."""

    def __init__(self, message: str, *, safe_diagnostic_code: str) -> None:
        super().__init__(message)
        if not isinstance(safe_diagnostic_code, str) or not re.fullmatch(r"[a-z0-9_]{1,48}", safe_diagnostic_code):
            safe_diagnostic_code = "host_boundary_failed"
        self.safe_diagnostic_code = safe_diagnostic_code


_TRACE_PHASES = frozenset({
    "host_plan_validation", "issue_revalidation", "source_snapshot",
    "sandbox_worker_pin", "reviewer_runtime_pin", "source_staging",
    "developer_request_sandbox", "developer_inference", "developer_response_sandbox",
    "candidate_snapshot_sandbox", "candidate_test_suite", "reviewer_input_sandbox",
    "reviewer_inference", "reviewer_result_sandbox", "reviewer_input_validation",
    "reviewer_result_validation", "reviewer_gate", "attestor_sandbox",
    "sandbox_envelope_encode", "sandbox_worker_execute", "sandbox_output_capture",
    "sandbox_returncode_check", "sandbox_output_decode", "sandbox_output_validation",
    "sandbox_failure_envelope_classification", "sandbox_worker_diagnostic_rejection",
    "temporary_workspace_cleanup",
    "draft_publisher_sandbox", "proposal_pipeline",
})


def _trace_phase(name: str, operation: Callable[[], Any]) -> Any:
    """Emit only host-owned phase markers; never log exception or model content."""
    label = name if name in _TRACE_PHASES else "unknown"
    print(f"HOST_PHASE_START={label}", flush=True)
    result = operation()
    print(f"HOST_PHASE_OK={label}", flush=True)
    return result


@contextmanager
def _temporary_workspace(*, prefix: str):
    workspace = tempfile.TemporaryDirectory(prefix=prefix)
    try:
        yield workspace.name
    finally:
        print("HOST_PHASE_START=temporary_workspace_cleanup", flush=True)
        try:
            workspace.cleanup()
        except Exception as exc:
            raise HostBoundaryError(
                "temporary workspace cleanup failed",
                safe_diagnostic_code="temporary_workspace_cleanup_failed",
            ) from exc
        print("HOST_PHASE_OK=temporary_workspace_cleanup", flush=True)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _strict_json(raw: bytes) -> Any:
    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid JSON constant")),
        )
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise HostBoundaryError("sandbox output is not strict JSON", safe_diagnostic_code="sandbox_output_invalid") from exc


def _canonical_bytes(value: Any) -> bytes:
    try:
        return json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise HostBoundaryError("host envelope is not bounded JSON data", safe_diagnostic_code="host_envelope_invalid") from exc


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _task_fingerprint(identity: Mapping[str, Any]) -> str:
    # Match infrastructure_task_fingerprint() in the private source exactly:
    # json.dumps defaults to ensure_ascii=True there.
    try:
        encoded = json.dumps(identity, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise HostBoundaryError("task identity is not canonical JSON", safe_diagnostic_code="host_task_identity_invalid") from exc
    return hashlib.sha256(encoded).hexdigest()


def _sandbox_result(value: Any, *, phase: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != {"ok", "result"} or value.get("ok") is not True:
        raise HostBoundaryError("sandbox rejected the envelope", safe_diagnostic_code="sandbox_rejected")
    result = value.get("result")
    if not isinstance(result, Mapping) or result.get("phase") != phase:
        raise HostBoundaryError("sandbox returned the wrong phase", safe_diagnostic_code="sandbox_phase_mismatch")
    return result


class _BoundedOutputOverflow(Exception):
    pass


def _run_bounded_process(command: list[str], payload: bytes, timeout: int) -> subprocess.CompletedProcess:
    """Run Docker with bounded stdin/stdout/stderr memory and a wall-clock deadline."""
    process = subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        close_fds=True,
    )
    selector = selectors.DefaultSelector()
    stdout = bytearray()
    stderr = bytearray()
    pending = memoryview(payload)
    deadline = time.monotonic() + timeout
    streams = {
        "stdin": process.stdin,
        "stdout": process.stdout,
        "stderr": process.stderr,
    }
    try:
        for name, stream in streams.items():
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_WRITE if name == "stdin" else selectors.EVENT_READ, name)
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(command, timeout, output=bytes(stdout), stderr=bytes(stderr))
            events = selector.select(remaining)
            if not events:
                raise subprocess.TimeoutExpired(command, timeout, output=bytes(stdout), stderr=bytes(stderr))
            for key, _ in events:
                name = key.data
                stream = key.fileobj
                if name == "stdin":
                    if not pending:
                        selector.unregister(stream)
                        stream.close()
                        continue
                    try:
                        written = os.write(stream.fileno(), pending[:65536])
                    except BlockingIOError:
                        continue
                    except (BrokenPipeError, OSError):
                        selector.unregister(stream)
                        stream.close()
                        pending = memoryview(b"")
                    else:
                        pending = pending[written:]
                        if not pending:
                            selector.unregister(stream)
                            stream.close()
                    continue
                try:
                    chunk = os.read(stream.fileno(), 65536)
                except BlockingIOError:
                    continue
                if not chunk:
                    selector.unregister(stream)
                    stream.close()
                elif name == "stdout":
                    if len(stdout) + len(chunk) > MAX_OUTPUT_BYTES:
                        raise _BoundedOutputOverflow()
                    stdout.extend(chunk)
                else:
                    stderr.extend(chunk)
                    if len(stderr) > 8192:
                        del stderr[:-8192]
        remaining = max(0.01, deadline - time.monotonic())
        returncode = process.wait(timeout=remaining)
        return subprocess.CompletedProcess(command, returncode, bytes(stdout), bytes(stderr))
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        raise
    except _BoundedOutputOverflow as exc:
        process.kill()
        process.wait()
        raise HostBoundaryError("sandbox stdout exceeded the byte limit",
                                safe_diagnostic_code="sandbox_output_too_large") from exc
    except Exception:
        process.kill()
        process.wait()
        raise
    finally:
        selector.close()
        for stream in streams.values():
            if stream is not None and not stream.closed:
                stream.close()


def run_sandbox_phase(
    source_dir: str | Path,
    envelope: Mapping[str, Any],
    *,
    image: str,
    runner: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Run the fixed private JSON worker in a pinned, networkless container."""
    if not isinstance(image, str) or not _IMAGE_DIGEST.fullmatch(image):
        raise HostBoundaryError("sandbox image must be pinned by SHA-256 digest", safe_diagnostic_code="sandbox_image_unpinned")
    if not isinstance(envelope, Mapping):
        raise HostBoundaryError("sandbox envelope must be an object", safe_diagnostic_code="host_envelope_invalid")
    payload = _trace_phase("sandbox_envelope_encode", lambda: _canonical_bytes(dict(envelope)))
    if len(payload) > MAX_ENVELOPE_BYTES:
        raise HostBoundaryError("sandbox input exceeds the byte limit", safe_diagnostic_code="sandbox_input_too_large")

    try:
        source = Path(source_dir).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise HostBoundaryError("private source directory is unavailable", safe_diagnostic_code="sandbox_source_unavailable") from exc
    if not source.is_dir() or any(ch in str(source) for ch in (",", "\n", "\r")):
        raise HostBoundaryError("private source mount path is invalid", safe_diagnostic_code="sandbox_source_unavailable")

    command = [
        "docker", "run", "--rm", "--interactive",
        "--network", "none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=64",
        "--memory=512m",
        "--cpus=1",
        "--user=65532:65532",
        "--ulimit", "nofile=64:64",
        "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=16m",
        "--mount", f"type=bind,source={source},target=/workspace,readonly",
        "--workdir", "/workspace",
        "--env", "PYTHONDONTWRITEBYTECODE=1",
        image,
        "python3", "-m", "tools.agent_runtime.infrastructure_developer_sandbox",
    ]
    def execute_sandbox():
        if runner is None:
            return _run_bounded_process(command, payload, SANDBOX_TIMEOUT_SECONDS)
        return runner(
            command,
            input=payload,
            capture_output=True,
            timeout=SANDBOX_TIMEOUT_SECONDS,
            check=False,
        )

    try:
        completed = _trace_phase("sandbox_worker_execute", execute_sandbox)
    except subprocess.TimeoutExpired as exc:
        raise HostBoundaryError("sandbox execution timed out", safe_diagnostic_code="sandbox_timeout") from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise HostBoundaryError("sandbox process could not be started", safe_diagnostic_code="sandbox_process_failed") from exc
    except Exception as exc:
        raise HostBoundaryError("sandbox process failed", safe_diagnostic_code="sandbox_process_failed") from exc

    returncode = _trace_phase("sandbox_returncode_check", lambda: getattr(completed, "returncode", None))
    if returncode != 0:
        print("HOST_PHASE_START=sandbox_nonzero_exit_handling", flush=True)
        try:
            # The private worker emits a strict, content-free diagnostic envelope
            # on stdout for handled failures. Preserve only its bounded enum code;
            # never expose raw stdout/stderr, which may contain private material.
            print("HOST_PHASE_START=sandbox_failure_stdout_capture", flush=True)
            stdout = getattr(completed, "stdout", b"")
            print("HOST_PHASE_OK=sandbox_failure_stdout_capture", flush=True)
            if (isinstance(stdout, bytes) and len(stdout) <= MAX_OUTPUT_BYTES
                    and stdout.endswith(b"\n") and stdout.count(b"\n") == 1):
                print("HOST_PHASE_START=sandbox_failure_envelope_parse", flush=True)
                try:
                    worker_failure = _strict_json(stdout[:-1])
                except HostBoundaryError:
                    worker_failure = None
                print("HOST_PHASE_OK=sandbox_failure_envelope_parse", flush=True)
                print("HOST_PHASE_START=sandbox_failure_envelope_classification", flush=True)
                is_worker_failure = (
                    isinstance(worker_failure, dict)
                    and set(worker_failure) == {"ok", "diagnostic_code"}
                    and worker_failure.get("ok") is False
                    and isinstance(worker_failure.get("diagnostic_code"), str)
                    and re.fullmatch(r"infra_[a-z0-9_]{1,48}", worker_failure["diagnostic_code"])
                )
                print("HOST_PHASE_OK=sandbox_failure_envelope_classification", flush=True)
                if is_worker_failure:
                    worker_code = worker_failure["diagnostic_code"]
                    print("HOST_WORKER_DIAGNOSTIC_CODE=" + worker_code, flush=True)
                    print("HOST_PHASE_START=sandbox_worker_diagnostic_rejection", flush=True)
                    failure = HostBoundaryError(
                        "sandbox worker rejected the request (" + worker_code + ")",
                        safe_diagnostic_code=worker_code,
                    )
                    print("HOST_PHASE_OK=sandbox_worker_diagnostic_rejection", flush=True)
                    raise failure
            # Never expose raw container stderr: it may contain private source or
            # model material. Map only known runtime failure classes to safe codes.
            print("HOST_PHASE_START=sandbox_failure_stderr_capture", flush=True)
            stderr = getattr(completed, "stderr", b"")
            print("HOST_PHASE_OK=sandbox_failure_stderr_capture", flush=True)
            diagnostic = {
                1: "sandbox_worker_failed",
                125: "sandbox_docker_runtime_failed",
                126: "sandbox_exec_denied",
                127: "sandbox_command_missing",
                137: "sandbox_process_killed",
            }.get(returncode, "sandbox_process_failed")
            if isinstance(stderr, bytes):
                print("HOST_PHASE_START=sandbox_failure_marker_scan", flush=True)
                markers = re.findall(
                    rb"^HUMSHRI_SANDBOX_DIAGNOSTIC=(network_probe|readonly_probe|tmpfs_probe|environment_probe|module_startup|unknown)$",
                    stderr, flags=re.MULTILINE,
                )
                if len(markers) == 1:
                    diagnostic = "sandbox_probe_" + markers[0].decode("ascii")
                print("HOST_PHASE_OK=sandbox_failure_marker_scan", flush=True)
            raise HostBoundaryError(
                "sandbox process returned a non-zero status (" + diagnostic + ")",
                safe_diagnostic_code=diagnostic,
            )
        except HostBoundaryError:
            raise
        except Exception as exc:
            raise HostBoundaryError(
                "sandbox non-zero exit response handling failed",
                safe_diagnostic_code="sandbox_failure_handler_error",
            ) from exc
    stdout = _trace_phase("sandbox_output_capture", lambda: getattr(completed, "stdout", None))
    if not isinstance(stdout, bytes) or len(stdout) > MAX_OUTPUT_BYTES:
        raise HostBoundaryError("sandbox output is missing or oversized", safe_diagnostic_code="sandbox_output_too_large")
    if not stdout.endswith(b"\n") or stdout.count(b"\n") != 1:
        raise HostBoundaryError("sandbox output must contain exactly one JSON line", safe_diagnostic_code="sandbox_output_invalid")
    decoded = _trace_phase("sandbox_output_decode", lambda: _strict_json(stdout[:-1]))
    print("HOST_PHASE_START=sandbox_output_validation", flush=True)
    if not isinstance(decoded, dict) or decoded.get("ok") is not True:
        raise HostBoundaryError("sandbox rejected the request", safe_diagnostic_code="sandbox_rejected")
    if set(decoded) != {"ok", "result"} or not isinstance(decoded.get("result"), dict):
        raise HostBoundaryError("sandbox output envelope is invalid", safe_diagnostic_code="sandbox_output_invalid")
    print("HOST_PHASE_OK=sandbox_output_validation", flush=True)
    return decoded


def _validate_request(result: Mapping[str, Any], task: Mapping[str, Any], plan: Mapping[str, Any]) -> Mapping[str, Any]:
    wrapped = _sandbox_result(result, phase="request")
    if set(wrapped) != {"schema_version", "phase", "request", "request_sha256"} or type(wrapped.get("schema_version")) is not int or wrapped["schema_version"] != 1:
        raise HostBoundaryError("sandbox request envelope is invalid", safe_diagnostic_code="sandbox_request_invalid")
    request = wrapped.get("request")
    if not isinstance(request, Mapping):
        raise HostBoundaryError("sandbox request is missing", safe_diagnostic_code="sandbox_request_invalid")
    required = {"schema_version", "source_sha", "task_fingerprint", "task_manifest_version",
                "acceptance_criteria", "acceptance_criteria_sha256", "external_gate_ids",
                "source_manifest_sha256", "messages", "tools", "tool_choice", "request_sha256"}
    if set(request) != required or type(request.get("schema_version")) is not int or request["schema_version"] != 1:
        raise HostBoundaryError("sandbox request shape is invalid", safe_diagnostic_code="sandbox_request_invalid")
    base = {key: value for key, value in request.items() if key != "request_sha256"}
    actual_digest = _sha256(base)
    if (request.get("request_sha256") != actual_digest or wrapped.get("request_sha256") != actual_digest
            or task.get("domain") != "infrastructure"
            or task.get("repository") != "RelictSNG/Humshri-GPT"
            or plan.get("domain") != "infrastructure"
            or plan.get("decision") != "READY"
            or plan.get("issue_number") != task.get("issue_number")
            or request.get("source_sha") != plan.get("source_sha")
            or request.get("source_sha") != task.get("source_sha")
            or request.get("task_fingerprint") != plan.get("task_fingerprint")
            or type(request.get("task_manifest_version")) is not int
            or request.get("task_manifest_version") != task.get("schema_version")
            or request.get("acceptance_criteria") != task.get("acceptance_criteria")
            or request.get("external_gate_ids") != task.get("external_gate_ids")
            or request.get("acceptance_criteria_sha256") != _sha256(task.get("acceptance_criteria"))
            or not isinstance(request.get("source_sha"), str) or not _SHA40.fullmatch(request["source_sha"])
            or not isinstance(request.get("task_fingerprint"), str) or not _SHA256.fullmatch(request["task_fingerprint"])
            or not isinstance(request.get("source_manifest_sha256"), str) or not _SHA256.fullmatch(request["source_manifest_sha256"])
            or not isinstance(request.get("messages"), list) or not 1 <= len(request["messages"]) <= 20
            or not isinstance(request.get("tools"), list) or len(request["tools"]) != 1
            or request.get("tool_choice") != "required"):
        raise HostBoundaryError("sandbox request identity or digest is invalid", safe_diagnostic_code="sandbox_request_identity_invalid")
    return request


def _validate_candidate_snapshot(
    result: Mapping[str, Any], proposal: Mapping[str, Any], plan: Mapping[str, Any],
) -> list[Mapping[str, Any]]:
    wrapped = _sandbox_result(result, phase="candidate")
    if (set(wrapped) != {"schema_version", "phase", "candidate_files", "candidate_snapshot_sha256"}
            or type(wrapped.get("schema_version")) is not int or wrapped["schema_version"] != 1):
        raise HostBoundaryError("sandbox candidate envelope is invalid", safe_diagnostic_code="sandbox_candidate_invalid")
    rows = wrapped.get("candidate_files")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 20:
        raise HostBoundaryError("sandbox candidate file list is invalid", safe_diagnostic_code="sandbox_candidate_invalid")
    paths = []
    manifest = []
    total = 0
    for row in rows:
        if (not isinstance(row, Mapping) or set(row) != {"path", "content", "size", "sha256"}
                or not isinstance(row.get("path"), str) or not isinstance(row.get("content"), str)
                or isinstance(row.get("size"), bool) or not isinstance(row.get("size"), int)
                or not isinstance(row.get("sha256"), str) or not _SHA256.fullmatch(row["sha256"])):
            raise HostBoundaryError("sandbox candidate file row is invalid", safe_diagnostic_code="sandbox_candidate_invalid")
        try:
            raw = row["content"].encode("utf-8")
        except UnicodeEncodeError as exc:
            raise HostBoundaryError("sandbox candidate content is not UTF-8", safe_diagnostic_code="sandbox_candidate_invalid") from exc
        total += len(raw)
        if (len(raw) > 128 * 1024 or total > 512 * 1024
                or row["size"] != len(raw) or row["sha256"] != hashlib.sha256(raw).hexdigest()):
            raise HostBoundaryError("sandbox candidate file digest or size mismatch", safe_diagnostic_code="sandbox_candidate_invalid")
        paths.append(row["path"])
        manifest.append({"path": row["path"], "size": row["size"], "sha256": row["sha256"]})
    if (paths != sorted(paths) or len(set(paths)) != len(paths)
            or not set(paths).issubset(set(plan.get("scope_paths", [])))):
        raise HostBoundaryError("sandbox candidate paths exceed the exact write scope", safe_diagnostic_code="sandbox_candidate_invalid")
    digest = _sha256(manifest)
    if (wrapped.get("candidate_snapshot_sha256") != digest
            or proposal.get("candidate_snapshot_sha256") != digest):
        raise HostBoundaryError("sandbox candidate snapshot digest mismatch", safe_diagnostic_code="sandbox_candidate_digest_mismatch")
    return rows


def _validate_proposal(result: Mapping[str, Any], task: Mapping[str, Any], plan: Mapping[str, Any]) -> tuple[Mapping[str, Any], str]:
    wrapped = _sandbox_result(result, phase="proposal")
    if set(wrapped) != {"schema_version", "phase", "proposal", "proposal_sha256"} or type(wrapped.get("schema_version")) is not int or wrapped["schema_version"] != 1:
        raise HostBoundaryError("sandbox proposal envelope is invalid", safe_diagnostic_code="sandbox_proposal_invalid")
    proposal = wrapped.get("proposal")
    proposal_digest = wrapped.get("proposal_sha256")
    required = {
        "schema_version", "domain", "repository", "issue_number", "issue_updated_at",
        "task_fingerprint", "source_sha", "task_manifest_version", "acceptance_criteria",
        "acceptance_criteria_sha256", "external_gate_ids", "scope_paths", "source_paths",
        "source_manifest", "source_manifest_sha256", "candidate_snapshot_sha256", "patch", "patch_sha256",
        "validation", "applied", "commands_run", "tests_run",
    }
    if not isinstance(proposal, Mapping) or set(proposal) != required or not isinstance(proposal_digest, str) or not _SHA256.fullmatch(proposal_digest):
        raise HostBoundaryError("sandbox proposal shape is invalid", safe_diagnostic_code="sandbox_proposal_invalid")
    manifest = proposal.get("source_manifest")
    scope = proposal.get("scope_paths")
    sources = proposal.get("source_paths")
    patch = proposal.get("patch")
    if (not isinstance(manifest, list) or not 1 <= len(manifest) <= 12
            or not isinstance(scope, list) or not isinstance(sources, list)
            or not isinstance(patch, str) or not patch):
        raise HostBoundaryError("sandbox proposal manifest, paths, or patch are invalid", safe_diagnostic_code="sandbox_proposal_invalid")
    try:
        patch_raw = patch.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise HostBoundaryError("sandbox patch is not valid UTF-8", safe_diagnostic_code="sandbox_proposal_invalid") from exc
    if len(patch_raw) > 256 * 1024:
        raise HostBoundaryError("sandbox patch exceeds the host byte limit", safe_diagnostic_code="sandbox_proposal_invalid")
    validation = proposal.get("validation")
    if (not isinstance(validation, Mapping) or set(validation) != {"files", "changed_files", "preflight"}
            or not isinstance(validation.get("files"), list)
            or isinstance(validation.get("changed_files"), bool)
            or not isinstance(validation.get("changed_files"), int)):
        raise HostBoundaryError("sandbox candidate validation metadata is invalid", safe_diagnostic_code="sandbox_candidate_manifest_invalid")
    preflight = validation.get("preflight")
    candidate_rows = preflight.get("files") if isinstance(preflight, Mapping) else None
    if (not isinstance(preflight, Mapping) or set(preflight) != {"applied_in_memory", "files"}
            or preflight.get("applied_in_memory") is not True
            or not isinstance(candidate_rows, list) or not 1 <= len(candidate_rows) <= 20):
        raise HostBoundaryError("sandbox candidate snapshot metadata is invalid", safe_diagnostic_code="sandbox_candidate_manifest_invalid")
    candidate_paths = []
    for row in candidate_rows:
        if (not isinstance(row, Mapping) or set(row) != {"path", "size", "sha256"}
                or not isinstance(row.get("path"), str)
                or not isinstance(row.get("sha256"), str) or not _SHA256.fullmatch(row["sha256"])
                or isinstance(row.get("size"), bool) or not isinstance(row.get("size"), int)
                or not 0 <= row["size"] <= 128 * 1024):
            raise HostBoundaryError("sandbox candidate manifest row is invalid", safe_diagnostic_code="sandbox_candidate_manifest_invalid")
        candidate_paths.append(row["path"])
    if (candidate_paths != sorted(candidate_paths) or len(set(candidate_paths)) != len(candidate_paths)
            or validation.get("files") != candidate_paths
            or validation.get("changed_files") != len(candidate_paths)
            or not set(candidate_paths).issubset(set(plan.get("scope_paths", [])))):
        raise HostBoundaryError("sandbox candidate manifest paths do not match the exact write scope", safe_diagnostic_code="sandbox_candidate_manifest_invalid")
    candidate_digest = _sha256(candidate_rows)
    manifest_paths = []
    for row in manifest:
        if (not isinstance(row, Mapping) or set(row) != {"path", "blob_sha", "sha256", "size"}
                or not isinstance(row.get("path"), str)
                or not isinstance(row.get("blob_sha"), str) or not re.fullmatch(r"[0-9a-f]{40}", row["blob_sha"])
                or not isinstance(row.get("sha256"), str) or not _SHA256.fullmatch(row["sha256"])
                or isinstance(row.get("size"), bool) or not isinstance(row.get("size"), int)
                or not 0 <= row["size"] <= 128 * 1024):
            raise HostBoundaryError("sandbox source manifest row is invalid", safe_diagnostic_code="sandbox_proposal_manifest_invalid")
        manifest_paths.append(row["path"])
    expected_paths = sorted(set(plan.get("scope_paths", [])) | set(plan.get("source_paths", [])))
    if (manifest_paths != sorted(manifest_paths) or len(set(manifest_paths)) != len(manifest_paths)
            or manifest_paths != expected_paths):
        raise HostBoundaryError("sandbox source manifest paths do not match the plan", safe_diagnostic_code="sandbox_proposal_manifest_invalid")
    manifest_digest = _sha256(sorted(manifest, key=lambda row: row["path"]))
    if (proposal.get("schema_version") != 1
            or proposal.get("domain") != "infrastructure"
            or proposal.get("repository") != task.get("repository")
            or proposal.get("issue_number") != task.get("issue_number")
            or proposal.get("issue_updated_at") != task.get("updated_at")
            or proposal.get("task_fingerprint") != plan.get("task_fingerprint")
            or type(proposal.get("task_manifest_version")) is not int
            or proposal.get("task_manifest_version") != task.get("schema_version")
            or proposal.get("acceptance_criteria") != task.get("acceptance_criteria")
            or proposal.get("acceptance_criteria_sha256") != _sha256(task.get("acceptance_criteria"))
            or proposal.get("external_gate_ids") != task.get("external_gate_ids")
            or proposal.get("source_sha") != plan.get("source_sha")
            or proposal.get("scope_paths") != sorted(plan.get("scope_paths", []))
            or proposal.get("source_paths") != sorted(plan.get("source_paths", []))
            or proposal.get("source_manifest_sha256") != manifest_digest
            or proposal.get("candidate_snapshot_sha256") != candidate_digest
            or proposal.get("patch_sha256") != hashlib.sha256(patch_raw).hexdigest()
            or _sha256(dict(proposal)) != proposal_digest
            or proposal.get("applied") is not False
            or proposal.get("commands_run") is not False
            or proposal.get("tests_run") is not False
            or not isinstance(proposal.get("validation"), Mapping)):
        raise HostBoundaryError("sandbox proposal identity or no-write contract is invalid", safe_diagnostic_code="sandbox_proposal_identity_invalid")
    return proposal, proposal_digest

def _validate_host_task_plan(task: Mapping[str, Any], plan: Mapping[str, Any]) -> None:
    """Reject unauthorized plan paths before reading or mounting any private source."""
    task_fields = {
        "repository", "issue_number", "state", "labels", "source_url", "updated_at",
        "title", "body", "source_sha", "scope_paths", "source_paths", "domain",
        "schema_version", "acceptance_criteria", "external_gate_ids",
    }
    plan_fields = {
        "domain", "issue_number", "source_sha", "decision", "scope_paths",
        "source_paths", "task_fingerprint", "summary", "block_reason_code",
        "schema_version", "acceptance_criteria", "external_gate_ids",
    }
    if (not isinstance(task, Mapping) or set(task) != task_fields
            or not isinstance(plan, Mapping) or set(plan) != plan_fields):
        raise HostBoundaryError("task or plan shape is invalid", safe_diagnostic_code="host_task_plan_invalid")
    number = task.get("issue_number")
    if (task.get("domain") != "infrastructure"
            or task.get("repository") != "RelictSNG/Humshri-GPT"
            or type(number) is not int or not 1 <= number <= 2**31 - 1
            or task.get("state") != "open"
            or task.get("source_url") != f"https://github.com/RelictSNG/Humshri-GPT/issues/{number}"
            or not isinstance(task.get("title"), str) or not 1 <= len(task["title"]) <= 256 or not task["title"].startswith("[INFRA-PLANNER] ")
            or not isinstance(task.get("body"), str) or len(task["body"]) > 20_000
            or not isinstance(task.get("updated_at"), str) or not 1 <= len(task["updated_at"]) <= 64
            or not isinstance(task.get("labels"), list)
            or any(not isinstance(label, str) for label in task["labels"])
            or not {"documentation", "github_actions"}.issubset(set(task["labels"]))
            or {"agent-task", "ai-ready"}.intersection(set(task["labels"]))):
        raise HostBoundaryError("task identity or infrastructure authorization is invalid",
                                safe_diagnostic_code="host_task_identity_invalid")
    source_sha = task.get("source_sha")
    if not isinstance(source_sha, str) or not _SHA40.fullmatch(source_sha):
        raise HostBoundaryError("task source pin is invalid", safe_diagnostic_code="host_task_source_invalid")
    version = task.get("schema_version")
    criteria = task.get("acceptance_criteria")
    gates = task.get("external_gate_ids")
    if type(version) is not int or version not in {1, 2}:
        raise HostBoundaryError("task manifest version is invalid", safe_diagnostic_code="host_manifest_invalid")
    if version == 1 and (criteria != [] or gates != []):
        raise HostBoundaryError("legacy manifest cannot carry criteria or gates", safe_diagnostic_code="host_manifest_invalid")
    if version == 2:
        if (not isinstance(criteria, list) or not 1 <= len(criteria) <= 20
                or any(not isinstance(item, str) or not 1 <= len(item) <= 500
                       or not item.strip() or item.strip() != item
                       or unicodedata.normalize("NFC", item) != item
                       or any(unicodedata.category(ch) in {"Cc", "Cf", "Cs"} for ch in item)
                       for item in criteria)
                or len(set(criteria)) != len(criteria)
                or not isinstance(gates, list) or len(gates) > 10
                or any(not isinstance(item, str) or not _GATE_ID.fullmatch(item) for item in gates)
                or len(set(gates)) != len(gates)):
            raise HostBoundaryError("manifest criteria or external gates are invalid", safe_diagnostic_code="host_manifest_invalid")
    if (type(plan.get("schema_version")) is not int or plan.get("schema_version") != version
            or plan.get("acceptance_criteria") != criteria or plan.get("external_gate_ids") != gates):
        raise HostBoundaryError("plan changed the canonical manifest criteria", safe_diagnostic_code="host_manifest_plan_mismatch")
    task_scope, task_reads = task.get("scope_paths"), task.get("source_paths")
    plan_scope, plan_reads = plan.get("scope_paths"), plan.get("source_paths")
    if (not isinstance(task_scope, list) or not 1 <= len(task_scope) <= 20
            or not isinstance(task_reads, list) or not 1 <= len(task_reads) <= 4
            or not isinstance(plan_scope, list) or not 1 <= len(plan_scope) <= 20
            or not isinstance(plan_reads, list) or not 1 <= len(plan_reads) <= 4):
        raise HostBoundaryError("task or plan path bounds are invalid", safe_diagnostic_code="host_task_scope_invalid")
    task_scope = [_source_path(path) for path in task_scope]
    task_reads = [_source_path(path) for path in task_reads]
    plan_scope = [_source_path(path) for path in plan_scope]
    plan_reads = [_source_path(path) for path in plan_reads]
    if (len(set(task_scope)) != len(task_scope) or len(set(task_reads)) != len(task_reads)
            or len(set(plan_scope)) != len(plan_scope) or len(set(plan_reads)) != len(plan_reads)
            or set(task_scope).intersection(task_reads)
            or set(plan_scope).intersection(plan_reads)
            or not set(plan_scope).issubset(task_scope)
            or not set(plan_reads).issubset(task_reads)
            or _SANDBOX_WORKER_PATH in set(plan_scope + plan_reads)):
        raise HostBoundaryError("plan exceeds the exact task-authorized source/write scope",
                                safe_diagnostic_code="host_task_scope_invalid")
    if (plan.get("domain") != "infrastructure" or plan.get("issue_number") != number
            or plan.get("source_sha") != source_sha or plan.get("decision") != "READY"
            or plan.get("block_reason_code") != "none"
            or not isinstance(plan.get("summary"), str) or not 1 <= len(plan["summary"]) <= 1200):
        raise HostBoundaryError("plan is not READY for the exact task identity",
                                safe_diagnostic_code="host_plan_identity_invalid")
    identity = {
        "domain": "infrastructure",
        "repository": task["repository"],
        "issue_number": number,
        "updated_at": task["updated_at"],
        "source_sha": source_sha,
        "scope_paths": sorted(task_scope),
        "source_paths": sorted(task_reads),
        "schema_version": version,
        "acceptance_criteria": criteria,
        "external_gate_ids": gates,
    }
    fingerprint = _task_fingerprint(identity)
    if plan.get("task_fingerprint") != fingerprint:
        raise HostBoundaryError("plan fingerprint is stale for the current task",
                                safe_diagnostic_code="host_task_fingerprint_mismatch")


def _require_fresh_task(
    revalidate: Callable[[Mapping[str, Any], Mapping[str, Any]], bool],
    task: Mapping[str, Any],
    plan: Mapping[str, Any],
    *,
    stage: str,
) -> None:
    """Fail closed when the exact original issue no longer matches its plan."""
    print("HOST_PHASE_START=issue_revalidation", flush=True)
    try:
        fresh = revalidate(task, plan)
    except Exception as exc:
        raise HostBoundaryError(
            "task freshness check failed " + stage,
            safe_diagnostic_code="task_freshness_failed",
        ) from exc
    if fresh is not True:
        raise HostBoundaryError(
            "task changed " + stage,
            safe_diagnostic_code="task_stale",
        )
    print("HOST_PHASE_OK=issue_revalidation", flush=True)


def make_exact_issue_revalidator(
    fetch_response: Callable[[str], Any],
    revalidate_issue: Callable[[Callable[[str], Any], Mapping[str, Any]], Mapping[str, Any]],
) -> Callable[[Mapping[str, Any], Mapping[str, Any]], bool]:
    """Bind the private exact-issue validator to a fixed read-only fetch adapter.

    The private validator constructs the sole repository/issue endpoint from the
    original task. This wrapper accepts only an exact refreshed task envelope;
    it never accepts model-selected identity or endpoint fields.
    """
    if not callable(fetch_response) or not callable(revalidate_issue):
        raise HostBoundaryError(
            "exact issue revalidation adapters are incomplete",
            safe_diagnostic_code="task_revalidation_adapter_missing",
        )

    def revalidate(task: Mapping[str, Any], plan: Mapping[str, Any]) -> bool:
        _validate_host_task_plan(task, plan)
        refreshed = revalidate_issue(fetch_response, task)
        if not isinstance(refreshed, Mapping) or refreshed.get("domain") != "infrastructure":
            return False
        original = {key: value for key, value in task.items() if key != "domain"}
        normalized = {key: value for key, value in refreshed.items() if key != "domain"}
        return normalized == original

    return revalidate


def make_environment_issue_revalidator(
    environment: Any,
    revalidate_issue: Callable[[Callable[[str], Any], Mapping[str, Any]], Mapping[str, Any]],
) -> Callable[[Mapping[str, Any], Mapping[str, Any]], bool]:
    """Compose the token-popping fixed GET adapter with the private validator."""
    from tools.ci.github_issue_read_adapter import make_github_issue_fetcher

    fetch_response = make_github_issue_fetcher(environment)
    return make_exact_issue_revalidator(fetch_response, revalidate_issue)


def run_proposal_pipeline(
    task: Mapping[str, Any],
    plan: Mapping[str, Any],
    files: list[Mapping[str, Any]],
    *,
    sandbox: Callable[[Mapping[str, Any]], Mapping[str, Any]],
    infer: Callable[[Mapping[str, Any]], Mapping[str, Any]],
    revalidate: Callable[[Mapping[str, Any], Mapping[str, Any]], bool],
    store: Callable[[Mapping[str, Any]], Mapping[str, Any]],
    reviewer_gate: Callable[[Mapping[str, Any], Mapping[str, Any], Mapping[str, Any], list[Mapping[str, Any]]], Mapping[str, Any]] | None = None,
    draft_publisher: Callable[[Mapping[str, Any], Mapping[str, Any], Mapping[str, Any], Mapping[str, Any]], Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build, validate, test, review and only then privately store a proposal."""
    if not all(callable(fn) for fn in (sandbox, infer, revalidate, store)):
        raise HostBoundaryError("host adapters are incomplete", safe_diagnostic_code="host_adapter_missing")
    if not isinstance(task, Mapping) or not isinstance(plan, Mapping) or not isinstance(files, list):
        raise HostBoundaryError("host task input is invalid", safe_diagnostic_code="host_input_invalid")
    _validate_host_task_plan(task, plan)

    # Revalidate before any sandbox request is constructed from task/source data.
    _require_fresh_task(revalidate, task, plan, stage="before developer request")
    request_envelope = {"schema_version": 1, "phase": "request", "task": dict(task), "plan": dict(plan), "files": files}
    try:
        request_result = sandbox(request_envelope)
        request = _validate_request(request_result, task, plan)
    except HostBoundaryError:
        raise
    except Exception as exc:
        raise HostBoundaryError("sandbox request phase failed", safe_diagnostic_code="sandbox_request_failed") from exc

    _require_fresh_task(revalidate, task, plan, stage="before inference")

    try:
        response = infer(request)
    except Exception as exc:
        raise HostBoundaryError("inference failed; no retry was attempted", safe_diagnostic_code="inference_failed") from exc
    if (not isinstance(response, Mapping)
            or set(response) != {"schema_version", "request_sha256", "tool_calls"}
            or response.get("schema_version") != 1
            or response.get("request_sha256") != request["request_sha256"]
            or not isinstance(response.get("tool_calls"), list)):
        raise HostBoundaryError("inference response envelope is invalid", safe_diagnostic_code="inference_response_invalid")

    _require_fresh_task(revalidate, task, plan, stage="after inference")

    response_envelope = {
        "schema_version": 1, "phase": "response",
        "task": dict(task), "plan": dict(plan), "files": files,
        "response": dict(response),
    }
    try:
        proposal_result = sandbox(response_envelope)
        proposal, proposal_digest = _validate_proposal(proposal_result, task, plan)
    except HostBoundaryError as exc:
        safe_code = getattr(exc, "safe_diagnostic_code", "missing")
        if isinstance(safe_code, str) and re.fullmatch(r"[a-z0-9_]{1,48}", safe_code):
            print("HOST_SANDBOX_RESPONSE_DIAGNOSTIC_CODE=" + safe_code, flush=True)
        else:
            print("HOST_SANDBOX_RESPONSE_DIAGNOSTIC_CODE=invalid", flush=True)
        raise
    except Exception as exc:
        raise HostBoundaryError("sandbox response phase failed", safe_diagnostic_code="sandbox_response_failed") from exc

    candidate_envelope = {
        "schema_version": 1, "phase": "candidate",
        "task": dict(task), "plan": dict(plan), "files": files,
        "response": dict(response),
    }
    try:
        candidate_result = sandbox(candidate_envelope)
        candidate_rows = _validate_candidate_snapshot(candidate_result, proposal, plan)
    except HostBoundaryError:
        raise
    except Exception as exc:
        raise HostBoundaryError("sandbox candidate phase failed", safe_diagnostic_code="sandbox_candidate_failed") from exc

    if not callable(reviewer_gate):
        raise HostBoundaryError("Reviewer approval is required before private storage",
                                safe_diagnostic_code="reviewer_adapter_missing")
    _require_fresh_task(revalidate, task, plan, stage="before Reviewer")
    try:
        reviewer_result = reviewer_gate(task, plan, proposal, candidate_rows)
    except HostBoundaryError:
        raise
    except Exception as exc:
        raise HostBoundaryError("Reviewer gate failed; proposal was not stored",
                                safe_diagnostic_code="reviewer_gate_failed") from exc
    if (not isinstance(reviewer_result, Mapping)
            or set(reviewer_result) not in ({"status", "reviewer_envelope_sha256", "review_sha256",
                                        "criterion_coverage", "candidate_tests_run"},
                                       {"status", "reviewer_envelope_sha256", "review_sha256",
                                        "criterion_coverage", "candidate_tests_run", "reviewer_input_envelope",
                                        "reviewer_result", "test_evidence"})
            or reviewer_result.get("status") != "candidate_review_approved"
            or not isinstance(reviewer_result.get("reviewer_envelope_sha256"), str)
            or not _SHA256.fullmatch(reviewer_result["reviewer_envelope_sha256"])
            or not isinstance(reviewer_result.get("review_sha256"), str)
            or not _SHA256.fullmatch(reviewer_result["review_sha256"])
            or not isinstance(reviewer_result.get("criterion_coverage"), list)
            or len(reviewer_result["criterion_coverage"]) != len(task.get("acceptance_criteria", []))
            or type(reviewer_result.get("candidate_tests_run")) is not int
            or reviewer_result["candidate_tests_run"] < 1):
        raise HostBoundaryError("Reviewer approval receipt is invalid; proposal was not stored",
                                safe_diagnostic_code="reviewer_receipt_invalid")

    if callable(draft_publisher):
        _require_fresh_task(revalidate, task, plan, stage="before Attestor and Draft Publisher")
    else:
        _require_fresh_task(revalidate, task, plan, stage="before private storage")

    if callable(draft_publisher):
        try:
            publication = draft_publisher(task, plan, proposal, reviewer_result)
        except HostBoundaryError:
            raise
        except Exception as exc:
            raise HostBoundaryError("Attestor or Draft Publisher failed; no PR was created",
                                    safe_diagnostic_code="draft_publisher_failed") from exc
        if (not isinstance(publication, Mapping)
                or set(publication) != {"title", "body", "draft", "auto_merge", "task_acceptance_complete", "attestation_sha256"}
                or publication.get("draft") is not True or publication.get("auto_merge") is not False
                or not isinstance(publication.get("title"), str)
                or not isinstance(publication.get("body"), str)
                or type(publication.get("task_acceptance_complete")) is not bool
                or not isinstance(publication.get("attestation_sha256"), str)
                or not _SHA256.fullmatch(publication["attestation_sha256"])):
            raise HostBoundaryError("Draft Publisher result is invalid",
                                    safe_diagnostic_code="draft_publisher_result_invalid")
        return {
            "status": "draft_ready", "proposal_sha256": proposal_digest,
            "reviewer_envelope_sha256": reviewer_result["reviewer_envelope_sha256"],
            "review_sha256": reviewer_result["review_sha256"],
            "candidate_tests_run": reviewer_result["candidate_tests_run"],
            "candidate_review_approved": True,
            "task_acceptance_complete": publication["task_acceptance_complete"],
            "publication": dict(publication),
        }

    try:
        receipt = store(proposal)
    except Exception as exc:
        raise HostBoundaryError("private proposal storage failed", safe_diagnostic_code="proposal_sink_failed") from exc
    if (not isinstance(receipt, Mapping) or set(receipt) != {"receipt_id"}
            or not isinstance(receipt.get("receipt_id"), str)
            or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", receipt["receipt_id"])):
        raise HostBoundaryError("private proposal receipt is invalid", safe_diagnostic_code="proposal_sink_receipt_invalid")
    return {
        "status": "stored", "receipt_id": receipt["receipt_id"],
        "proposal_sha256": proposal_digest,
        "reviewer_envelope_sha256": reviewer_result["reviewer_envelope_sha256"],
        "review_sha256": reviewer_result["review_sha256"],
        "candidate_tests_run": reviewer_result["candidate_tests_run"],
        "candidate_review_approved": True,
        "task_acceptance_complete": False,
    }


def run_synthetic_infrastructure_dry_run(
    task: Mapping[str, Any],
    plan: Mapping[str, Any],
    source_dir: str | Path,
    source_sha: str,
    *,
    image: str,
    developer_tool_calls: list[Mapping[str, Any]],
    reviewer_response: str,
    workflow_run_id: str,
    workflow_run_attempt: int,
    job_id: str,
) -> dict[str, Any]:
    """Run the full infrastructure handoff with static synthetic agent outputs.

    This entrypoint has no model, queue, lease, GitHub-write, or storage adapter.
    It executes the pinned networkless Developer/Reviewer/Attestor workers and
    fixed candidate test registry. The only agent outputs are caller-supplied
    bounded fixtures; any attempt to invoke the generic storage callback fails.
    """
    _validate_host_task_plan(task, plan)
    if "physical_device_test" not in task.get("external_gate_ids", []):
        raise HostBoundaryError(
            "synthetic dry-run requires the physical-device gate to remain pending",
            safe_diagnostic_code="dry_run_physical_gate_required",
        )
    if (not isinstance(source_sha, str) or source_sha != task.get("source_sha")
            or source_sha != plan.get("source_sha") or not _SHA40.fullmatch(source_sha)):
        raise HostBoundaryError("dry-run source pin does not match the task and plan",
                                safe_diagnostic_code="dry_run_source_pin_invalid")
    if (not isinstance(developer_tool_calls, list) or not 1 <= len(developer_tool_calls) <= 4):
        raise HostBoundaryError("synthetic Developer response is outside its bounds",
                                safe_diagnostic_code="dry_run_developer_fixture_invalid")
    try:
        fixture_bytes = _canonical_bytes(developer_tool_calls)
    except HostBoundaryError as exc:
        raise HostBoundaryError("synthetic Developer fixture is not valid JSON",
                                safe_diagnostic_code="dry_run_developer_fixture_invalid") from exc
    if len(fixture_bytes) > 32 * 1024:
        raise HostBoundaryError("synthetic Developer fixture exceeds its byte limit",
                                safe_diagnostic_code="dry_run_developer_fixture_invalid")
    if (not isinstance(reviewer_response, str)
            or not 1 <= len(reviewer_response.encode("utf-8")) <= 8 * 1024):
        raise HostBoundaryError("synthetic Reviewer response is outside its bounds",
                                safe_diagnostic_code="dry_run_reviewer_fixture_invalid")
    if (not isinstance(workflow_run_id, str) or not re.fullmatch(r"[0-9]{1,20}", workflow_run_id)
            or type(workflow_run_attempt) is not int or not 1 <= workflow_run_attempt <= 100
            or not isinstance(job_id, str) or not re.fullmatch(r"[0-9]{1,20}", job_id)):
        raise HostBoundaryError("dry-run workflow identity is invalid",
                                safe_diagnostic_code="dry_run_workflow_identity_invalid")

    calls = {"developer_fixture": 0, "reviewer_fixture": 0, "store": 0, "revalidate": 0}

    def synthetic_inference(request: Mapping[str, Any]) -> Mapping[str, Any]:
        calls["developer_fixture"] += 1
        if calls["developer_fixture"] != 1:
            raise HostBoundaryError("synthetic Developer fixture was requested more than once",
                                    safe_diagnostic_code="dry_run_duplicate_developer_call")
        return {
            "schema_version": 1,
            "request_sha256": request["request_sha256"],
            "tool_calls": developer_tool_calls,
        }

    def synthetic_reviewer_inference(_envelope: Mapping[str, Any]) -> str:
        calls["reviewer_fixture"] += 1
        if calls["reviewer_fixture"] != 1:
            raise HostBoundaryError("synthetic Reviewer fixture was requested more than once",
                                    safe_diagnostic_code="dry_run_duplicate_reviewer_call")
        return reviewer_response

    def revalidate_pinned_checkout(current_task: Mapping[str, Any],
                                   current_plan: Mapping[str, Any]) -> bool:
        calls["revalidate"] += 1
        try:
            root = Path(source_dir).resolve(strict=True)
            head = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
                capture_output=True, timeout=10, check=False,
            )
            current_head = head.stdout.decode("ascii").strip() if head.returncode == 0 else ""
        except (OSError, RuntimeError, UnicodeError, subprocess.SubprocessError):
            return False
        return (
            current_head == source_sha
            and current_task.get("source_sha") == source_sha
            and current_plan.get("source_sha") == source_sha
            and current_plan.get("task_fingerprint") == plan.get("task_fingerprint")
            and current_task.get("issue_number") == task.get("issue_number")
        )

    def forbidden_store(_proposal: Mapping[str, Any]) -> Mapping[str, Any]:
        calls["store"] += 1
        raise HostBoundaryError("dry-run cannot write proposals to a sink",
                                safe_diagnostic_code="dry_run_storage_forbidden")

    result = run_checked_out_source_pipeline(
        task, plan, source_dir, source_sha,
        image=image,
        infer=synthetic_inference,
        revalidate=revalidate_pinned_checkout,
        store=forbidden_store,
        reviewer_infer=synthetic_reviewer_inference,
        workflow_run_id=workflow_run_id,
        workflow_run_attempt=workflow_run_attempt,
        job_id=job_id,
    )
    publication = result.get("publication") if isinstance(result, Mapping) else None
    if (calls != {"developer_fixture": 1, "reviewer_fixture": 1, "store": 0, "revalidate": 7}
            or result.get("status") != "draft_ready"
            or result.get("candidate_review_approved") is not True
            or result.get("task_acceptance_complete") is not False
            or not isinstance(publication, Mapping)
            or publication.get("draft") is not True
            or publication.get("auto_merge") is not False
            or publication.get("task_acceptance_complete") is not False
            or "physical_device_test" not in publication.get("body", "")):
        raise HostBoundaryError("synthetic dry-run did not preserve all no-write and external-gate invariants",
                                safe_diagnostic_code="dry_run_invariant_failed")
    for field in ("proposal_sha256", "reviewer_envelope_sha256", "review_sha256"):
        if not isinstance(result.get(field), str) or not _SHA256.fullmatch(result[field]):
            raise HostBoundaryError("synthetic dry-run returned invalid evidence metadata",
                                    safe_diagnostic_code="dry_run_evidence_invalid")
    if type(result.get("candidate_tests_run")) is not int or result["candidate_tests_run"] < 1:
        raise HostBoundaryError("synthetic dry-run did not execute candidate tests",
                                safe_diagnostic_code="dry_run_tests_missing")

    # Return metadata only. Candidate patch, Reviewer body and draft PR body
    # never leave the isolated worker boundary through this entrypoint.
    return {
        "status": "synthetic_dry_run_ready",
        "source_sha": source_sha,
        "task_fingerprint": plan["task_fingerprint"],
        "proposal_sha256": result["proposal_sha256"],
        "reviewer_envelope_sha256": result["reviewer_envelope_sha256"],
        "review_sha256": result["review_sha256"],
        "candidate_tests_run": result["candidate_tests_run"],
        "candidate_review_approved": True,
        "draft": True,
        "auto_merge": False,
        "task_acceptance_complete": False,
        "pending_external_gate_ids": list(task["external_gate_ids"]),
        "developer_fixture_calls": calls["developer_fixture"],
        "reviewer_fixture_calls": calls["reviewer_fixture"],
        "storage_writes": calls["store"],
        "local_revalidations": calls["revalidate"],
        "live_model_requests": 0,
        "lease_acquisitions": 0,
        "github_writes": 0,
    }


_SOURCE_ROOTS = ("tools/agent_runtime/", "tools/agent_protocol/", "tests/agent_runtime/",
                 "tests/agent_protocol/", "tools/ci/", "PROJECT_MEMORY/")
_MAX_SOURCE_FILES = 12
_MAX_SOURCE_FILE_BYTES = 128 * 1024
_MAX_SOURCE_TOTAL_BYTES = 512 * 1024
_SANDBOX_WORKER_PATH = "tools/agent_runtime/infrastructure_developer_sandbox.py"
_SANDBOX_WORKER_BLOB_SHA = "2046dd07d7eeb13c0a9f668ac0652aa7d2d015bf"
_REVIEWER_RUNTIME_BLOBS = {
    "tools/agent_runtime/infrastructure_attestor.py": "7cf7d0a9e944a9abfe749900008fa0a2c4b5006c",
    "tools/agent_runtime/infrastructure_draft_publisher.py": "a6390c584d6c6c49be3620a9772fe8f14292e66f",
    "tools/agent_runtime/infrastructure_developer.py": "3daac956874807dd2128d07afa524e3142906db6",
    "tools/agent_runtime/infrastructure_patch_validator.py": "53e2d5d8a09f545d6fbae5689502f08f9361392f",
    "tools/agent_runtime/infrastructure_reviewer_contract.py": "ee66b9eda7423d5213b06bbce046f0c6aa691572",
    "tools/agent_runtime/infrastructure_task.py": "f890419c6a0b95edc41c54d262b20552657ddccc",
    "tools/agent_runtime/secret_scanner.py": "ae27ad86c32e386dfaa6cf31acbd79230d6ab7e9",
}


def _source_path(value: Any) -> str:
    if (not isinstance(value, str) or not 1 <= len(value) <= 500
            or value.startswith("/") or "\\" in value
            or any(part in {"", ".", ".."} for part in value.split("/"))
            or any(ord(char) < 32 or ord(char) == 127 for char in value)
            or not value.startswith(_SOURCE_ROOTS)):
        raise HostBoundaryError("source path is outside the pinned infrastructure allowlist",
                                safe_diagnostic_code="source_path_invalid")
    if any(part.casefold() in {".git", ".github", "app", "build", "dist", "secrets", "credentials",
                               "signing", "keystore", "node_modules"} for part in value.split("/")):
        raise HostBoundaryError("source path enters a forbidden directory",
                                safe_diagnostic_code="source_path_invalid")
    return value


def _git_blob_sha(raw: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def _read_pinned_git_blob(root: Path, source_sha: str, relative: str) -> tuple[bytes, str]:
    """Read one regular file from the exact Git tree, never from a dirty worktree."""
    try:
        tree = subprocess.run(
            ["git", "-C", str(root), "ls-tree", "-z", source_sha, "--", relative],
            capture_output=True, timeout=10, check=False,
        )
        if tree.returncode != 0:
            raise OSError("git tree lookup failed")
        entries = tree.stdout.split(b"\0")
        entries = [entry for entry in entries if entry]
        if len(entries) != 1:
            raise OSError("path is absent or ambiguous in pinned tree")
        metadata, found_path = entries[0].split(b"\t", 1)
        mode, object_type, blob = metadata.decode("ascii").split(" ")
        if found_path.decode("utf-8") != relative or mode not in {"100644", "100755"} or object_type != "blob":
            raise OSError("pinned path is not a regular file")
        blob_sha = blob
        if not re.fullmatch(r"[0-9a-f]{40}", blob_sha):
            raise OSError("pinned blob identity is invalid")
        size_result = subprocess.run(
            ["git", "-C", str(root), "cat-file", "-s", blob_sha],
            capture_output=True, timeout=10, check=False,
        )
        if size_result.returncode != 0:
            raise OSError("pinned blob size lookup failed")
        size_text = size_result.stdout.decode("ascii").strip()
        if not re.fullmatch(r"[0-9]{1,20}", size_text):
            raise OSError("pinned blob size is invalid")
        blob_size = int(size_text)
        if blob_size > _MAX_SOURCE_FILE_BYTES:
            raise HostBoundaryError(
                "pinned source blob exceeds the per-file byte limit",
                safe_diagnostic_code="source_blob_too_large",
            )
        content = subprocess.run(
            ["git", "-C", str(root), "cat-file", "blob", blob_sha],
            capture_output=True, timeout=10, check=False,
        )
        if content.returncode != 0 or len(content.stdout) != blob_size:
            raise OSError("pinned blob read failed or returned an unexpected size")
        return content.stdout, blob_sha
    except (OSError, UnicodeError, ValueError, subprocess.SubprocessError) as exc:
        raise HostBoundaryError("pinned Git source object is unavailable",
                                safe_diagnostic_code="source_git_object_invalid") from exc


def _checkout_snapshot(source_dir: str | Path, source_sha: str,
                       task: Mapping[str, Any], plan: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Read only the exact Planner-approved files from an already pinned checkout."""
    _validate_host_task_plan(task, plan)
    if (not isinstance(source_sha, str) or not _SHA40.fullmatch(source_sha)
            or source_sha != task.get("source_sha") or source_sha != plan.get("source_sha")
            or plan.get("domain") != "infrastructure" or plan.get("decision") != "READY"
            or plan.get("issue_number") != task.get("issue_number")):
        raise HostBoundaryError("checkout commit does not match the READY task plan",
                                safe_diagnostic_code="source_commit_mismatch")
    paths = plan.get("scope_paths")
    reads = plan.get("source_paths")
    if not isinstance(paths, list) or not isinstance(reads, list):
        raise HostBoundaryError("plan source path lists are invalid", safe_diagnostic_code="source_plan_invalid")
    selected = sorted({_source_path(path) for path in paths + reads})
    if not 1 <= len(selected) <= _MAX_SOURCE_FILES:
        raise HostBoundaryError("plan source file count is outside bounds", safe_diagnostic_code="source_plan_invalid")
    try:
        root = Path(source_dir).resolve(strict=True)
        head = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
            capture_output=True, timeout=10, check=False,
        )
        if head.returncode != 0 or head.stdout.decode("ascii").strip() != source_sha:
            raise OSError("checkout HEAD does not match source pin")
    except (OSError, RuntimeError, UnicodeError, subprocess.SubprocessError) as exc:
        raise HostBoundaryError("pinned checkout identity is invalid",
                                safe_diagnostic_code="source_checkout_unavailable") from exc
    if not root.is_dir():
        raise HostBoundaryError("pinned checkout is not a directory", safe_diagnostic_code="source_checkout_unavailable")
    rows = []
    total = 0
    for relative in selected:
        raw, blob_sha = _trace_phase(
            "reviewer_runtime_pin",
            lambda: _read_pinned_git_blob(root, source_sha, relative),
        )
        total += len(raw)
        if len(raw) > _MAX_SOURCE_FILE_BYTES or total > _MAX_SOURCE_TOTAL_BYTES:
            raise HostBoundaryError("pinned source snapshot exceeds bounds",
                                    safe_diagnostic_code="source_snapshot_too_large")
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HostBoundaryError("pinned source is not UTF-8",
                                    safe_diagnostic_code="source_encoding_invalid") from exc
        rows.append({
            "path": relative, "content": content, "blob_sha": blob_sha,
            "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw), "commit_sha": source_sha,
        })
    return rows

def _stage_source_snapshot(rows: list[Mapping[str, Any]], destination: str | Path) -> Path:
    """Materialize only validated snapshot files; never mount the checkout or its .git."""
    root = Path(destination).resolve()
    root.mkdir(mode=0o755, parents=True, exist_ok=True)
    os.chmod(root, 0o755)
    total = 0
    seen = set()
    for row in rows:
        path = _source_path(row.get("path"))
        if path in seen or set(row) != {"path", "content", "blob_sha", "sha256", "size", "commit_sha"}:
            raise HostBoundaryError("source snapshot row is malformed", safe_diagnostic_code="source_snapshot_invalid")
        seen.add(path)
        content = row.get("content")
        if not isinstance(content, str):
            raise HostBoundaryError("source snapshot content is invalid", safe_diagnostic_code="source_snapshot_invalid")
        raw = content.encode("utf-8")
        total += len(raw)
        if (len(raw) > _MAX_SOURCE_FILE_BYTES or total > _MAX_SOURCE_TOTAL_BYTES
                or row.get("size") != len(raw)
                or row.get("sha256") != hashlib.sha256(raw).hexdigest()
                or row.get("blob_sha") != _git_blob_sha(raw)
                or not isinstance(row.get("commit_sha"), str) or not _SHA40.fullmatch(row["commit_sha"])):
            raise HostBoundaryError("source snapshot digest or size mismatch",
                                    safe_diagnostic_code="source_snapshot_digest_invalid")
        target = root.joinpath(*path.split("/"))
        target.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        cursor = target.parent
        while cursor != root:
            os.chmod(cursor, 0o755)
            cursor = cursor.parent
        try:
            with target.open("xb") as stream:
                stream.write(raw)
            os.chmod(target, 0o644)
        except OSError as exc:
            raise HostBoundaryError("source snapshot could not be staged",
                                    safe_diagnostic_code="source_stage_failed") from exc
    return root




# Commands and their complete source closure are trusted code, never task/model data.
_CANDIDATE_TEST_REGISTRY = {
    "infra-reviewer-contract-v1": {
        "command": (
            "python3", "-m", "unittest",
            "tests.agent_runtime.test_infrastructure_reviewer_contract", "-v",
        ),
        "paths": (
            "tools/agent_runtime/infrastructure_reviewer_contract.py",
            "tools/agent_runtime/infrastructure_task.py",
            "tools/agent_runtime/secret_scanner.py",
            "tests/agent_runtime/test_infrastructure_reviewer_contract.py",
            "tests/agent_runtime/fixtures/infrastructure_host_handoff_sample.py",
        ),
        "candidate_paths": (
            "tools/agent_runtime/infrastructure_reviewer_contract.py",
            "tests/agent_runtime/test_infrastructure_reviewer_contract.py",
            "tests/agent_runtime/fixtures/infrastructure_host_handoff_sample.py",
        ),
    },
    "infra-task-manifest-v1": {
        "command": (
            "python3", "-m", "unittest",
            "tests.agent_runtime.test_infrastructure_task", "-v",
        ),
        "paths": (
            "tools/agent_runtime/infrastructure_task.py",
            "tests/agent_runtime/test_infrastructure_task.py",
        ),
        "candidate_paths": (
            "tools/agent_runtime/infrastructure_task.py",
            "tests/agent_runtime/test_infrastructure_task.py",
        ),
        "pinned_blobs": {
            "tools/agent_runtime/infrastructure_task.py": "f890419c6a0b95edc41c54d262b20552657ddccc",
            "tests/agent_runtime/test_infrastructure_task.py": "ac776f3d2634de59fbf065046608fb1a1609ef8a",
        },
    },
    "infra-issue-intake-v1": {
        "command": (
            "python3", "-m", "unittest",
            "tests.agent_runtime.test_infrastructure_issue_intake",
            "tests.agent_runtime.test_github_issue_intake",
            "tests.agent_runtime.test_secret_scanner",
            "tests.agent_protocol.test_github_api_collector",
            "tests.agent_protocol.test_github_http",
            "tests.agent_protocol.test_github_pagination",
            "tests.agent_protocol.test_github_run_binding",
            "tests.agent_protocol.test_trusted_verdict_gate",
            "-v",
        ),
        "paths": (
            "tools/agent_protocol/diff_identity.py",
            "tools/agent_protocol/git_tree_paths.py",
            "tools/agent_protocol/github_api_collector.py",
            "tools/agent_protocol/github_http.py",
            "tools/agent_protocol/github_jobs.py",
            "tools/agent_protocol/github_pagination.py",
            "tools/agent_protocol/github_run_binding.py",
            "tools/agent_protocol/verdict_gate.py",
            "tools/agent_runtime/github_issue_intake.py",
            "tools/agent_runtime/infrastructure_issue_intake.py",
            "tools/agent_runtime/infrastructure_task.py",
            "tools/agent_runtime/secret_scanner.py",
            "tests/agent_protocol/test_github_api_collector.py",
            "tests/agent_protocol/test_github_http.py",
            "tests/agent_protocol/test_github_pagination.py",
            "tests/agent_protocol/test_github_run_binding.py",
            "tests/agent_protocol/test_trusted_verdict_gate.py",
            "tests/agent_runtime/test_github_issue_intake.py",
            "tests/agent_runtime/test_infrastructure_issue_intake.py",
            "tests/agent_runtime/test_secret_scanner.py",
        ),
        "candidate_paths": (
            "tests/agent_runtime/test_infrastructure_issue_intake.py",
            "tools/agent_runtime/infrastructure_issue_intake.py",
        ),
        "pinned_blobs": {
            "tools/agent_protocol/diff_identity.py": "fbe0333bd0c257528ea6f2b4b6e3711f880a0e89",
            "tools/agent_protocol/git_tree_paths.py": "99a69125aba74d9eab038d64e70659630dd38c9d",
            "tools/agent_protocol/github_api_collector.py": "b3649b958ae63619dc126fb675875a3327484c60",
            "tools/agent_protocol/github_http.py": "31203f446422c56675d23cf35117a9abf19cbe83",
            "tools/agent_protocol/github_jobs.py": "95c8eab9eae1c6823db944b44b52a01426a14aa5",
            "tools/agent_protocol/github_pagination.py": "801f06c4473216933036eacdbd3fc27e95124e93",
            "tools/agent_protocol/github_run_binding.py": "a99eaf9e699cc8be56dbf3fd1c85dce031a05917",
            "tools/agent_protocol/verdict_gate.py": "4710b7f15a1862250e310745a6f14071794cca5b",
            "tools/agent_runtime/github_issue_intake.py": "ae0dd44feea7b87ce5adca7ba69e9bc86eb5daac",
            "tools/agent_runtime/infrastructure_issue_intake.py": "6d82e8ec97b8eb87f63f0ec471f0852e85a6d8ec",
            "tools/agent_runtime/infrastructure_task.py": "f890419c6a0b95edc41c54d262b20552657ddccc",
            "tools/agent_runtime/secret_scanner.py": "ae27ad86c32e386dfaa6cf31acbd79230d6ab7e9",
            "tests/agent_protocol/test_github_api_collector.py": "693a313e1e2cc2d2880e6361fe7ad5133bd551cd",
            "tests/agent_protocol/test_github_http.py": "09677e10919f1fe2394cecc5344a0dff58392f15",
            "tests/agent_protocol/test_github_pagination.py": "2583300d1cbed7c069f41d3213bc26232f48102c",
            "tests/agent_protocol/test_github_run_binding.py": "69b2f8b29251d74afc29b6273d22721043e9f71d",
            "tests/agent_protocol/test_trusted_verdict_gate.py": "b324b96457f096bbc6ce4d665eac77f6cfa8d29f",
            "tests/agent_runtime/test_github_issue_intake.py": "6cda8861da79c5b7ec2b79f74e10adf5fb4f78d0",
            "tests/agent_runtime/test_infrastructure_issue_intake.py": "19f9301556e61d928bb32e6bc13bcf8c51c66c1a",
            "tests/agent_runtime/test_secret_scanner.py": "7089e807a6706147e1097a672d0be73e0f07bf4a",
        },
    },
}
_CANDIDATE_TEST_TIMEOUT_SECONDS = 120
_CANDIDATE_TEST_MAX_LOG_BYTES = 1024 * 1024


def select_candidate_test_registry(candidate_paths: list[str]) -> str:
    """Select exactly one host-owned registry from canonical candidate paths."""
    if not isinstance(candidate_paths, list) or not 1 <= len(candidate_paths) <= 20:
        raise HostBoundaryError("candidate path set is invalid", safe_diagnostic_code="candidate_snapshot_invalid")
    normalized = [_source_path(path) for path in candidate_paths]
    if len(set(normalized)) != len(normalized):
        raise HostBoundaryError("candidate paths contain duplicates", safe_diagnostic_code="candidate_snapshot_duplicate_path")
    touched = {
        registry_id
        for registry_id, entry in _CANDIDATE_TEST_REGISTRY.items()
        if set(normalized) & set(entry["candidate_paths"])
    }
    matches = [
        registry_id for registry_id, entry in _CANDIDATE_TEST_REGISTRY.items()
        if set(normalized).issubset(set(entry["candidate_paths"]))
    ]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1 or len(touched) > 1:
        raise HostBoundaryError("candidate spans incompatible fixed test registries",
                                safe_diagnostic_code="candidate_test_registry_mixed")
    if len(touched) == 1:
        raise HostBoundaryError("candidate includes paths outside its fixed test registry",
                                safe_diagnostic_code="candidate_snapshot_registry_mismatch")
    raise HostBoundaryError("candidate paths match no fixed test registry",
                            safe_diagnostic_code="candidate_test_registry_unknown")


def run_candidate_test_suite(
    source_dir: str | Path,
    source_sha: str,
    candidate_files: list[Mapping[str, Any]],
    candidate_snapshot_sha256: str,
    *,
    image: str,
    registry_id: str | None = None,
    runner: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Run one fixed infrastructure test suite against a staged candidate tree.

    The registry owns both the command and its complete source closure. No
    command, path, environment variable, or image is accepted from task/model
    output. The private checkout and candidate input remain untouched.
    """
    if not isinstance(source_sha, str) or not _SHA40.fullmatch(source_sha):
        raise HostBoundaryError("candidate source pin is invalid", safe_diagnostic_code="candidate_source_invalid")
    if not isinstance(image, str) or not _IMAGE_DIGEST.fullmatch(image):
        raise HostBoundaryError("candidate test image must be digest-pinned", safe_diagnostic_code="candidate_test_image_unpinned")
    if not isinstance(candidate_files, list) or not 1 <= len(candidate_files) <= 20:
        raise HostBoundaryError("candidate file list is invalid", safe_diagnostic_code="candidate_snapshot_invalid")

    candidate_rows: list[dict[str, Any]] = []
    candidate_manifest: list[dict[str, Any]] = []
    candidate_paths: list[str] = []
    total = 0
    for row in candidate_files:
        if (not isinstance(row, Mapping)
                or set(row) != {"path", "content", "size", "sha256"}
                or not isinstance(row.get("content"), str)
                or not isinstance(row.get("size"), int) or isinstance(row.get("size"), bool)
                or not isinstance(row.get("sha256"), str) or not _SHA256.fullmatch(row["sha256"])):
            raise HostBoundaryError("candidate file row is malformed", safe_diagnostic_code="candidate_snapshot_invalid")
        path = _source_path(row.get("path"))
        try:
            raw = row["content"].encode("utf-8")
        except UnicodeEncodeError as exc:
            raise HostBoundaryError("candidate file is not UTF-8", safe_diagnostic_code="candidate_snapshot_invalid") from exc
        total += len(raw)
        digest = hashlib.sha256(raw).hexdigest()
        if (len(raw) > _MAX_SOURCE_FILE_BYTES or total > _MAX_SOURCE_TOTAL_BYTES
                or row["size"] != len(raw) or row["sha256"] != digest):
            raise HostBoundaryError("candidate file size or digest is invalid", safe_diagnostic_code="candidate_snapshot_invalid")
        candidate_paths.append(path)
        candidate_rows.append({"path": path, "content": row["content"], "size": len(raw), "sha256": digest})
        candidate_manifest.append({"path": path, "size": len(raw), "sha256": digest})
    selected_registry_id = select_candidate_test_registry(candidate_paths)
    if registry_id is not None and registry_id != selected_registry_id:
        raise HostBoundaryError("caller registry does not match host path selection",
                                safe_diagnostic_code="candidate_test_registry_mismatch")
    registry_id = selected_registry_id
    entry = _CANDIDATE_TEST_REGISTRY[registry_id]
    if (candidate_paths != sorted(candidate_paths)
            or hashlib.sha256(_canonical_bytes(candidate_manifest)).hexdigest() != candidate_snapshot_sha256):
        raise HostBoundaryError("candidate snapshot is not covered by the fixed test registry or digest",
                                safe_diagnostic_code="candidate_snapshot_registry_mismatch")

    try:
        root = Path(source_dir).resolve(strict=True)
        head = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
            capture_output=True, timeout=10, check=False,
        )
        if head.returncode != 0 or head.stdout.decode("ascii").strip() != source_sha:
            raise OSError("candidate source checkout does not match pin")
    except (OSError, UnicodeError, subprocess.SubprocessError) as exc:
        raise HostBoundaryError("candidate source checkout identity is invalid",
                                safe_diagnostic_code="candidate_source_invalid") from exc

    base_rows = []
    for relative in entry["paths"]:
        raw, blob_sha = _read_pinned_git_blob(root, source_sha, relative)
        expected_blob = (_REVIEWER_RUNTIME_BLOBS.get(relative)
                         if registry_id == "infra-reviewer-contract-v1"
                         else entry["pinned_blobs"].get(relative))
        if expected_blob is not None and blob_sha != expected_blob:
            raise HostBoundaryError("candidate test dependency differs from the reviewed runtime pin",
                                    safe_diagnostic_code="candidate_test_dependency_pin_mismatch")
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HostBoundaryError("candidate test dependency is not UTF-8",
                                    safe_diagnostic_code="candidate_test_source_invalid") from exc
        base_rows.append({
            "path": relative, "content": content, "blob_sha": blob_sha,
            "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw), "commit_sha": source_sha,
        })

    # Overlay only candidate files on the fixed source closure; all other
    # dependency bytes come from the exact pinned Git tree.
    merged = {row["path"]: row for row in base_rows}
    for row in candidate_rows:
        merged[row["path"]] = {
            "path": row["path"], "content": row["content"],
            "blob_sha": _git_blob_sha(row["content"].encode("utf-8")),
            "sha256": row["sha256"], "size": row["size"], "commit_sha": source_sha,
        }

    with tempfile.TemporaryDirectory(prefix="humshri-candidate-tests-") as temporary:
        candidate_root = Path(temporary) / "candidate"
        _stage_source_snapshot(list(merged.values()), candidate_root)
        if any(ch in str(candidate_root) for ch in (",", "\n", "\r")):
            raise HostBoundaryError("candidate mount path is invalid", safe_diagnostic_code="candidate_mount_invalid")
        command = [
            "docker", "run", "--rm",
            "--network", "none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--pids-limit=64",
            "--memory=512m",
            "--cpus=1",
            "--user=65532:65532",
            "--ulimit", "nofile=64:64",
            "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=16m",
            "--mount", f"type=bind,source={candidate_root},target=/workspace,readonly",
            "--workdir", "/workspace",
            "--env", "PYTHONDONTWRITEBYTECODE=1",
            "--env", "PYTHONPATH=/workspace",
            image,
            *entry["command"],
        ]
        try:
            if runner is None:
                completed = _run_bounded_process(command, b"", _CANDIDATE_TEST_TIMEOUT_SECONDS)
            else:
                completed = runner(
                    command, input=b"", capture_output=True, timeout=_CANDIDATE_TEST_TIMEOUT_SECONDS,
                    check=False, close_fds=True,
                )
        except subprocess.TimeoutExpired as exc:
            raise HostBoundaryError("candidate test suite exceeded its time limit",
                                    safe_diagnostic_code="candidate_test_timeout") from exc
        except Exception as exc:
            raise HostBoundaryError("candidate test runner could not start",
                                    safe_diagnostic_code="candidate_test_runner_failed") from exc
        stdout = completed.stdout if isinstance(completed.stdout, bytes) else b""
        stderr = completed.stderr if isinstance(completed.stderr, bytes) else b""
        if len(stdout) > _CANDIDATE_TEST_MAX_LOG_BYTES or len(stderr) > 8192:
            raise HostBoundaryError("candidate test output exceeded bounds",
                                    safe_diagnostic_code="candidate_test_output_too_large")
        log_digest = hashlib.sha256(stdout + b"\0" + stderr).hexdigest()
        if completed.returncode != 0:
            raise HostBoundaryError("candidate test suite failed; private logs were not published",
                                    safe_diagnostic_code="candidate_tests_failed")
        counts = re.findall(rb"Ran ([0-9]+) tests?", stdout + b"\\n" + stderr)
        if len(counts) != 1 or int(counts[0]) < 1:
            raise HostBoundaryError("candidate test runner did not produce a bounded test count",
                                    safe_diagnostic_code="candidate_test_count_missing")
        return {
            "schema_version": 1,
            "test_registry_id": registry_id,
            "container_image_digest": image.rsplit("@", 1)[1],
            "exit_code": 0,
            "tests_run": int(counts[0]),
            "log_sha256": log_digest,
            "network_disabled": True,
            "secrets_mounted": False,
            "candidate_mount_read_only": True,
            "candidate_snapshot_sha256": candidate_snapshot_sha256,
            "test_command": list(entry["command"]),
            "test_command_sha256": _sha256(list(entry["command"])),
            "source_closure": sorted(
                [{"path": row["path"], "blob_sha": row["blob_sha"]} for row in base_rows],
                key=lambda row: row["path"],
            ),
            "source_closure_sha256": _sha256(sorted(
                [{"path": row["path"], "blob_sha": row["blob_sha"]} for row in base_rows],
                key=lambda row: row["path"],
            )),
        }




def build_infrastructure_reviewer_envelope(
    task: Mapping[str, Any],
    plan: Mapping[str, Any],
    proposal: Mapping[str, Any],
    test_result: Mapping[str, Any],
    *,
    workflow_run_id: str,
    workflow_run_attempt: int,
    job_id: str,
) -> dict[str, Any]:
    """Build the exact Reviewer envelope from host-verified task/proposal/test data."""
    _validate_host_task_plan(task, plan)
    if (task.get("schema_version") != 2 or not task.get("acceptance_criteria")
            or not isinstance(proposal, Mapping) or not isinstance(test_result, Mapping)):
        raise HostBoundaryError("Reviewer envelope requires a v2 task and verified proposal/test result",
                                safe_diagnostic_code="reviewer_host_input_invalid")
    if (proposal.get("repository") != task.get("repository")
            or proposal.get("issue_number") != task.get("issue_number")
            or proposal.get("issue_updated_at") != task.get("updated_at")
            or proposal.get("task_fingerprint") != plan.get("task_fingerprint")
            or proposal.get("source_sha") != task.get("source_sha")
            or proposal.get("acceptance_criteria") != task.get("acceptance_criteria")
            or proposal.get("external_gate_ids") != task.get("external_gate_ids")
            or proposal.get("applied") is not False
            or proposal.get("commands_run") is not False
            or proposal.get("tests_run") is not False):
        raise HostBoundaryError("proposal does not match the canonical task and plan",
                                safe_diagnostic_code="reviewer_proposal_identity_invalid")
    validation = proposal.get("validation")
    if not isinstance(validation, Mapping) or not isinstance(validation.get("files"), list):
        raise HostBoundaryError("proposal candidate path manifest is invalid",
                                safe_diagnostic_code="reviewer_candidate_paths_invalid")
    changed_paths = validation["files"]
    if (not changed_paths or any(not isinstance(path, str) for path in changed_paths)
            or len(set(changed_paths)) != len(changed_paths)
            or not set(changed_paths).issubset(set(plan["scope_paths"]))):
        raise HostBoundaryError("proposal changed paths exceed the exact task scope",
                                safe_diagnostic_code="reviewer_candidate_paths_invalid")
    expected_candidate_digest = proposal.get("candidate_snapshot_sha256")
    expected_test_fields = {
        "schema_version", "test_registry_id", "container_image_digest", "exit_code",
        "tests_run", "log_sha256", "network_disabled", "secrets_mounted",
        "candidate_mount_read_only", "candidate_snapshot_sha256",
        "test_command", "test_command_sha256", "source_closure", "source_closure_sha256",
    }
    registry_id = test_result.get("test_registry_id")
    if (set(test_result) != expected_test_fields
            or type(test_result.get("schema_version")) is not int or test_result["schema_version"] != 1
            or not isinstance(registry_id, str) or registry_id not in _CANDIDATE_TEST_REGISTRY
            or not isinstance(test_result.get("container_image_digest"), str)
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", test_result["container_image_digest"])
            or type(test_result.get("exit_code")) is not int or test_result["exit_code"] != 0
            or type(test_result.get("tests_run")) is not int or test_result["tests_run"] < 1
            or not isinstance(test_result.get("log_sha256"), str) or not _SHA256.fullmatch(test_result["log_sha256"])
            or not isinstance(expected_candidate_digest, str) or not _SHA256.fullmatch(expected_candidate_digest)
            or test_result.get("candidate_snapshot_sha256") != expected_candidate_digest
            or test_result.get("test_command") != list(_CANDIDATE_TEST_REGISTRY[registry_id]["command"])
            or test_result.get("test_command_sha256") != _sha256(list(_CANDIDATE_TEST_REGISTRY[registry_id]["command"]))
            or not isinstance(test_result.get("source_closure"), list)
            or not 1 <= len(test_result["source_closure"]) <= 20
            or any(not isinstance(row, Mapping) or set(row) != {"path", "blob_sha"}
                   or not isinstance(row.get("path"), str) or not _SHA40.fullmatch(row.get("blob_sha", ""))
                   for row in test_result["source_closure"])
            or [row["path"] for row in test_result["source_closure"]] != sorted({row["path"] for row in test_result["source_closure"]})
            or any(_source_path(row["path"]) != row["path"] for row in test_result["source_closure"])
            or test_result.get("source_closure_sha256") != _sha256(test_result["source_closure"])
            or test_result.get("network_disabled") is not True
            or test_result.get("secrets_mounted") is not False
            or test_result.get("candidate_mount_read_only") is not True):
        raise HostBoundaryError("candidate test evidence does not bind to the exact successful snapshot",
                                safe_diagnostic_code="reviewer_test_evidence_invalid")
    if (not isinstance(workflow_run_id, str) or not re.fullmatch(r"[1-9][0-9]{0,23}", workflow_run_id)
            or type(workflow_run_attempt) is not int or not 1 <= workflow_run_attempt <= 1_000_000
            or not isinstance(job_id, str) or not re.fullmatch(r"[1-9][0-9]{0,23}", job_id)):
        raise HostBoundaryError("workflow run, attempt or job identity is invalid",
                                safe_diagnostic_code="reviewer_workflow_identity_invalid")
    for field in ("test_registry_id", "container_image_digest", "log_sha256"):
        if not isinstance(test_result.get(field), str) or not test_result[field]:
            raise HostBoundaryError("candidate test result metadata is incomplete",
                                    safe_diagnostic_code="reviewer_test_evidence_invalid")
    if not _SHA256.fullmatch(test_result["log_sha256"]):
        raise HostBoundaryError("candidate test log digest is invalid",
                                safe_diagnostic_code="reviewer_test_evidence_invalid")
    evidence = {
        "schema_version": 1,
        "repository": task["repository"],
        "issue_number": task["issue_number"],
        "task_fingerprint": plan["task_fingerprint"],
        "source_sha": task["source_sha"],
        "developer_proposal_sha256": _sha256(dict(proposal)),
        "patch_sha256": proposal.get("patch_sha256"),
        "candidate_snapshot_sha256": expected_candidate_digest,
        "workflow_run_id": workflow_run_id,
        "workflow_run_attempt": workflow_run_attempt,
        "job_id": job_id,
        "test_registry_id": test_result["test_registry_id"],
        "test_command": list(test_result["test_command"]),
        "test_command_sha256": test_result["test_command_sha256"],
        "source_closure": [dict(row) for row in test_result["source_closure"]],
        "source_closure_sha256": test_result["source_closure_sha256"],
        "container_image_digest": test_result["container_image_digest"],
        "exit_code": 0,
        "log_sha256": test_result["log_sha256"],
        "network_disabled": True,
        "secrets_mounted": False,
        "candidate_mount_read_only": True,
    }
    patch = proposal.get("patch")
    if not isinstance(patch, str):
        raise HostBoundaryError("proposal diff is missing", safe_diagnostic_code="reviewer_patch_invalid")
    try:
        patch_bytes = patch.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise HostBoundaryError("proposal diff is not UTF-8", safe_diagnostic_code="reviewer_patch_invalid") from exc
    if (not 1 <= len(patch_bytes) <= 256 * 1024
            or not isinstance(evidence["patch_sha256"], str)
            or not _SHA256.fullmatch(evidence["patch_sha256"])
            or hashlib.sha256(patch_bytes).hexdigest() != evidence["patch_sha256"]):
        raise HostBoundaryError("proposal diff size or digest is invalid",
                                safe_diagnostic_code="reviewer_patch_invalid")
    evidence["candidate_execution_stage"] = "trusted_host_test_runner"
    return {
        "schema_version": 1,
        "domain": "infrastructure",
        "repository": task["repository"],
        "issue_number": task["issue_number"],
        "issue_updated_at": task["updated_at"],
        "source_sha": task["source_sha"],
        "task_fingerprint": plan["task_fingerprint"],
        "plan_sha256": _sha256(dict(plan)),
        "acceptance_criteria": list(task["acceptance_criteria"]),
        "acceptance_criteria_sha256": _sha256(task["acceptance_criteria"]),
        "developer_proposal_sha256": evidence["developer_proposal_sha256"],
        "patch_sha256": evidence["patch_sha256"],
        "patch": patch,
        "changed_paths": list(changed_paths),
        "candidate_snapshot_sha256": expected_candidate_digest,
        "test_evidence": evidence,
    }




def run_infrastructure_reviewer_gate(
    task: Mapping[str, Any],
    plan: Mapping[str, Any],
    proposal: Mapping[str, Any],
    test_result: Mapping[str, Any],
    *,
    sandbox: Callable[[Mapping[str, Any]], Mapping[str, Any]],
    reviewer_infer: Callable[[Mapping[str, Any]], str],
    workflow_run_id: str,
    workflow_run_attempt: int,
    job_id: str,
) -> dict[str, Any]:
    """Run the pinned worker's Reviewer input/result phases before any sink call.

    The Reviewer adapter receives only the host-built, candidate-bound envelope.
    This function never stores or publishes a proposal; callers must gate their
    private sink on the returned, independently checked approval.
    """
    if not callable(sandbox) or not callable(reviewer_infer):
        raise HostBoundaryError("Reviewer adapters are incomplete",
                                safe_diagnostic_code="reviewer_adapter_missing")
    reviewer_envelope = build_infrastructure_reviewer_envelope(
        task, plan, proposal, test_result,
        workflow_run_id=workflow_run_id,
        workflow_run_attempt=workflow_run_attempt,
        job_id=job_id,
    )
    registry_id = test_result["test_registry_id"]
    registry_entry = _CANDIDATE_TEST_REGISTRY[registry_id]
    trusted_registry = {
        registry_id: " ".join(registry_entry["command"]),
    }
    common = {
        "schema_version": 1,
        "reviewer_envelope": reviewer_envelope,
        "allowed_paths": list(plan["scope_paths"]),
        "allowed_gates": list(task["external_gate_ids"]),
        "workflow_run_id": workflow_run_id,
        "workflow_run_attempt": workflow_run_attempt,
        "job_id": job_id,
        "test_registry": trusted_registry,
    }
    input_envelope = dict(common, phase="reviewer-input")
    try:
        input_result = _trace_phase(
            "reviewer_input_sandbox",
            lambda: _sandbox_result(sandbox(input_envelope), phase="reviewer-input"),
        )
    except HostBoundaryError:
        raise
    except Exception as exc:
        raise HostBoundaryError("Reviewer input validation failed",
                                safe_diagnostic_code="reviewer_input_failed") from exc
    if (set(input_result) != {"schema_version", "phase", "envelope_sha256", "test_registry_id"}
            or type(input_result.get("schema_version")) is not int
            or input_result["schema_version"] != 1
            or input_result.get("envelope_sha256") != _sha256(reviewer_envelope)
            or input_result.get("test_registry_id") != registry_id):
        raise HostBoundaryError("Reviewer worker did not validate the exact host envelope",
                                safe_diagnostic_code="reviewer_input_attestation_invalid")

    try:
        raw_review = _trace_phase("reviewer_inference", lambda: reviewer_infer(reviewer_envelope))
    except Exception as exc:
        raise HostBoundaryError("Reviewer adapter failed; no retry was attempted",
                                safe_diagnostic_code="reviewer_inference_failed") from exc
    if not isinstance(raw_review, str) or not 1 <= len(raw_review.encode("utf-8")) <= 8 * 1024:
        raise HostBoundaryError("Reviewer adapter response is missing or oversized",
                                safe_diagnostic_code="reviewer_response_invalid")

    result_envelope = dict(common, phase="reviewer-result", raw_review=raw_review)
    try:
        result = _trace_phase(
            "reviewer_result_sandbox",
            lambda: _sandbox_result(sandbox(result_envelope), phase="reviewer-result"),
        )
    except HostBoundaryError:
        raise
    except Exception as exc:
        raise HostBoundaryError("Reviewer result validation failed",
                                safe_diagnostic_code="reviewer_result_failed") from exc
    review = result.get("review")
    if (set(result) != {"schema_version", "phase", "envelope_sha256", "review"}
            or type(result.get("schema_version")) is not int
            or result["schema_version"] != 1
            or result.get("envelope_sha256") != _sha256(reviewer_envelope)
            or not isinstance(review, Mapping)
            or type(review.get("candidate_review_approved")) is not bool
            or review.get("candidate_review_approved") is not True
            or review.get("verdict") != "APPROVE"
            or review.get("scope_ok") is not True
            or review.get("security_review") != "PASS"
            or review.get("findings") != []
            or not isinstance(review.get("criterion_coverage"), list)
            or len(review["criterion_coverage"]) != len(task["acceptance_criteria"])):
        raise HostBoundaryError("Reviewer did not approve the exact candidate and every criterion",
                                safe_diagnostic_code="reviewer_rejected")
    return {
        "status": "candidate_review_approved",
        "reviewer_input_envelope": reviewer_envelope,
        "reviewer_result": result,
        "test_evidence": dict(reviewer_envelope["test_evidence"]),
        "reviewer_envelope_sha256": _sha256(reviewer_envelope),
        "review_sha256": _sha256(dict(review)),
        "criterion_coverage": list(review["criterion_coverage"]),
        "candidate_tests_run": test_result["tests_run"],
    }


def run_checked_out_source_pipeline(
    task: Mapping[str, Any],
    plan: Mapping[str, Any],
    source_dir: str | Path,
    source_sha: str,
    *,
    image: str,
    infer: Callable[[Mapping[str, Any]], Mapping[str, Any]],
    revalidate: Callable[[Mapping[str, Any], Mapping[str, Any]], bool],
    store: Callable[[Mapping[str, Any]], Mapping[str, Any]],
    reviewer_infer: Callable[[Mapping[str, Any]], str] | None = None,
    workflow_run_id: str | None = None,
    workflow_run_attempt: int | None = None,
    job_id: str | None = None,
    runner: Callable[..., Any] | None = None,
    candidate_runner: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Run Developer, candidate tests and Reviewer before the private sink.

    Reviewer inference and test execution are explicit trusted-host adapters.
    Missing Reviewer configuration fails closed before storage.
    """
    _trace_phase("host_plan_validation", lambda: _validate_host_task_plan(task, plan))
    _require_fresh_task(revalidate, task, plan, stage="before pinned source reads")
    rows = _trace_phase("source_snapshot", lambda: _checkout_snapshot(source_dir, source_sha, task, plan))
    root = Path(source_dir).resolve(strict=True)
    worker_raw, worker_blob_sha = _trace_phase(
        "sandbox_worker_pin",
        lambda: _read_pinned_git_blob(root, source_sha, _SANDBOX_WORKER_PATH),
    )
    if worker_blob_sha != _SANDBOX_WORKER_BLOB_SHA or _git_blob_sha(worker_raw) != _SANDBOX_WORKER_BLOB_SHA:
        raise HostBoundaryError("sandbox worker does not match the reviewed runtime pin",
                                safe_diagnostic_code="sandbox_worker_pin_mismatch")
    try:
        worker_content = worker_raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HostBoundaryError("pinned sandbox worker is not UTF-8",
                                safe_diagnostic_code="sandbox_worker_encoding_invalid") from exc
    worker_row = {
        "path": _SANDBOX_WORKER_PATH, "content": worker_content,
        "blob_sha": _git_blob_sha(worker_raw), "sha256": hashlib.sha256(worker_raw).hexdigest(),
        "size": len(worker_raw), "commit_sha": source_sha,
    }
    # The Reviewer module and its two pure dependencies are runtime code,
    # not task/model-selected files. Pin and stage them from the exact source SHA.
    runtime_rows = {row["path"]: row for row in rows}
    for relative, expected_blob in _REVIEWER_RUNTIME_BLOBS.items():
        raw, blob_sha = _read_pinned_git_blob(root, source_sha, relative)
        if blob_sha != expected_blob:
            raise HostBoundaryError("Reviewer contract does not match the reviewed runtime pin",
                                    safe_diagnostic_code="reviewer_contract_pin_mismatch")
        existing = runtime_rows.get(relative)
        if existing is not None:
            if existing["blob_sha"] != blob_sha:
                raise HostBoundaryError("Reviewer runtime dependency differs from the pinned source",
                                        safe_diagnostic_code="reviewer_runtime_dependency_mismatch")
            continue
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HostBoundaryError("Reviewer runtime dependency is not UTF-8",
                                    safe_diagnostic_code="reviewer_runtime_dependency_invalid") from exc
        runtime_rows[relative] = {
            "path": relative, "content": content, "blob_sha": blob_sha,
            "sha256": hashlib.sha256(raw).hexdigest(), "size": len(raw), "commit_sha": source_sha,
        }
    reviewer_rows = list(runtime_rows.values())
    with _temporary_workspace(prefix="humshri-infra-sandbox-") as temporary:
        staged = Path(temporary) / "source"
        _trace_phase("source_staging", lambda: _stage_source_snapshot(reviewer_rows + [worker_row], staged))
        def sandbox(envelope):
            phase = envelope.get("phase") if isinstance(envelope, Mapping) else None
            labels = {
                "request": "developer_request_sandbox",
                "response": "developer_response_sandbox",
                "candidate": "candidate_snapshot_sandbox",
                "reviewer-input": "reviewer_input_sandbox",
                "reviewer-result": "reviewer_result_sandbox",
                "attest": "attestor_sandbox",
                "publish": "draft_publisher_sandbox",
            }
            return _trace_phase(
                labels.get(phase, "unknown"),
                lambda: run_sandbox_phase(staged, envelope, image=image, runner=runner),
            )
        worker_input = [{key: row[key] for key in ("path", "content", "blob_sha", "sha256", "size")} for row in rows]
        reviewer_gate = None
        draft_publisher = None
        if callable(reviewer_infer):
            if (not isinstance(workflow_run_id, str)
                    or type(workflow_run_attempt) is not int
                    or not isinstance(job_id, str)):
                raise HostBoundaryError("Reviewer workflow identity is required",
                                        safe_diagnostic_code="reviewer_workflow_identity_invalid")
            def reviewer_gate(current_task, current_plan, proposal, candidate_rows):
                test_result = _trace_phase(
                    "candidate_test_suite",
                    lambda: run_candidate_test_suite(
                        root, source_sha, candidate_rows, proposal["candidate_snapshot_sha256"],
                        image=image, runner=candidate_runner,
                    ),
                )
                return _trace_phase(
                    "proposal_pipeline",
                    lambda: run_infrastructure_reviewer_gate(
                        current_task, current_plan, proposal, test_result,
                        sandbox=sandbox, reviewer_infer=reviewer_infer,
                        workflow_run_id=workflow_run_id,
                        workflow_run_attempt=workflow_run_attempt, job_id=job_id,
                    ),
                )
            def draft_publisher(current_task, current_plan, proposal, reviewer_receipt):
                # The host task envelope includes a routing-only "domain" field;
                # the private Attestor accepts only the canonical task manifest.
                # Project the exact manifest fields instead of weakening its schema.
                attestor_task_fields = {
                    "repository", "issue_number", "state", "labels", "source_url",
                    "updated_at", "title", "body", "source_sha", "scope_paths",
                    "source_paths", "schema_version", "acceptance_criteria",
                    "external_gate_ids",
                }
                if (set(current_task) - {"domain"}) not in (
                    attestor_task_fields - {"schema_version", "acceptance_criteria", "external_gate_ids"},
                    attestor_task_fields,
                ) or current_task.get("domain") != "infrastructure":
                    raise HostBoundaryError(
                        "host task cannot be projected to the canonical Attestor manifest",
                        safe_diagnostic_code="attestor_task_projection_invalid",
                    )
                common_envelope = {
                    "schema_version": 1,
                    "task": {key: current_task[key] for key in sorted(set(current_task) & attestor_task_fields)},
                    "proposal": dict(proposal),
                    "reviewer_input_envelope": dict(reviewer_receipt["reviewer_input_envelope"]),
                    "reviewer_result": dict(reviewer_receipt["reviewer_result"]),
                    "test_evidence": dict(reviewer_receipt["test_evidence"]),
                    "external_gate_receipts": [],
                }
                try:
                    attested = _sandbox_result(
                        sandbox(dict(common_envelope, phase="attest")), phase="attest",
                    )
                except HostBoundaryError:
                    raise
                except Exception as exc:
                    raise HostBoundaryError("Attestor sandbox phase failed",
                                            safe_diagnostic_code="attestor_sandbox_failed") from exc
                attestation = attested.get("attestation")
                if (set(attested) != {"schema_version", "phase", "attestation"}
                        or type(attested.get("schema_version")) is not int
                        or attested["schema_version"] != 1
                        or not isinstance(attestation, Mapping)
                        or not isinstance(attestation.get("attestation_sha256"), str)
                        or not _SHA256.fullmatch(attestation["attestation_sha256"])):
                    raise HostBoundaryError("Attestor result is malformed or unbound",
                                            safe_diagnostic_code="attestor_result_invalid")

                # Attestation is deterministic, but the issue can still change
                # between pure Attestor and Draft Publisher phases. Re-fetch the
                # exact original issue before constructing the publication.
                _require_fresh_task(
                    revalidate, current_task, current_plan,
                    stage="between Attestor and Draft Publisher",
                )
                try:
                    published = _sandbox_result(
                        sandbox(dict(common_envelope, phase="publish", attestation=dict(attestation))),
                        phase="publish",
                    )
                except HostBoundaryError:
                    raise
                except Exception as exc:
                    raise HostBoundaryError("Draft Publisher sandbox phase failed",
                                            safe_diagnostic_code="draft_publisher_sandbox_failed") from exc
                publication = published.get("publication")
                if (set(published) != {"schema_version", "phase", "publication"}
                        or type(published.get("schema_version")) is not int
                        or published["schema_version"] != 1
                        or not isinstance(publication, Mapping)
                        or publication.get("attestation_sha256") != attestation.get("attestation_sha256")
                        or publication.get("draft") is not True
                        or publication.get("auto_merge") is not False
                        or publication.get("task_acceptance_complete") is not False):
                    raise HostBoundaryError("Draft Publisher result is malformed or unbound",
                                            safe_diagnostic_code="draft_publisher_result_invalid")
                return dict(publication)
        def traced_developer_infer(request):
            return _trace_phase("developer_inference", lambda: infer(request))
        return _trace_phase(
            "proposal_pipeline",
            lambda: run_proposal_pipeline(
                task, plan, worker_input, sandbox=sandbox, infer=traced_developer_infer,
                revalidate=revalidate, store=store, reviewer_gate=reviewer_gate,
                draft_publisher=draft_publisher,
            ),
        )
