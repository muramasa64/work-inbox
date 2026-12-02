---
name: inbox
description: Shows the user's work to-do summary in three lines (the next task, what is left, a fixed Slack note) from their open Asana tasks, and refreshes it. Use when the user asks what to do next or about their tasks (for example "やることは？", "what's on my plate"), asks to refresh or see the full list, says they finished a task, or when the session-start context says the work-inbox data needs a refresh. Unrelated to the "Inbox" column of Asana My Tasks.
allowed-tools: Bash(work-inbox-show:*), Bash(work-inbox-save:*)
---

# work-inbox

The user's open Asana tasks are collected into a small file, and three lines are built from it. Reading Asana is done only by the `work-inbox:inbox-collector` subagent. This session never calls Asana tools itself, and nothing is ever written to Asana.

The data directory is `${CLAUDE_PLUGIN_DATA}`. Always pass it as `--data-dir` so the commands use the same file as the session-start hook.

## Show the three lines

Run:

```
work-inbox-show --data-dir "${CLAUDE_PLUGIN_DATA}"
```

Output the lines exactly as printed, without rewording, headings, or extra commentary. Exit code 2 means the data is missing, broken, or stale: show the lines, then refresh (below) if the user asked for current information or the session-start context asked for a refresh.

## Full list

When the user asks to see everything, run `work-inbox-show --data-dir "${CLAUDE_PLUGIN_DATA}" --all` and output the result as printed.

## Refresh

1. Call the Agent tool with `subagent_type` `work-inbox:inbox-collector` and the prompt `Collect my open Asana tasks and return the JSON object.` If the refresh was requested by the session-start context rather than by the user, run it in the background and continue with the user's own request.
2. Pass the subagent's final message to the save command on standard input, unchanged:

   ```
   work-inbox-save --data-dir "${CLAUDE_PLUGIN_DATA}" <<'INBOX_JSON_END'
   <the subagent's final message>
   INBOX_JSON_END
   ```

   The command validates the message and writes the file. It prints only counts.
3. Run `work-inbox-show --data-dir "${CLAUDE_PLUGIN_DATA}"` and output the new three lines as printed.

If the Agent call is refused because the subagent's tools are not available (the Asana connector is not connected), do not retry. Save this message instead, with the same save command, so the state is recorded as an Asana read failure:

```
{"complete": false, "error": "Asana tools not found"}
```

Then show the three lines, and add one line in the user's language: the Asana connector (claude.ai) must be connected for this plugin to work, and the user can ask for a refresh after connecting it. The same line applies whenever the saved reason is `Asana tools not found`. Do not show an empty list as if there were no tasks.

## The user says a task is done

Run the full list, find the task the user means, and reply with one line in the user's language: the candidate to mark complete in Asana, with the task name and URL. If it is not clear which task, ask. The user completes it in Asana. Do not call any Asana tool to do it.

## Rules

- Never call Asana tools (or Slack, mail, calendar tools) from this session for this skill.
- Never write to Asana.
- Never print task names or URLs anywhere except in the lines shown to the user.
