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


class WatcherTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        with patch.object(Path, "home", return_value=Path(temp.name)):
            self.Watcher = runpy.run_path(str(SKILL / "scripts/pr-wait"))["Watcher"]
        self.comment = dict(id="summary", author=BOT, url="https://example.org/#summary",
                            updatedAt="2026-12-16T12:00:00Z", body="Review summary")
        self.pr = dict(state="OPEN", viewer="me", headRefOid=HEAD, baseRefName="main", mergeStateStatus="CLEAN",
                       comments={"nodes": [self.comment]}, reviews={"nodes": []}, reviewThreads={"nodes": []})
        self.checks = {"CI": {"bucket": "pass"}}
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

    def test_each_bot_can_satisfy_ready(self):
        self.pr["comments"]["nodes"].clear()
        for name in ("Greptile", "Macroscope", "CodeRabbit"):
            with self.subTest(bot=name):
                self.checks[name] = {"bucket": "pending"}
                self.assert_waiting()
                self.checks[name]["bucket"] = "pass"
                self.poll()
                self.assertIn(f"{name.lower()} done", self.poll(0))
                del self.checks[name]

    def test_one_finished_bot_is_enough(self):
        self.checks.update(Macroscope={"bucket": "pass"}, CodeRabbit={"bucket": "pending"})
        self.poll()
        self.assertIn("coderabbit pending", self.poll(0))

    def test_review_must_match_head(self):
        review = dict(author=BOT, commit={"oid": "a" * 40})
        self.pr["reviews"]["nodes"].append(review)
        self.assert_waiting()
        review["commit"]["oid"] = HEAD
        self.assertIn("ready on", self.poll(0))

    def test_summary_and_unresolved_threads(self):
        self.assert_waiting()
        self.comment["body"] = f"Review of {HEAD}"
        threads = self.pr["reviewThreads"]["nodes"]
        threads.append(dict(isResolved=False, path="example", line=1, comments={"nodes": [self.comment]}))
        self.assertIn("unresolved threads", self.poll(1))
        threads[0]["isResolved"] = True
        self.restart()
        self.poll()
        self.assertIn("ready on", self.poll(0))

    def test_summary_change_after_completion(self):
        self.restart("any-change")
        self.checks["CodeRabbit"] = {"bucket": "pass"}
        self.poll()
        self.comment["body"] = "Updated summary"
        self.assertIn("coderabbit summary changed", self.poll(0))

    def test_green_does_not_require_review(self):
        self.restart("green")
        self.checks["CodeRabbit"] = {"bucket": "pending"}
        self.poll()
        self.assertIn("green on", self.poll(0))


if __name__ == "__main__":
    unittest.main()
