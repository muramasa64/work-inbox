import json
import os
import re
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")

ASANA_READ = {
    "mcp__claude_ai_Asana__get_me",
    "mcp__claude_ai_Asana__get_my_tasks",
    "mcp__claude_ai_Asana__get_task",
}
ASANA_WRITE = {
    "add_comment", "add_record_comment", "create_project", "create_project_from_template",
    "create_project_status_update", "create_records", "create_table",
    "create_task_from_template", "create_tasks", "delete_record", "delete_task",
    "update_notifications", "update_project", "update_records", "update_table",
    "update_tasks",
}


def frontmatter(path):
    text = open(os.path.join(ROOT, path), encoding="utf8").read()
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert m, path
    fields = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        fields[k.strip()] = v.strip()
    return fields


def csv(value):
    return {x.strip() for x in value.split(",") if x.strip()}


class Manifest(unittest.TestCase):
    def test_plugin_json(self):
        data = json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json")))
        self.assertEqual(data["name"], "work-inbox")

    def test_hooks_json(self):
        data = json.load(open(os.path.join(ROOT, "hooks", "hooks.json")))
        entry = data["hooks"]["SessionStart"][0]
        self.assertEqual(entry["matcher"], "startup|clear")
        command = entry["hooks"][0]["command"]
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/bin/work-inbox-show", command)
        self.assertIn("--hook", command)

    def test_bin_is_executable(self):
        for name in ("work-inbox-show", "work-inbox-save"):
            self.assertTrue(os.access(os.path.join(ROOT, "bin", name), os.X_OK))


class CollectorIsReadOnly(unittest.TestCase):
    def setUp(self):
        self.fm = frontmatter("agents/inbox-collector.md")

    def test_name(self):
        self.assertEqual(self.fm["name"], "inbox-collector")

    def test_tools_are_exactly_the_asana_reads(self):
        self.assertEqual(csv(self.fm["tools"]), ASANA_READ)

    def test_every_asana_write_tool_is_denied(self):
        denied = csv(self.fm["disallowedTools"])
        for tool in ASANA_WRITE:
            self.assertIn("mcp__claude_ai_Asana__" + tool, denied)

    def test_no_shell_or_file_tools(self):
        for tool in csv(self.fm["tools"]):
            self.assertTrue(tool.startswith("mcp__claude_ai_Asana__get_"))


class Skill(unittest.TestCase):
    def test_frontmatter(self):
        fm = frontmatter("skills/inbox/SKILL.md")
        self.assertEqual(fm["name"], "inbox")
        self.assertTrue(fm["description"])

    def test_skill_never_names_asana_write_tools(self):
        text = open(os.path.join(ROOT, "skills", "inbox", "SKILL.md"), encoding="utf8").read()
        for tool in ASANA_WRITE:
            self.assertNotIn(tool, text)


class NoRealData(unittest.TestCase):
    def test_no_chief_of_staff_or_herdr_dependencies_in_shipped_files(self):
        banned = ("HC_TERMINAL_ID", "TASKS.md", "hc send", "hc run", "chief-of-staff")
        for base in ("bin", "lib", "agents", "skills", "hooks", ".claude-plugin"):
            for dirpath, _, files in os.walk(os.path.join(ROOT, base)):
                for f in files:
                    if f.endswith(".pyc"):
                        continue
                    text = open(os.path.join(dirpath, f), encoding="utf8").read()
                    for word in banned:
                        self.assertNotIn(word, text, os.path.join(dirpath, f))


if __name__ == "__main__":
    unittest.main()
