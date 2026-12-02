"""状態ファイルの読み書きと、収集結果の検査。仕様は docs/spec.md。"""

import json
import os
import tempfile
from datetime import date, datetime

from . import lines

MAX_ERROR_LENGTH = 200
GENERIC_ERROR = "collection failed"
UNPARSABLE_ERROR = "could not parse the collector output"
INVALID_ERROR = "the collector output had an invalid shape"


def default_path(env=None, data_dir=None):
    """INBOX_FILE、data_dir、CLAUDE_PLUGIN_DATA、既定の場所の順に、状態ファイルのパスを決める。"""
    env = os.environ if env is None else env
    if env.get("INBOX_FILE"):
        return env["INBOX_FILE"]
    data_dir = data_dir or env.get("CLAUDE_PLUGIN_DATA")
    if data_dir:
        return os.path.join(data_dir, "inbox.json")
    return os.path.expanduser("~/.local/state/work-inbox/inbox.json")


def read_inbox(path):
    try:
        with open(path, encoding="utf8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return lines.BROKEN


def write_atomic(path, data):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".inbox-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def extract_json(text):
    """文章やコードブロックに囲まれていてもよいので、最初の JSON オブジェクトを取り出す。"""
    decoder = json.JSONDecoder()
    start = text.find("{")
    while start != -1:
        try:
            obj, _ = decoder.raw_decode(text, start)
        except ValueError:
            start = text.find("{", start + 1)
            continue
        if isinstance(obj, dict):
            return obj
        start = text.find("{", start + 1)
    return None


def _local_date(due_at, tz):
    value = due_at.strip()
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    at = datetime.fromisoformat(value)
    if at.tzinfo is None:
        at = at.replace(tzinfo=tz)
    return at.astimezone(tz).date().isoformat()


def _task(raw, tz):
    """収集結果の1件を保存する形にする。形が違えば ValueError。"""
    name, url = raw["name"], raw["url"]
    if not (isinstance(name, str) and name and isinstance(url, str) and url):
        raise ValueError("name or url")
    due_on, due_at = raw.get("due_on"), raw.get("due_at")
    if due_on:
        date.fromisoformat(due_on)
        due = due_on
    elif due_at:
        due = _local_date(due_at, tz)
    else:
        due = None
    return {"name": name, "url": url, "due_on": due}


def _error(reason):
    reason = reason if isinstance(reason, str) and reason else GENERIC_ERROR
    return {"status": "error", "error": reason[:MAX_ERROR_LENGTH]}


def build_inbox(raw_text, now, tz):
    """収集サブエージェントの出力から、保存する inbox の形を作る。

    読めなかった物を、タスク0件にしない。一部だけ読めた結果も入れない。
    """
    obj = extract_json(raw_text or "")
    if obj is None:
        asana = _error(UNPARSABLE_ERROR)
    elif obj.get("complete") is not True:
        asana = _error(obj.get("error") if obj.get("complete") is False else INVALID_ERROR)
    else:
        try:
            raw_tasks = obj["tasks"]
            if not isinstance(raw_tasks, list):
                raise ValueError("tasks")
            asana = {"status": "ok", "tasks": [_task(t, tz) for t in raw_tasks]}
        except (KeyError, TypeError, ValueError, AttributeError):
            asana = _error(INVALID_ERROR)
    return {"version": 1, "collected_at": now.isoformat(), "asana": asana}
