"""Single-purpose host-side GitHub issue GET adapter.

The token is removed from the supplied environment mapping during construction
and retained only by this host callback. The callback accepts only the fixed
infrastructure repository's exact issue path and never follows redirects.
"""
from __future__ import annotations

import re
import urllib.error
import urllib.request
from collections.abc import MutableMapping
from typing import Any

_API_ORIGIN = "https://api.github.com"
_ISSUE_PATH = re.compile(r"^/repos/RelictSNG/Humshri-GPT/issues/[1-9][0-9]{0,9}$")
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class GitHubIssueFetchError(RuntimeError):
    """Bounded, content-free issue fetch failure."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def make_github_issue_fetcher(
    environment: MutableMapping[str, str],
    *,
    opener: Any | None = None,
    timeout_seconds: int = 10,
):
    """Pop a read-only token and return a fixed-endpoint HTTPS GET callback."""
    if not isinstance(environment, MutableMapping):
        raise GitHubIssueFetchError("environment mapping is invalid")
    token = environment.pop("HUMSHRI_ISSUE_READ_TOKEN", None)
    if (not isinstance(token, str) or not 20 <= len(token) <= 256
            or any(ord(char) < 33 or ord(char) > 126 for char in token)):
        raise GitHubIssueFetchError("read-only GitHub token is missing or malformed")
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 30:
        raise GitHubIssueFetchError("issue fetch timeout is outside bounds")
    client = opener or urllib.request.build_opener(_NoRedirect)

    def fetch_response(path: str) -> dict[str, Any]:
        if not isinstance(path, str) or not _ISSUE_PATH.fullmatch(path):
            raise GitHubIssueFetchError("only the fixed repository issue endpoint is permitted")
        url = _API_ORIGIN + path
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": "Bearer " + token,
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "Humshri-Infrastructure-ReadOnly-Agent",
            },
            method="GET",
        )
        try:
            response = client.open(request, timeout=timeout_seconds)
        except urllib.error.HTTPError as exc:
            response = exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise GitHubIssueFetchError("GitHub issue GET failed") from None
        try:
            status = getattr(response, "status", getattr(response, "code", None))
            response_url = response.geturl()
            headers = dict(response.headers.items())
            body = response.read(_MAX_RESPONSE_BYTES + 1)
        except Exception:
            raise GitHubIssueFetchError("GitHub issue response could not be read") from None
        finally:
            try:
                response.close()
            except Exception:
                pass
        if not isinstance(body, bytes) or len(body) > _MAX_RESPONSE_BYTES:
            raise GitHubIssueFetchError("GitHub issue response exceeds the byte limit")
        if response_url != url:
            raise GitHubIssueFetchError("GitHub issue response URL changed")
        if type(status) is not int:
            raise GitHubIssueFetchError("GitHub issue response status is invalid")
        return {"status": status, "url": url, "headers": headers, "body": body}

    return fetch_response
