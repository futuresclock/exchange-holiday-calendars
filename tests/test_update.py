"""Offline failure/no-op checks. Uses only standard-library fixtures, never credentials."""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError


spec = importlib.util.spec_from_file_location(
    "update", Path(__file__).resolve().parents[1] / "scripts/update.py")
update = importlib.util.module_from_spec(spec)
spec.loader.exec_module(update)
REFRESH = update.refresh


def fixtures():
    result = {}
    for name in update.SOURCE_FILES:
        if name == "openapi.json":
            result[name] = b'{"openapi":"3.1.0","paths":{}}\n'
        elif name.endswith(".csv"):
            result[name] = b'market_id,status\r\nHKEX,provisional\r\nSSE,verified\r\n'
        else:
            result[name] = b'{"records":[{"status":"provisional","day":null},{"status":"verified"}]}\n'
    return result


class UpdaterTests(unittest.TestCase):
    def setUp(self):
        # Leave test evidence intact; no removal operations are needed.
        base = os.environ.get("MO_DATASET_TEST_ROOT")
        if base:
            Path(base).mkdir(parents=True, exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix="mo-dataset-test-", dir=base))
        self.raw = fixtures()
        self.run_update(self.raw)

    def run_update(self, responses, now="2026-12-01T00:00:00+00:00"):
        with contextlib.redirect_stdout(io.StringIO()):
            return REFRESH(self.root, responses.__getitem__, now)

    def snapshot(self):
        return {str(p.relative_to(self.root)): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in self.root.rglob("*")
                if ".git" not in p.relative_to(self.root).parts and p.is_file()}

    def assert_cli_failure_unchanged(self, fetch):
        before = self.snapshot()
        with patch.object(update, "refresh", side_effect=lambda: REFRESH(self.root, fetch)), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(update.main([]), 1)
        self.assertIn("Update failed:", errors.getvalue())
        self.assertEqual(before, self.snapshot())

    def test_non_200_http_error_fails_without_writes(self):
        # Fail at the last download after earlier valid changed bytes were read.
        visited = []
        def fetch(name):
            visited.append(name)
            if name == "openapi.json":
                raise HTTPError(update.BASE_URL + "/" + name, 404, "Not Found", {}, None)
            return self.raw[name] + (b" " if name == update.SOURCE_FILES[0] else b"")
        self.assert_cli_failure_unchanged(fetch)
        self.assertEqual(visited, list(update.SOURCE_FILES))

    def test_non_200_success_or_redirect_status_is_rejected(self):
        class Response:
            def __init__(self, status):
                self.status = status
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
        for status in (201, 204, 302):
            with self.subTest(status=status), patch.object(update, "urlopen", return_value=Response(status)):
                self.assert_cli_failure_unchanged(update.fetch_bytes)

    def test_redirect_to_other_url_is_rejected(self):
        class Response:
            status = 200
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def geturl(self):
                return "https://marketsopen.today/account/events"
        with patch.object(update, "urlopen", return_value=Response()):
            self.assert_cli_failure_unchanged(update.fetch_bytes)

    def test_bad_json_fails_without_writes(self):
        for bad in (b'<html>error</html>', b'{"a":NaN}', b'{"a":1,"a":2}', b'123', b'\xff'):
            with self.subTest(bad=bad):
                responses = dict(self.raw)
                responses["data/calendar-verification-cases.json"] = bad
                self.assert_cli_failure_unchanged(responses.__getitem__)

    def test_bad_csv_fails_without_writes(self):
        for bad in (b'', b'<html>error</html>', b'a,b\n1,2,3\n', b'a,b\n"unclosed,2\n', b'a,a\n1,2\n'):
            with self.subTest(bad=bad):
                responses = dict(self.raw)
                responses["data/daily-calendars-2026.csv"] = bad
                self.assert_cli_failure_unchanged(responses.__getitem__)

    def test_forbidden_json_fields_fail_recursively_without_writes(self):
        for key in sorted(update.FORBIDDEN_KEYS | {"paidUntil", "API-Key", "principalId"}):
            with self.subTest(key=key):
                responses = dict(self.raw)
                responses["data/calendar-verification-cases.json"] = json.dumps(
                    {"records": [{"nested": {key: "private-fixture"}}]}).encode()
                self.assert_cli_failure_unchanged(responses.__getitem__)

    def test_forbidden_csv_fields_and_embedded_private_json_fail(self):
        for bad in (b'market_id,paid_until\nSSE,1\n',
                    b'market_id,detail\nSSE,"{""principal_id"":""private""}"\n'):
            responses = dict(self.raw)
            responses["data/daily-calendars-2026.csv"] = bad
            self.assert_cli_failure_unchanged(responses.__getitem__)

    def test_pro_alert_kinds_fail_but_public_revisions_and_labels_survive(self):
        for kind in sorted(update.FORBIDDEN_VALUES):
            responses = dict(self.raw)
            responses["data/calendar-fact-changes.json"] = json.dumps({"kind": kind}).encode()
            self.assert_cli_failure_unchanged(responses.__getitem__)
        for name, raw in self.raw.items():
            self.assertEqual((self.root / name).read_bytes(), raw)

    def test_unknown_source_not_allowed(self):
        with patch.object(update, "urlopen") as request:
            for name in ("data/pack/release.json", "account/events", "https://other.example/data.json"):
                with self.assertRaises(ValueError):
                    update.fetch_bytes(name)
            request.assert_not_called()

    def test_manifest_hashes_and_byte_preservation(self):
        manifest = json.loads((self.root / "data/manifest.json").read_bytes())
        self.assertEqual(len(manifest["files"]), len(update.SOURCE_FILES))
        for record in manifest["files"]:
            raw = self.raw[record["path"]]
            self.assertEqual(record["bytes"], len(raw))
            self.assertEqual(record["sha256"], update.hashlib.sha256(raw).hexdigest())
            self.assertEqual(record["source_url"], update.BASE_URL + "/" + record["path"])
            self.assertEqual((self.root / record["path"]).read_bytes(), raw)

    def test_changed_source_updates_snapshot_and_capture(self):
        responses = dict(self.raw)
        name = "data/calendar-fact-changes.json"
        responses[name] = b'{"changes":[],"note":"new public baseline"}\n'
        self.assertTrue(self.run_update(responses, now="2026-12-08T00:00:00+00:00"))
        self.assertEqual((self.root / name).read_bytes(), responses[name])
        manifest = json.loads((self.root / "data/manifest.json").read_bytes())
        record = next(row for row in manifest["files"] if row["path"] == name)
        self.assertEqual(record["sha256"], update.hashlib.sha256(responses[name]).hexdigest())
        self.assertEqual(record["fetched_at"], "2026-12-08T00:00:00+00:00")
        self.assertFalse(self.run_update(responses, now="2026-12-15T00:00:00+00:00"))

    def test_no_changes_no_writes_or_commit(self):
        def git(*args):
            return subprocess.check_output(["git", "-C", str(self.root), *args], stderr=subprocess.STDOUT).decode().strip()
        git("init", "--initial-branch=main")
        git("config", "user.name", "Offline test")
        git("config", "user.email", "offline@example.invalid")
        git("add", "data/", "openapi.json")
        git("commit", "-m", "Fixture baseline")
        before = self.snapshot()
        head = git("rev-parse", "HEAD")
        self.assertFalse(self.run_update(self.raw, now="2026-12-08T00:00:00+00:00"))
        self.assertEqual(before, self.snapshot())
        self.assertEqual(git("status", "--porcelain"), "")
        self.assertEqual(git("rev-parse", "HEAD"), head)
        self.assertEqual(git("rev-list", "--count", "HEAD"), "1")


if __name__ == "__main__":
    unittest.main()
