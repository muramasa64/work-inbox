import os
import sys
import unittest
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))

from work_inbox import lines as inbox_lines  # noqa: E402

JST = timezone(timedelta(hours=9))
TODAY = date(2026, 1, 15)
NOW = datetime(2026, 1, 15, 9, 30, tzinfo=JST)
COLLECTED = "2026-01-15T09:00:00+09:00"


SLACK_LINE = "Slack の To-Do は Slack で見てください"


def task(name, due_on=None, **extra):
    return {
        "name": name,
        "url": f"https://example.invalid/{name}",
        "due_on": due_on,
        **extra,
    }


def inbox(tasks=None, collected_at=COLLECTED, asana=None):
    return {
        "version": 1,
        "collected_at": collected_at,
        "asana": asana or {"status": "ok", "tasks": tasks or []},
    }


def run(data, now=NOW):
    return inbox_lines.summarize(data, TODAY, now)


class OverdueOnly(unittest.TestCase):
    def test_overdue_only_picks_closest_to_today(self):
        data = inbox([task("古い", "2026-01-05"), task("新しい", "2026-01-13")])
        lines, needs_collect = run(data)
        self.assertEqual(
            lines,
            [
                "次の1件：新しい（期限切れ 2日） https://example.invalid/新しい",
                "残り 1件（期限切れ 1）",
                SLACK_LINE,
            ],
        )
        self.assertFalse(needs_collect)


class TodayOnly(unittest.TestCase):
    def test_today_only(self):
        lines, _ = run(inbox([task("今日の件", "2026-01-15")]))
        self.assertEqual(
            lines,
            [
                "次の1件：今日の件（今日） https://example.invalid/今日の件",
                "残り 0件",
                SLACK_LINE,
            ],
        )


class Empty(unittest.TestCase):
    def test_no_tasks(self):
        lines, needs_collect = run(inbox([]))
        self.assertEqual(lines, ["次の1件：なし", "残り 0件", SLACK_LINE])
        self.assertFalse(needs_collect)


class Priority(unittest.TestCase):
    def first(self, tasks):
        lines, _ = run(inbox(tasks))
        return lines[0]

    def test_due_today_beats_overdue(self):
        first = self.first(
            [task("期限切れ", "2026-01-14"), task("今日", "2026-01-15")]
        )
        self.assertIn("今日（今日）", first)

    def test_overdue_beats_future_and_future_is_earliest_first(self):
        self.assertIn(
            "期限切れ（期限切れ 1日）",
            self.first([task("先", "2026-01-16"), task("期限切れ", "2026-01-14")]),
        )
        self.assertIn(
            "近い先（1/16）",
            self.first([task("遠い先", "2026-02-01"), task("近い先", "2026-01-16")]),
        )

    def test_overdue_is_closest_to_today_first(self):
        first = self.first(
            [task("古い", "2026-01-01"), task("過ぎたばかり", "2026-01-14")]
        )
        self.assertIn("過ぎたばかり（期限切れ 1日）", first)

    def test_dated_beats_undated_and_ties_keep_file_order(self):
        self.assertIn(
            "期限あり（1/16）",
            self.first([task("期限なし", None), task("期限あり", "2026-01-16")]),
        )
        self.assertIn(
            "先に書いた（期限なし）",
            self.first([task("先に書いた"), task("後に書いた")]),
        )

    def test_my_tasks_assignee_status_is_ignored(self):
        first = self.first(
            [
                task("選んだ", None, assignee_status="today"),
                task("期限切れ", "2026-01-01"),
            ]
        )
        self.assertIn("期限切れ（期限切れ 14日）", first)

    def test_remaining_counts_exclude_next_and_omit_zero(self):
        lines, _ = run(
            inbox(
                [
                    task("a", "2026-01-15"),
                    task("b", "2026-01-01"),
                    task("c", "2026-01-02"),
                    task("d", "2026-02-01"),
                    task("e"),
                    task("f"),
                ]
            )
        )
        self.assertEqual(lines[1], "残り 5件（期限切れ 2、先 1、期限なし 2）")


