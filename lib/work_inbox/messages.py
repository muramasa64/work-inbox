"""出力する文言の辞書。言語ごとに1か所へ集める。"""

DEFAULT_LANG = "ja"

MESSAGES = {
    "ja": {
        "footer": "Slack の To-Do は Slack で見てください",
        "next": "次の1件：{name}（{due}） {url}",
        "next_none": "次の1件：なし",
        "remaining": "残り {n}件（{parts}）",
        "remaining_zero": "残り 0件",
        "parts_sep": "、",
        "part": "{label} {count}",
        "cat_overdue": "期限切れ",
        "cat_today": "今日",
        "cat_later": "先",
        "cat_none": "期限なし",
        "due_overdue": "期限切れ {days}日",
        "due_today": "今日",
        "due_later": "{month}/{day}",
        "due_none": "期限なし",
        "asana_failed": "次の1件：Asanaが読めなかった",
        "remaining_unknown": "残り：不明",
        "not_collected": "次の1件：未収集（inbox.json が無い）",
        "broken": "次の1件：読めない（inbox.json が壊れている）",
        "stale": "（古い：収集は{hours}時間前）",
        "group_overdue": "期限切れ",
        "group_today": "今日",
        "group_later": "先の予定",
        "group_none": "期限なし",
        "list_item": "{name}（{due}） {url}",
        "list_asana_failed": "Asanaが読めなかった",
        "list_asana_failed_reason": "Asanaが読めなかった：{reason}",
    },
    "en": {
        "footer": "Check your Slack To-Dos in Slack",
        "next": "Next: {name} ({due}) {url}",
        "next_none": "Next: none",
        "remaining": "Remaining {n} ({parts})",
        "remaining_zero": "Remaining 0",
        "parts_sep": ", ",
        "part": "{label} {count}",
        "cat_overdue": "overdue",
        "cat_today": "today",
        "cat_later": "later",
        "cat_none": "no due date",
        "due_overdue": "overdue {days}d",
        "due_today": "today",
        "due_later": "{month}/{day}",
        "due_none": "no due date",
        "asana_failed": "Next: could not read Asana",
        "remaining_unknown": "Remaining: unknown",
        "not_collected": "Next: not collected yet (no inbox.json)",
        "broken": "Next: unreadable (inbox.json is broken)",
        "stale": "(stale: collected {hours}h ago) ",
        "group_overdue": "Overdue",
        "group_today": "Today",
        "group_later": "Later",
        "group_none": "No due date",
        "list_item": "{name} ({due}) {url}",
        "list_asana_failed": "Could not read Asana",
        "list_asana_failed_reason": "Could not read Asana: {reason}",
    },
}


def catalog(lang):
    """言語コードから辞書を引く。未設定や未知の値は日本語にする。"""
    return MESSAGES.get(lang or DEFAULT_LANG, MESSAGES[DEFAULT_LANG])
