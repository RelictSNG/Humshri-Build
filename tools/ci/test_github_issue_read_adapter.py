"""Offline tests for the fixed, read-only GitHub issue fetch adapter."""
import io
import unittest
import urllib.error

from tools.ci.github_issue_read_adapter import (
    GitHubIssueFetchError,
    make_github_issue_fetcher,
)


class Response:
    def __init__(self, status=200, url="https://api.github.com/repos/RelictSNG/Humshri-GPT/issues/580",
                 body=b'{"number":580}', headers=None):
        self.status = status
        self._url = url
        self._body = body
        self.headers = headers or {"Content-Type": "application/vnd.github+json; charset=utf-8"}
        self.closed = False

    def geturl(self):
        return self._url

    def read(self, size=-1):
        return self._body[:size]

    def close(self):
        self.closed = True


class Opener:
    def __init__(self, response=None, error=None):
        self.response = response or Response()
        self.error = error
        self.calls = []

    def open(self, request, timeout):
        self.calls.append((request, timeout))
        if self.error:
            raise self.error
        return self.response


class GitHubIssueReadAdapterTests(unittest.TestCase):
    def _environment(self):
        return {"HUMSHRI_ISSUE_READ_TOKEN": "ghp_" + "x" * 36, "OTHER": "preserved"}

    def test_pops_token_and_performs_only_exact_https_get(self):
        environment = self._environment()
        opener = Opener()
        fetch = make_github_issue_fetcher(environment, opener=opener)
        self.assertNotIn("HUMSHRI_ISSUE_READ_TOKEN", environment)
        self.assertEqual(environment, {"OTHER": "preserved"})
        result = fetch("/repos/RelictSNG/Humshri-GPT/issues/580")
        request, timeout = opener.calls[0]
        self.assertEqual(request.full_url, "https://api.github.com/repos/RelictSNG/Humshri-GPT/issues/580")
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.get_header("Authorization"), "Bearer " + "ghp_" + "x" * 36)
        self.assertEqual(timeout, 10)
        self.assertEqual(result["status"], 200)
        self.assertEqual(result["url"], request.full_url)
        self.assertEqual(result["body"], b'{"number":580}')
        self.assertTrue(opener.response.closed)

    def test_rejects_noncanonical_repository_or_issue_paths_before_network(self):
        opener = Opener()
        fetch = make_github_issue_fetcher(self._environment(), opener=opener)
        for path in (
            "/repos/other/repo/issues/580",
            "/repos/RelictSNG/Humshri-GPT/issues/580/comments",
            "/repos/RelictSNG/Humshri-GPT/issues/0",
            "/repos/RelictSNG/Humshri-GPT/issues/580?state=all",
            "https://api.github.com/repos/RelictSNG/Humshri-GPT/issues/580",
        ):
            with self.subTest(path=path), self.assertRaises(GitHubIssueFetchError):
                fetch(path)
        self.assertEqual(opener.calls, [])

    def test_rejects_redirect_or_changed_response_url(self):
        response = Response(url="https://api.github.com/repos/RelictSNG/Humshri-GPT/issues/581")
        fetch = make_github_issue_fetcher(self._environment(), opener=Opener(response))
        with self.assertRaises(GitHubIssueFetchError):
            fetch("/repos/RelictSNG/Humshri-GPT/issues/580")

    def test_rejects_oversized_response(self):
        response = Response(body=b"x" * (2 * 1024 * 1024 + 1))
        fetch = make_github_issue_fetcher(self._environment(), opener=Opener(response))
        with self.assertRaises(GitHubIssueFetchError):
            fetch("/repos/RelictSNG/Humshri-GPT/issues/580")

    def test_transport_failure_is_bounded_and_not_retried(self):
        opener = Opener(error=urllib.error.URLError("private transport detail"))
        fetch = make_github_issue_fetcher(self._environment(), opener=opener)
        with self.assertRaises(GitHubIssueFetchError):
            fetch("/repos/RelictSNG/Humshri-GPT/issues/580")
        self.assertEqual(len(opener.calls), 1)

    def test_missing_or_malformed_token_fails_and_removes_environment_value(self):
        for token in (None, "", "short", "token with spaces"):
            environment = {} if token is None else {"HUMSHRI_ISSUE_READ_TOKEN": token}
            with self.subTest(token=token), self.assertRaises(GitHubIssueFetchError):
                make_github_issue_fetcher(environment)
            self.assertNotIn("HUMSHRI_ISSUE_READ_TOKEN", environment)

    def test_timeout_bounds_are_enforced(self):
        for timeout in (0, 31, True):
            with self.subTest(timeout=timeout), self.assertRaises(GitHubIssueFetchError):
                make_github_issue_fetcher(self._environment(), timeout_seconds=timeout)


if __name__ == "__main__":
    unittest.main()