class ReadFailures(unittest.TestCase):
    def test_asana_error_is_not_shown_as_zero(self):
        data = inbox(asana={"status": "error", "error": "認証切れ"})
        lines, needs_collect = run(data)
        self.assertEqual(
            lines, ["次の1件：Asanaが読めなかった", "残り：不明", SLACK_LINE]
        )
        self.assertFalse(needs_collect)

    def test_slack_is_never_read(self):
        data = {
            **inbox([task("a", "2026-01-14")]),
            "slack": {"status": "error", "error": "無視される"},
        }
        lines, needs_collect = run(data)
        self.assertIn("次の1件：a", lines[0])
        self.assertEqual(lines[2], SLACK_LINE)
        self.assertFalse(needs_collect)

    def test_old_format_file_is_still_readable(self):
        data = {
            **inbox([task("a", "2026-01-15", assignee_status="inbox")]),
            "slack": {"status": "ok", "saved_count": 4},
        }
        lines, needs_collect = run(data)
        self.assertEqual(
            lines,
            [
                "次の1件：a（今日） https://example.invalid/a",
                "残り 0件",
                SLACK_LINE,
            ],
        )
        self.assertFalse(needs_collect)


class FileProblems(unittest.TestCase):
    def test_missing_file(self):
        lines, needs_collect = run(None)
        self.assertEqual(
            lines,
            ["次の1件：未収集（inbox.json が無い）", "残り：不明", SLACK_LINE],
        )
        self.assertTrue(needs_collect)

    def test_unparsable_file(self):
        lines, needs_collect = run(inbox_lines.BROKEN)
        self.assertEqual(
            lines,
            ["次の1件：読めない（inbox.json が壊れている）", "残り：不明", SLACK_LINE],
        )
        self.assertTrue(needs_collect)

    def test_wrong_shape_is_broken(self):
        broken = [
            [],
            {},
            {**inbox(), "version": 2},
            {**inbox(), "collected_at": "昨日"},
            {**inbox(), "collected_at": "2026-01-15T09:00:00"},
        ]
        for data in broken:
            with self.subTest(data=data):
                lines, needs_collect = run(data)
                self.assertTrue(lines[0].startswith("次の1件：読めない"))
                self.assertEqual(lines[2], SLACK_LINE)
                self.assertTrue(needs_collect)

    def test_malformed_asana_is_treated_as_asana_error(self):
        for asana in (
            {"status": "ok", "tasks": [task("a", "来週")]},
            {"status": "ok"},
            {"status": "maybe"},
            {"status": "ok", "tasks": [{"name": "url無し", "due_on": None}]},
        ):
            with self.subTest(asana=asana):
                lines, needs_collect = run(inbox(asana=asana))
                self.assertEqual(lines[0], "次の1件：Asanaが読めなかった")
                self.assertEqual(lines[2], SLACK_LINE)
                self.assertFalse(needs_collect)

    def test_missing_asana_section(self):
        no_asana = {k: v for k, v in inbox().items() if k != "asana"}
        lines, _ = run(no_asana)
        self.assertEqual(lines[0], "次の1件：Asanaが読めなかった")
        self.assertEqual(lines[2], SLACK_LINE)


class Stale(unittest.TestCase):
    def test_stale_is_shown_with_age_and_needs_collect(self):
        data = inbox([task("a", "2026-01-14")], collected_at="2026-01-14T19:00:00+09:00")
        lines, needs_collect = run(data)
        self.assertEqual(
            lines[0],
            "（古い：収集は14時間前）次の1件：a（期限切れ 1日） https://example.invalid/a",
        )
        self.assertEqual(lines[2], SLACK_LINE)
        self.assertTrue(needs_collect)

    def test_exactly_at_threshold_is_fresh(self):
        data = inbox(collected_at="2026-01-15T03:30:00+09:00")
        lines, needs_collect = run(data)
        self.assertFalse(lines[0].startswith("（古い"))
        self.assertFalse(needs_collect)

    def test_future_collected_at_is_fresh(self):
        data = inbox(collected_at="2026-01-15T12:00:00+09:00")
        _, needs_collect = run(data)
        self.assertFalse(needs_collect)

    def test_stale_threshold_is_configurable(self):
        data = inbox(collected_at="2026-01-15T09:00:00+09:00")
        _, needs_collect = inbox_lines.summarize(data, TODAY, NOW, stale_after=60)
        self.assertTrue(needs_collect)

    def test_stale_with_asana_error_keeps_error_line_and_marks_age(self):
        data = inbox(
            asana={"status": "error"}, collected_at="2026-01-14T09:00:00+09:00"
        )
        lines, needs_collect = run(data)
        self.assertEqual(lines[0], "（古い：収集は24時間前）次の1件：Asanaが読めなかった")
        self.assertTrue(needs_collect)


