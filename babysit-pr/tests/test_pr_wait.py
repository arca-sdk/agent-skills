"""Offline tests for pr-wait. Run with python3 babysit-pr/tests/test_pr_wait.py."""

import io
import runpy
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
HEAD = "b" * 40
BOT = {"login": "coderabbitai", "__typename": "Bot"}
LIMIT = f"> [!WARNING]\n> ## Review limit reached\n> Next included review available in **8 seconds**.\n{HEAD}"
MARKER = (f'<!-- final_review_risk_coverage:{{"sourceCommitId":"{HEAD}","coveredCommitId":"{HEAD}",'
          '"kind":"reviewed","pathFiltersExcludedFiles":true} -->')


class WatcherTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        with patch.object(Path, "home", return_value=Path(temp.name)):
            self.Watcher = runpy.run_path(str(SKILL / "scripts/pr-wait"))["Watcher"]
        self.comment = dict(id="summary", author=BOT, url="https://example.org/#summary",
                            updatedAt="2026-12-16T12:00:00Z", body=LIMIT)
        self.pr = dict(state="OPEN", viewer="me", headRefOid=HEAD, baseRefName="main", mergeStateStatus="CLEAN",
                       comments={"nodes": [self.comment]}, reviews={"nodes": []}, reviewThreads={"nodes": []})
        self.checks = {"CI": {"bucket": "pass"}, "Macroscope": {"bucket": "pass"},
                       "CodeRabbit": {"bucket": "pass", "state": "NEUTRAL"}}
        self.restart()

    def restart(self, until="ready"):
        self.watcher = self.Watcher("owner/repo", 42, until, 20)
        self.watcher.path.parent.mkdir(parents=True, exist_ok=True)
        self.watcher.required = set()
        self.watcher.fetch_pr = lambda: self.pr
        self.watcher.fetch_checks = lambda: self.checks

    def poll(self, expected_exit=None):
        with redirect_stdout(io.StringIO()) as output:
            try:
                self.watcher.poll()
            except SystemExit as result:
                self.assertEqual(result.code, expected_exit, output.getvalue())
            else:
                self.assertIsNone(expected_exit, output.getvalue())
                self.watcher.save()
                self.watcher.baseline = False
        return output.getvalue()

    def assert_waiting(self):
        # Readiness needs two stable polls.
        self.poll()
        self.poll()

    def test_success_requires_review_evidence(self):
        self.pr["comments"]["nodes"].clear()
        self.checks["CodeRabbit"].update(state="SUCCESS", description="Check completed")
        self.assert_waiting()
        self.checks["CodeRabbit"]["description"] = "Review completed"
        self.assertIn("ready on", self.poll(0))

    def test_limit_retry_and_walkthrough(self):
        event = self.poll(1)
        for detail in ("review limit reached", self.comment["updatedAt"], "8 seconds", self.comment["url"]):
            self.assertIn(detail, event)
        self.restart()
        self.assertEqual(self.poll(), "")
        self.assertEqual(self.poll(), "")
        self.comment.update(updatedAt="2026-12-16T12:01:00Z")
        self.assertIn("12:01:00Z", self.poll(1))
        self.restart()
        self.checks["CodeRabbit"].update(state="SUCCESS", description=None)
        for body in (f"Review in progress for {HEAD}\n{MARKER}", MARKER.replace("reviewed", "skipped"),
                     MARKER.replace("true", "?"), MARKER.replace(HEAD, "a" * 40, 1)):
            self.comment.update(body=body)
            self.assert_waiting()
        self.comment.update(body=f"## Walkthrough\nHandle review limit reached and review in progress.\n{MARKER}")
        threads = self.pr["reviewThreads"]["nodes"]
        threads.append(dict(isResolved=False, path="example", line=1, comments={"nodes": [self.comment]}))
        self.assertIn("unresolved threads", self.poll(1))
        threads[0]["isResolved"] = True
        self.restart()
        self.poll()
        self.assertIn("ready on", self.poll(0))
        self.pr["headRefOid"] = "a" * 40
        self.restart()
        self.assert_waiting()

    def test_new_review_supersedes_limit(self):
        self.poll(1)
        self.restart()
        review = dict(author=BOT, state="COMMENTED", submittedAt="2026-12-16T12:01:00Z",
                      body=f"Findings about rate limits\n{LIMIT}", commit={"oid": "a" * 40})
        self.pr["reviews"]["nodes"].append(review)
        self.assert_waiting()
        review["commit"]["oid"] = HEAD
        self.assertIn("ready on", self.poll(0))
        self.comment.update(updatedAt="2026-12-16T12:02:00Z")
        self.assertIn("review limit reached", self.poll(1))

    def test_macroscope_alone(self):
        self.comment.update(author={"login": "fake-coderabbitai", "__typename": "Bot"})
        del self.checks["CodeRabbit"]
        self.poll()
        self.assertIn("ready on", self.poll(0))

    def test_review_requirements(self):
        self.comment.update(body=MARKER, author={"login": "coderabbitai", "__typename": "User"})
        for bucket, state in (("pending", "IN_PROGRESS"), ("skipping", "SKIPPED"), ("pass", "NEUTRAL")):
            self.checks["CodeRabbit"].update(bucket=bucket, state=state, description="Review completed")
            self.assert_waiting()
        self.checks["CodeRabbit"].update(state="SUCCESS", description=None)
        self.assert_waiting()
        del self.checks["CodeRabbit"]
        self.assert_waiting()
        self.comment["author"] = BOT
        self.checks["Macroscope"]["bucket"] = "pending"
        self.assert_waiting()
        del self.checks["Macroscope"]
        self.poll()
        self.assertIn("ready on", self.poll(0))

    def test_other_modes(self):
        self.restart("green")
        self.poll()
        self.assertIn("green on", self.poll(0))
        self.restart("any-change")
        self.assertIn("review limit reached", self.poll(0))


if __name__ == "__main__":
    unittest.main()
