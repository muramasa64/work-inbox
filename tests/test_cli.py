import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

ROOT = os.path.join(os.path.dirname(__file__), "..")
SHOW = os.path.join(ROOT, "bin", "work-inbox-show")
SAVE = os.path.join(ROOT, "bin", "work-inbox-save")


def run(cmd, *args, env=None, stdin=None):
    e = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("INBOX_", "CLAUDE_PLUGIN"))
    }
    e.update(env or {})
    return subprocess.run(
        [sys.executable, cmd, *args],
        capture_output=True,
        text=True,
        env=e,
        input=stdin,
    )


def fresh():
    now = datetime.now(timezone(timedelta(hours=9))).isoformat()
    return {
        "version": 1,
        "collected_at": now,
        "asana": {
            "status": "ok",
            "tasks": [
                {"name": "架空のタスク", "url": "https://example.invalid/1", "due_on": None}
            ],
        },
    }


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "inbox.json")

    def tearDown(self):
        self.dir.cleanup()

    def write(self, data):
        with open(self.path, "w", encoding="utf8") as f:
            json.dump(data, f)


class Show(Base):
    def test_three_lines_and_exit_zero(self):
        self.write(fresh())
        r = run(SHOW, "--file", self.path)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(
            r.stdout.splitlines(),
            [
                "次の1件：架空のタスク（期限なし） https://example.invalid/1",
                "残り 0件",
                "Slack の To-Do は Slack で見てください",
            ],
        )

    def test_english(self):
        self.write(fresh())
        r = run(SHOW, "--file", self.path, env={"INBOX_LANG": "en"})
        self.assertEqual(r.stdout.splitlines()[2], "Check your Slack To-Dos in Slack")

    def test_missing_broken_stale_exit_two(self):
        r = run(SHOW, "--file", self.path)
        self.assertEqual(r.returncode, 2)
        open(self.path, "w").write("{oops")
        self.assertEqual(run(SHOW, "--file", self.path).returncode, 2)
        old = fresh()
        old["collected_at"] = "2020-01-01T00:00:00+09:00"
        self.write(old)
        r = run(SHOW, "--file", self.path)
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stdout.startswith("（古い："))

    def test_all_lists_by_group(self):
        self.write(fresh())
        r = run(SHOW, "--file", self.path, "--all")
        self.assertEqual(r.stdout.splitlines()[0], "期限なし")

    def test_file_from_environment_and_plugin_data(self):
        self.write(fresh())
        self.assertEqual(run(SHOW, env={"INBOX_FILE": self.path}).returncode, 0)
        self.assertEqual(run(SHOW, env={"CLAUDE_PLUGIN_DATA": self.dir.name}).returncode, 0)


class DataDir(Base):
    def test_data_dir_option_for_show_and_save(self):
        payload = json.dumps({"complete": True, "tasks": []})
        r = run(SAVE, "--data-dir", self.dir.name, stdin=payload)
        self.assertEqual(r.returncode, 0)
        self.assertTrue(os.path.exists(self.path))
        r = run(SHOW, "--data-dir", self.dir.name)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.splitlines()[0], "次の1件：なし")


class Hook(Base):
    def hook(self, env=None):
        r = run(SHOW, "--hook", "--file", self.path, env=env)
        self.assertEqual(r.returncode, 0)
        return json.loads(r.stdout)["hookSpecificOutput"]

    def test_fresh_context_has_lines_and_no_refresh_request(self):
        self.write(fresh())
        out = self.hook()
        self.assertEqual(out["hookEventName"], "SessionStart")
        ctx = out["additionalContext"]
        self.assertIn("次の1件：架空のタスク", ctx)
        self.assertIn("fresh", ctx)
        self.assertNotIn("refresh", ctx.lower().replace("freshly", ""))

    def test_stale_missing_broken_ask_for_refresh(self):
        old = fresh()
        old["collected_at"] = "2020-01-01T00:00:00+09:00"
        for setup in (lambda: None, lambda: open(self.path, "w").write("{x"), lambda: self.write(old)):
            setup()
            ctx = self.hook()["additionalContext"]
            self.assertIn("work-inbox:inbox", ctx)
            self.assertIn("refresh", ctx)

    def test_auto_refresh_off_does_not_ask(self):
        ctx = self.hook(env={"INBOX_AUTO_REFRESH": "0"})["additionalContext"]
        self.assertNotIn("work-inbox:inbox", ctx)
        self.assertIn("次の1件：未収集", ctx)

    def test_hook_never_fails(self):
        r = run(SHOW, "--hook", "--file", os.path.join(self.dir.name, "x", "y"))
        self.assertEqual(r.returncode, 0)
        r = run(SHOW, "--hook", "--file", self.path, env={"INBOX_STALE_AFTER": "abc"})
        self.assertEqual(r.returncode, 0)


class Save(Base):
    def test_saves_and_reports_counts_only(self):
        payload = json.dumps(
            {"complete": True, "tasks": [{"name": "秘密のタスク", "url": "https://example.invalid/9", "due_on": "2026-01-01"}]}
        )
        r = run(SAVE, "--file", self.path, stdin=payload)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "saved: asana=ok (1 tasks)")
        self.assertNotIn("秘密", r.stdout + r.stderr)
        data = json.load(open(self.path, encoding="utf8"))
        self.assertEqual(data["asana"]["tasks"][0]["due_on"], "2026-01-01")
        self.assertEqual(run(SHOW, "--file", self.path).returncode, 0)

    def test_bad_input_saves_error_state(self):
        r = run(SAVE, "--file", self.path, stdin="garbage")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "saved: asana=error")
        self.assertEqual(json.load(open(self.path))["asana"]["status"], "error")

    def test_unwritable_path_exits_one(self):
        r = run(SAVE, "--file", "/dev/null/x/inbox.json", stdin="{}")
        self.assertEqual(r.returncode, 1)


if __name__ == "__main__":
    unittest.main()