class Listing(unittest.TestCase):
    def test_listing_groups_in_priority_order_with_urls(self):
        data = inbox(
            [
                task("先", "2026-02-01"),
                task("なし"),
                task("古い切れ", "2026-01-05"),
                task("切れ", "2026-01-10"),
                task("今日", "2026-01-15"),
            ]
        )
        self.assertEqual(
            inbox_lines.listing(data, TODAY),
            [
                "期限切れ",
                "切れ（期限切れ 5日） https://example.invalid/切れ",
                "古い切れ（期限切れ 10日） https://example.invalid/古い切れ",
                "今日",
                "今日（今日） https://example.invalid/今日",
                "先の予定",
                "先（2/1） https://example.invalid/先",
                "期限なし",
                "なし（期限なし） https://example.invalid/なし",
                SLACK_LINE,
            ],
        )

    def test_listing_skips_empty_groups(self):
        lines = inbox_lines.listing(inbox([task("a", "2026-01-15")]), TODAY)
        self.assertEqual(lines[0], "今日")
        self.assertNotIn("期限切れ", lines)

    def test_listing_shows_asana_error_reason(self):
        data = inbox(asana={"status": "error", "error": "認証切れ"})
        lines = inbox_lines.listing(data, TODAY)
        self.assertEqual(lines, ["Asanaが読めなかった：認証切れ", SLACK_LINE])

    def test_listing_of_missing_or_broken_is_the_three_lines(self):
        for data in (None, inbox_lines.BROKEN):
            with self.subTest(data=data):
                lines = inbox_lines.listing(data, TODAY)
                self.assertEqual(len(lines), 3)
                self.assertEqual(lines[2], SLACK_LINE)



class English(unittest.TestCase):
    FOOTER = "Check your Slack To-Dos in Slack"

    def run_en(self, data):
        return inbox_lines.summarize(data, TODAY, NOW, lang="en")

    def test_three_lines(self):
        data = inbox(
            [
                task("a", "2026-01-12"),
                task("b", "2026-01-15"),
                task("c", "2026-02-01"),
                task("d"),
            ]
        )
        lines, needs_collect = self.run_en(data)
        self.assertEqual(
            lines,
            [
                "Next: b (today) https://example.invalid/b",
                "Remaining 3 (overdue 1, later 1, no due date 1)",
                self.FOOTER,
            ],
        )
        self.assertFalse(needs_collect)

    def test_labels(self):
        lines, _ = self.run_en(inbox([task("a", "2026-01-12")]))
        self.assertEqual(lines[0], "Next: a (overdue 3d) https://example.invalid/a")
        self.assertEqual(lines[1], "Remaining 0")

    def test_empty_and_failures(self):
        self.assertEqual(
            self.run_en(inbox([]))[0], ["Next: none", "Remaining 0", self.FOOTER]
        )
        self.assertEqual(
            self.run_en(inbox(asana={"status": "error"}))[0],
            ["Next: could not read Asana", "Remaining: unknown", self.FOOTER],
        )
        self.assertEqual(
            self.run_en(None)[0],
            ["Next: not collected yet (no inbox.json)", "Remaining: unknown", self.FOOTER],
        )
        self.assertEqual(
            self.run_en(inbox_lines.BROKEN)[0][0],
            "Next: unreadable (inbox.json is broken)",
        )

    def test_stale_prefix(self):
        data = inbox([task("a", "2026-01-14")], collected_at="2026-01-14T19:00:00+09:00")
        lines, needs_collect = self.run_en(data)
        self.assertEqual(
            lines[0],
            "(stale: collected 14h ago) Next: a (overdue 1d) https://example.invalid/a",
        )
        self.assertTrue(needs_collect)

    def test_listing(self):
        data = inbox([task("a", "2026-02-01"), task("b")])
        self.assertEqual(
            inbox_lines.listing(data, TODAY, lang="en"),
            [
                "Later",
                "a (2/1) https://example.invalid/a",
                "No due date",
                "b (no due date) https://example.invalid/b",
                self.FOOTER,
            ],
        )

    def test_listing_error_reason(self):
        data = inbox(asana={"status": "error", "error": "auth expired"})
        self.assertEqual(
            inbox_lines.listing(data, TODAY, lang="en"),
            ["Could not read Asana: auth expired", self.FOOTER],
        )

    def test_unknown_language_falls_back_to_japanese(self):
        lines, _ = inbox_lines.summarize(inbox([]), TODAY, NOW, lang="xx")
        self.assertEqual(lines[0], "次の1件：なし")
        lines, _ = inbox_lines.summarize(inbox([]), TODAY, NOW, lang=None)
        self.assertEqual(lines[0], "次の1件：なし")


if __name__ == "__main__":
    unittest.main()
