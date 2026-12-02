"""inbox.json から、やることの3行を作る。

ファイルも時計も触らない純粋な関数。仕様は docs/spec.md。
"""

from datetime import date, datetime

from .messages import catalog

BROKEN = object()
DEFAULT_STALE_AFTER = 21600


def _due(t):
    return date.fromisoformat(t["due_on"]) if t.get("due_on") else None


def _category(t, today):
    due = _due(t)
    if due is None:
        return "none"
    if due < today:
        return "overdue"
    if due == today:
        return "today"
    return "later"


def _label(t, today, m):
    due = _due(t)
    cat = _category(t, today)
    if cat == "overdue":
        return m["due_overdue"].format(days=(today - due).days)
    if cat == "later":
        return m["due_later"].format(month=due.month, day=due.day)
    return m["due_" + cat]


def _rank(t, today):
    cat = _category(t, today)
    due = _due(t)
    if cat == "today":
        return (0, 0)
    if cat == "overdue":
        return (1, -due.toordinal())
    if cat == "later":
        return (2, due.toordinal())
    return (3, 0)


def _remaining(rest, today, m):
    counts = {"overdue": 0, "today": 0, "later": 0, "none": 0}
    for t in rest:
        counts[_category(t, today)] += 1
    parts = [
        m["part"].format(label=m["cat_" + k], count=counts[k])
        for k in ("overdue", "today", "later", "none")
        if counts[k]
    ]
    if not parts:
        return m["remaining_zero"]
    return m["remaining"].format(n=len(rest), parts=m["parts_sep"].join(parts))


def _asana_tasks(asana):
    """Asana の節が正しければ task の一覧を、形が違えば None を返す。"""
    try:
        if asana["status"] != "ok":
            return None
        tasks = asana["tasks"]
        if not isinstance(tasks, list):
            return None
        for t in tasks:
            if not (isinstance(t["name"], str) and isinstance(t["url"], str)):
                return None
            _due(t)
        return tasks
    except (KeyError, TypeError, ValueError):
        return None


def collected_at(data):
    """収集時刻（タイムゾーン付き）。形が違えば None。"""
    try:
        if not isinstance(data, dict) or data["version"] != 1:
            return None
        at = datetime.fromisoformat(data["collected_at"])
    except (KeyError, TypeError, ValueError):
        return None
    return at if at.tzinfo else None


def _unknown(reason, m):
    return [m[reason], m["remaining_unknown"], m["footer"]]


def summarize(data, today, now, stale_after=DEFAULT_STALE_AFTER, lang=None):
    """(3行のリスト, 収集し直すべきか) を返す。data は None（ファイル無し）、BROKEN、または読んだ JSON。"""
    m = catalog(lang)
    if data is None:
        return _unknown("not_collected", m), True
    collected = collected_at(data)
    if collected is None:
        return _unknown("broken", m), True

    tasks = _asana_tasks(data.get("asana"))
    if tasks is not None:
        tasks = sorted(tasks, key=lambda t: _rank(t, today))
        if tasks:
            nxt = tasks[0]
            first = m["next"].format(
                name=nxt["name"], due=_label(nxt, today, m), url=nxt["url"]
            )
        else:
            first = m["next_none"]
        second = _remaining(tasks[1:], today, m)
    else:
        first = m["asana_failed"]
        second = m["remaining_unknown"]

    age = max((now - collected).total_seconds(), 0)
    stale = age > stale_after
    if stale:
        first = m["stale"].format(hours=int(age // 3600)) + first
    return [first, second, m["footer"]], stale


GROUPS = ("overdue", "today", "later", "none")


def listing(data, today, lang=None):
    """全部見たい時の一覧。区分ごとに、優先順位の順で1件1行。"""
    m = catalog(lang)
    if data is None:
        return _unknown("not_collected", m)
    if collected_at(data) is None:
        return _unknown("broken", m)
    lines = []
    tasks = _asana_tasks(data.get("asana"))
    if tasks is None:
        asana = data.get("asana")
        reason = asana.get("error") if isinstance(asana, dict) else None
        if reason:
            lines.append(m["list_asana_failed_reason"].format(reason=reason))
        else:
            lines.append(m["list_asana_failed"])
    else:
        tasks = sorted(tasks, key=lambda t: _rank(t, today))
        for key in GROUPS:
            group = [t for t in tasks if _category(t, today) == key]
            if group:
                lines.append(m["group_" + key])
                lines += [
                    m["list_item"].format(
                        name=t["name"], due=_label(t, today, m), url=t["url"]
                    )
                    for t in group
                ]
    lines.append(m["footer"])
    return lines


def status(data, now, stale_after=DEFAULT_STALE_AFTER):
    """状態ファイルの状態を返す。missing、broken、stale、fresh のどれか。"""
    if data is None:
        return "missing"
    collected = collected_at(data)
    if collected is None:
        return "broken"
    age = max((now - collected).total_seconds(), 0)
    return "stale" if age > stale_after else "fresh"
