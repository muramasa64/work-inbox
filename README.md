English | [日本語](README_ja.md)

# work-inbox

A Claude Code plugin that shows your next work task and what is left, in three lines, from your open Asana tasks.
It only reads Asana. It never writes back.

```
Next: Review the estimate (overdue 3d) https://example.invalid/task/1
Remaining 5 (overdue 2, today 1, later 1, no due date 1)
Check your Slack To-Dos in Slack
```

The task names and URLs above are made up.

- Line 1 is the next task to start.
- Line 2 is the number of the other open tasks, by due date.
- Line 3 is a fixed note. Slack To-Dos (formerly "Later") cannot be read through an official API, so the plugin does not read Slack.

## Requirements

- Claude Code
- The Asana connector of claude.ai, connected to your account (the plugin uses the `mcp__claude_ai_Asana__get_me`, `get_my_tasks`, and `get_task` tools)
- Python 3 (standard library only; tested with 3.9)

If the connector is missing, the plugin shows "could not read Asana" and says that the connector is needed. It never shows an empty list as if you had no tasks.

## Try it

This repository is not published to a marketplace. Load it for one session with `--plugin-dir`, which does not change your settings.

```
claude --plugin-dir /path/to/work-inbox
```

## How it works

- **Session start**: a hook shows the three lines from the last collection. It takes under a second and uses no model call.
- **Refresh**: if the data is older than 6 hours, missing, or broken, Claude refreshes it in the background and shows the new three lines when done. A refresh reads about 50 tasks in one page and took about 50 seconds and about 0.24 USD in one measurement.
- **On request**: ask "what should I do?" (the skill `/work-inbox:inbox` is chosen automatically), "refresh", "show everything", or "I finished it".
  - "Show everything" lists all tasks by group (overdue, today, later, no due date).
  - "I finished it" prints one line with the task to mark complete in Asana. You complete it in Asana yourself.

The next task is chosen in this order: due today, overdue (the most recent first), due later (the earliest first), no due date. The My Tasks sections of Asana are not used.

## Configuration

Set environment variables in the `env` of your Claude Code `settings.json`.

| Variable | Default | Meaning |
|---|---|---|
| `INBOX_LANG` | `ja` | Language of the output: `ja` or `en` |
| `INBOX_AUTO_REFRESH` | `1` | Set to `0` to stop the automatic refresh at session start. Then the hook only shows the last result |
| `INBOX_STALE_AFTER` | `21600` | Seconds after which the data counts as stale |
| `INBOX_FILE` | the plugin data directory | Path of the data file |

## Safety

- The collector subagent `inbox-collector` can use only three read tools of Asana. It has no shell, no file access, and no other service. The write tools of Asana are also listed as denied.
- The data file is written only by `work-inbox-save`, after the result is checked. A result that cannot be read completely is saved as an error, never as zero tasks.
- The data file is stored in the plugin data directory (`~/.claude/plugins/data/<id>/inbox.json`), not in your repository. Task names and URLs are not written anywhere else.

## Limits

- Only tasks assigned to you are read. Tasks where you are a follower or requester are not.
- The due date is judged by the date only, in your local time zone.
- Other Asana MCP servers (not the claude.ai connector) are not supported yet.

## Development

```
python3 tests/test_lines.py
python3 tests/test_store.py
python3 tests/test_cli.py
python3 tests/test_plugin.py
claude plugin validate .
```

Design documents are in `docs/` (`design.md`, `use-cases.md`, `requirements.md`, `spec.md`, in Japanese). `spec.md` also records what was checked by running the plugin with `--plugin-dir`.
