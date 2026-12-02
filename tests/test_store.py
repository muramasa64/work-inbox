import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))

from work_inbox import lines, store  # noqa: E402

JST = timezone(timedelta(hours=9))
NOW = datetime(2026, 1, 15, 9, 30, tzinfo=JST)


def build(raw):
    return store.build_inbox(raw, NOW, JST)


def ok(*tasks):
    return json.dumps({"complete": True, "tasks": list(tasks)})


def t(name="架空", due_on=None, due_at=None, url="https://example.invalid/1"):
    return {"name": name, "url": url, "due_on": due_on, "due_at": due_at}


class BuildInbox(unittest.TestCase):
    def test_ok_result_gets_version_and_collected_at(self):
        data = build(ok(t(due_on="2026-01-12")))
        self.assertEqual(data["version"], 1)
        self.assertEqual(data["collected_at"], "2026-01-15T09:30:00+09:00")
        self.assertEqual(data["asana"]["status"], "ok")
        self.assertEqual(
            data["asana"]["tasks"],
            [{"name": "架空", "url": "https://example.invalid/1", "due_on": "2026-01-12"}],
        )

    def test_output_is_accepted_by_the_reader(self):
        data = build(ok(t(due_on="2026-01-12"), t("b")))
        out, needs = lines.summarize(data, NOW.date(), NOW)
        self.assertFalse(needs)
        self.assertIn("架空", out[0])

    def test_due_at_is_converted_to_local_date(self):
        data = build(ok(t(due_at="2026-01-14T20:00:00.000Z")))
        self.assertEqual(data["asana"]["tasks"][0]["due_on"], "2026-01-15")

    def test_due_on_wins_over_due_at(self):
        data = build(ok(t(due_on="2026-01-10", due_at="2026-01-14T20:00:00.000Z")))
        self.assertEqual(data["asana"]["tasks"][0]["due_on"], "2026-01-10")

    def test_no_due_date_is_null(self):
        data = build(ok(t()))
        self.assertIsNone(data["asana"]["tasks"][0]["due_on"])

    def test_code_fence_and_prose_around_json_are_accepted(self):
        body = ok(t(due_on="2026-01-12"))
        for raw in (f"```json\n{body}\n```", f"結果です。\n{body}\n以上"):
            with self.subTest(raw=raw[:12]):
                self.assertEqual(build(raw)["asana"]["status"], "ok")

    def test_empty_task_list_is_ok(self):
        data = build(ok())
        self.assertEqual(data["asana"], {"status": "ok", "tasks": []})

    def test_incomplete_read_is_error_without_tasks(self):
        raw = json.dumps({"complete": False, "tasks": [t()], "error": "page 2 failed"})
        data = build(raw)
        self.assertEqual(data["asana"], {"status": "error", "error": "page 2 failed"})

    def test_collector_error_reason_is_kept(self):
        raw = json.dumps({"complete": False, "error": "Asana tools not found"})
        self.assertEqual(build(raw)["asana"]["error"], "Asana tools not found")

    def test_incomplete_without_reason_gets_a_generic_one(self):
        data = build(json.dumps({"complete": False}))
        self.assertEqual(data["asana"]["status"], "error")
        self.assertTrue(data["asana"]["error"])

    def test_unparsable_or_wrong_shape_is_error_never_zero_tasks(self):
        bad = [
            "",
            "not json",
            "[]",
            "{}",
            json.dumps({"complete": True}),
            json.dumps({"complete": "yes", "tasks": []}),
            json.dumps({"complete": True, "tasks": "x"}),
            ok({"name": "url無し"}),
            ok(t(name="")),
            ok(t(due_on="来週")),
            ok(t(due_at="昨日")),
            ok(t(name=1)),
        ]
        for raw in bad:
            with self.subTest(raw=raw[:30]):
                data = build(raw)
                self.assertEqual(data["asana"]["status"], "error")
                self.assertNotIn("tasks", data["asana"])
                self.assertEqual(data["version"], 1)

    def test_error_reason_does_not_echo_task_data(self):
        data = build(ok(t(name="秘密のタスク", due_on="来週")))
        self.assertNotIn("秘密", json.dumps(data, ensure_ascii=False))

    def test_long_error_reason_is_truncated(self):
        raw = json.dumps({"complete": False, "error": "x" * 500})
        self.assertLessEqual(len(build(raw)["asana"]["error"]), 200)


class WriteAtomic(unittest.TestCase):
    def test_creates_parent_and_replaces_without_leftovers(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "sub", "inbox.json")
            store.write_atomic(path, {"a": 1})
            store.write_atomic(path, {"a": 2})
            self.assertEqual(json.load(open(path, encoding="utf8")), {"a": 2})
            self.assertEqual(os.listdir(os.path.dirname(path)), ["inbox.json"])


class ReadInbox(unittest.TestCase):
    def test_missing_broken_and_valid(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "inbox.json")
            self.assertIsNone(store.read_inbox(path))
            open(path, "w").write("{oops")
            self.assertIs(store.read_inbox(path), lines.BROKEN)
            open(path, "w").write('{"a": 1}')
            self.assertEqual(store.read_inbox(path), {"a": 1})


class DefaultPath(unittest.TestCase):
    def test_priority(self):
        self.assertEqual(
            store.default_path({"INBOX_FILE": "/x/a.json", "CLAUDE_PLUGIN_DATA": "/d"}),
            "/x/a.json",
        )
        self.assertEqual(
            store.default_path({"CLAUDE_PLUGIN_DATA": "/d"}), "/d/inbox.json"
        )
        self.assertEqual(
            store.default_path({"INBOX_FILE": "/x/a.json"}, data_dir="/e"), "/x/a.json"
        )
        self.assertEqual(
            store.default_path({"CLAUDE_PLUGIN_DATA": "/d"}, data_dir="/e"),
            "/e/inbox.json",
        )
        self.assertTrue(
            store.default_path({}).endswith(".local/state/work-inbox/inbox.json")
        )


class Status(unittest.TestCase):
    def test_states(self):
        good = {
            "version": 1,
            "collected_at": "2026-01-15T09:00:00+09:00",
            "asana": {"status": "ok", "tasks": []},
        }
        old = dict(good, collected_at="2026-01-14T00:00:00+09:00")
        self.assertEqual(lines.status(None, NOW), "missing")
        self.assertEqual(lines.status(lines.BROKEN, NOW), "broken")
        self.assertEqual(lines.status({}, NOW), "broken")
        self.assertEqual(lines.status(old, NOW), "stale")
        self.assertEqual(lines.status(good, NOW), "fresh")


if __name__ == "__main__":
    unittest.main()
