# 仕様

プラグイン `work-inbox` の仕様である。
設計は `docs/design.md`、ユースケースは `docs/use-cases.md`、要件は `docs/requirements.md` にある。
元の仕組みから引き継ぐ決まりと、設計で決まった所を書く。

## 状態ファイル（inbox.json）

### 置き場所

パスは、次の順で決める。

1. `--file`
2. 環境変数 `INBOX_FILE`
3. `--data-dir` が指す `inbox.json`
4. `${CLAUDE_PLUGIN_DATA}/inbox.json`
5. `~/.local/state/work-inbox/inbox.json`

Bash ツールで動くコマンドには `CLAUDE_PLUGIN_DATA` が渡らないため、スキルは本文の `${CLAUDE_PLUGIN_DATA}` を展開して `--data-dir` に渡す。フックには `CLAUDE_PLUGIN_DATA` が渡る。2つは同じパスになる（確認済み）。

### 形

```json
{
  "version": 1,
  "collected_at": "2026-01-15T09:00:00+09:00",
  "asana": {
    "status": "ok",
    "tasks": [
      {
        "name": "架空のタスク",
        "url": "https://example.invalid/task/1",
        "due_on": "2026-01-12"
      }
    ]
  }
}
```

| キー | 型 | 意味 |
|---|---|---|
| `version` | 整数 | 形の版。現在は 1。それ以外は壊れているものとして扱う |
| `collected_at` | 文字列 | 保存した時刻。タイムゾーン付きの ISO 8601。`work-inbox-save` が付ける |
| `asana.status` | `"ok"` か `"error"` | Asana を最後まで読めたか |
| `asana.error` | 文字列 | `status` が `error` の時だけ。短い理由。データは入れない |
| `asana.tasks[].name` | 文字列 | タスク名 |
| `asana.tasks[].url` | 文字列 | タスクの URL |
| `asana.tasks[].due_on` | `"YYYY-MM-DD"` か `null` | 期限。`due_at` しか無い時は、ローカルの日付に直して入れる |

- `asana.tasks` には、自分担当の未完了タスクを、ページ送りを最後まで読んで全件入れる。最後まで読めなかった時は、一部を入れず `status` を `error` にする
- 上の表に無いキーがあっても、読み手は無視する
- 実行のたびに上書きする。履歴は持たない

## 次の1件の優先順位

`asana.tasks` を次の順で並べ、先頭を次の1件にする。同じ順位の中は、ファイルでの並びを保つ。

1. `due_on` が今日のもの
2. 期限切れ（`due_on` が今日より前）のもの。今日に近い順
3. `due_on` が今日より後のもの。早い順
4. `due_on` が `null` のもの

「今日」は、コマンドを実行したマシンのローカルの日付である。
期限切れを今日に近い順にするのは、期限を過ぎたばかりの物のほうが、古い物より取りかかりやすいからである。

## 3行の形式

```
次の1件：<名前>（<期限>） <URL>
残り <n>件（期限切れ <a>、今日 <b>、先 <c>、期限なし <d>）
Slack の To-Do は Slack で見てください
```

- 3行目は固定の一言で、状態ファイルの状態によらず、いつも同じである
- 期限の表記：`期限切れ <日数>日`、`今日`、`<月>/<日>`（先の予定）、`期限なし`
- 2行目は、次の1件を除いた残りの件数。件数が 0 の区分は省く。残りが無い時は `残り 0件`
- Asana の `tasks` が空の時は、1行目を `次の1件：なし`、2行目を `残り 0件` とする
- 文言は `lib/work_inbox/messages.py` の辞書にあり、言語は `INBOX_LANG`（`ja` か `en`）で選ぶ。上は日本語の文言で、英語の文言は「文言の辞書」の節にある

## 文言の辞書

英語（`en`）の文言は次のとおり。日本語は、この文書の各節に書いた文言である。

```
Next: <name> (<due>) <URL>
Remaining <n> (overdue <a>, today <b>, later <c>, no due date <d>)
Check your Slack To-Dos in Slack
```

| 日本語 | 英語 |
|---|---|
| `期限切れ <日数>日` | `overdue <days>d` |
| `今日` | `today` |
| `<月>/<日>` | `<month>/<day>` |
| `期限なし` | `no due date` |
| `次の1件：なし` / `残り 0件` | `Next: none` / `Remaining 0` |
| `次の1件：Asanaが読めなかった` / `残り：不明` | `Next: could not read Asana` / `Remaining: unknown` |
| `次の1件：未収集（inbox.json が無い）` | `Next: not collected yet (no inbox.json)` |
| `次の1件：読めない（inbox.json が壊れている）` | `Next: unreadable (inbox.json is broken)` |
| `（古い：収集は<n>時間前）` | `(stale: collected <n>h ago) ` |
| 一覧の見出し：`期限切れ`、`今日`、`先の予定`、`期限なし` | `Overdue`、`Today`、`Later`、`No due date` |
| `Asanaが読めなかった：<理由>` | `Could not read Asana: <reason>` |

2行目の区分名は、英語では `overdue`、`today`、`later`、`no due date` である。
言語によらず、`asana.error` の理由は、保存された文字列をそのまま出す。

## 一覧の形式（`--all`）

区分ごとに見出しを付け、優先順位の順に1件1行で出す。1行は `<名前>（<期限>） <URL>`。最後に3行目と同じ固定の一言を付ける。
Asana が読めなかった時は、一覧の代わりに、その理由（`asana.error`）を出す。

## 失敗の扱い

読めなかった物を0件として出さない。3行目は、どの場合も固定の一言である。

| 状況 | 1行目 | 2行目 |
|---|---|---|
| Asana の `status` が `error` | `次の1件：Asanaが読めなかった` | `残り：不明` |
| ファイルが無い | `次の1件：未収集（inbox.json が無い）` | `残り：不明` |
| JSON として壊れている、または形が違う | `次の1件：読めない（inbox.json が壊れている）` | `残り：不明` |
| 収集が古い | 先頭に `（古い：収集は<n>時間前）` を付ける | 通常どおり |

- 形が違うとは、`version` が 1 でない、`collected_at` が読めない（タイムゾーンが無い場合も含む）、のいずれか
- `asana` の節だけが形違いの時は、`status` が `error` の時と同じに扱う。形違いとは、`status` が `ok` と `error` 以外、`tasks` が無い、`due_on` が日付でない、タスクに `name` か `url` が無い、のいずれか
- 収集が古いとは、現在時刻と `collected_at` の差が `INBOX_STALE_AFTER` 秒（既定 21600、6時間）を超えること。`collected_at` が未来の時は差を 0 とする
- 古い時も、持っているデータから3行を出す。古さを隠さない
- `work-inbox-show` の終了コードは、通常は 0。ファイルが無い、壊れている、古い時は 2。Asana の読み取り失敗は 0 のままにする（収集し直しても直るとは限らないため）
- 「Asana のツールが見つからない」は、`asana.error` にその旨を入れた `error` として保存する

## コマンド

### `work-inbox-show`

状態ファイルを読み、3行を出す。

| 引数 | 意味 |
|---|---|
| なし | 3行を標準出力に出す |
| `--all` | 区分ごとの一覧を出す |
| `--file <path>` | 読むファイル |
| `--data-dir <dir>` | `INBOX_FILE` が無い時の、`inbox.json` を置くディレクトリ |
| `--hook` | SessionStart のフック用。`hookSpecificOutput.additionalContext` を含む JSON を出す。失敗しても終了コード 0 |

### `work-inbox-save`

収集結果を標準入力から受け取り、検査して、状態ファイルへ置き換える。

| 引数 | 意味 |
|---|---|
| `--file <path>`、`--data-dir <dir>` | `work-inbox-show` と同じ。パスの決め方も同じ |

入力の形、検査、日付の変換は `docs/design.md` の「収集の設計」にある。
入力は、収集サブエージェントの最後のメッセージである。文章やコードブロックに囲まれていてもよく、最初の JSON オブジェクトを使う。

| 入力 | 保存される `asana` |
|---|---|
| `complete` が `true`、`tasks` が正しい | `status: ok` と、変換した `tasks`（空でもよい） |
| `complete` が `false` | `status: error`、`error` は入力の理由（200文字まで。無ければ `collection failed`） |
| JSON として読めない | `status: error`、`error: could not parse the collector output` |
| 上のどれでもない、またはタスクが1件でも形違い（`name` か `url` が空、`due_on` や `due_at` が日時として読めない） | `status: error`、`error: the collector output had an invalid shape` |

- 一部のタスクだけを保存することはしない。形違いが1件でもあれば、全体を `error` にする
- `due_on` があればそれを使い、無ければ `due_at` をローカルの日付に直して `due_on` に入れる。どちらも無ければ `null`
- `collected_at` は、保存した時刻を `work-inbox-save` が付ける
- 標準出力は `saved: asana=ok (<n> tasks)` か `saved: asana=error` だけで、タスクの名前と URL は出さない
- 書けなかった時は、終了コード 1 と、理由を標準エラーに1行出す
- 保存する `error` の文字列は、言語によらず英語である。一覧（`--all`）では、そのまま出す

## 収集サブエージェント（`inbox-collector`）

- ファイル：`agents/inbox-collector.md`。`model` は `haiku`、`maxTurns` は 20
- 使うツール（読み取りだけ）：`mcp__claude_ai_Asana__get_me`、`mcp__claude_ai_Asana__get_my_tasks`、`mcp__claude_ai_Asana__get_task`。`tools` にこの3つだけを書く
- 拒否するツール：Asana の書き込み系16個を `disallowedTools` に書く（`update_tasks`、`create_tasks`、`delete_task`、`add_comment`、`update_notifications` など）
- `get_my_tasks` は、`completed_since=now`、`limit=100`、`opt_fields=name,due_on,due_at,permalink_url` で呼び、`next_page` のトークンを `offset` に渡して最後まで読む
- 返す物：`docs/design.md` の「返す JSON」の形。最後のメッセージに JSON オブジェクトだけを返す
- 必要なツールが無い時は、何も呼ばず `Asana tools not found` を理由にした `complete: false` を返す

## スキル（`inbox`）

- 受ける依頼：「やることは？」「更新して」「全部見たい」「終わった」
- ファイル：`skills/inbox/SKILL.md`。`allowed-tools` は `work-inbox-show` と `work-inbox-save` の Bash だけ
- 動き：3行を出す、一覧を出す、収集する（Agent ツールで `work-inbox:inbox-collector` を呼び、戻り値を `work-inbox-save` に渡し、`work-inbox-show` で3行を出す）、完了の候補を1行で出す
- 開始時のフックの文脈から収集する時は、裏で実行し、ユーザーの依頼を続ける
- サブエージェントの `tools` が解決できず Agent ツールが拒否した時は、再試行せず、`Asana tools not found` の `complete: false` を保存し、コネクタの接続が要ると1行で案内する
- スキルは Asana のツールを自分では呼ばない。Asana へ書き込まない

## フック

- イベント：`SessionStart`、`matcher` は `startup|clear`
- コマンド：`${CLAUDE_PLUGIN_ROOT}/bin/work-inbox-show --hook`
- `additionalContext` は英語で、次の内容を持つ。状態（`fresh`、`stale`、`missing`、`broken`）、ユーザーが最初の応答で3行をそのまま見ることを望んでいること、3行そのもの
- 状態が `fresh` でなく、`INBOX_AUTO_REFRESH` が `0` でない時は、3行を出したあとに、`work-inbox:inbox` スキルの収集の手順を裏で実行し、終わったら新しい3行を出すよう促す一文を足す
- Asana が `error` の状態は、新しい（`fresh`）ものとして扱う。失敗のたびに自動で収集し直して、費用が出続けるのを避けるため。ユーザーは「更新して」で収集し直せる

## 設定

| 環境変数 | 既定 | 意味 |
|---|---|---|
| `INBOX_FILE` | `${CLAUDE_PLUGIN_DATA}/inbox.json` | 状態ファイルのパス |
| `INBOX_STALE_AFTER` | 21600 | 収集が古いと見なすまでの秒数 |
| `INBOX_LANG` | `ja` | 出力の言語。`ja` か `en`。それ以外は `ja` |
| `INBOX_AUTO_REFRESH` | `1` | `0` にすると、フックは更新を促す文を足さない |

環境変数は、利用者の `settings.json` の `env` で設定できる。

## 既知の限界

- Slack の To-Do（旧「後で」）を読む公式の手段は無い。3行目の固定の一言は、そのための案内である
- 自分が担当者でない Asana のタスク（フォロワー、依頼元）は読まない
- 区分の判定は `due_on` の日付だけで行い、時刻は見ない
- 前提にする Asana のツールは、claude.ai のコネクタの物だけである

## 確認した動き

2026-12-02に、`claude -p` を `--plugin-dir` 付きで起動して確かめた。利用者の設定、インストール済みのプラグイン、marketplace は変えていない。
Asana を読む試験は、読み取りのツールだけを使い、結果のファイルはリポジトリの外に置いた。

| 項目 | 結果 |
|---|---|
| `claude plugin validate` | 通る。警告は、directory への提出に要る `README` と `LICENSE` と icon が無いことだけ（README は追加した。LICENSE は未決定） |
| 同梱の名前 | スキルは `work-inbox:inbox`、エージェントは `work-inbox:inbox-collector` として読み込まれる |
| コネクタのツール名 | `mcp__claude_ai_Asana__get_me` の形で合っている。エージェントの一覧にも、この名前のまま出る |
| 同梱エージェントからコネクタを使えるか | 使える。`tools` に書いた3つのうち、`get_me` と `get_my_tasks` が許可の確認なしで呼ばれた |
| スキルから同梱エージェントを呼べるか | 呼べる。Agent ツールに `subagent_type: work-inbox:inbox-collector` を渡す |
| `tools` が解決できない時 | Agent ツールが「ツールが0個で起動することになるので拒否する」と返す。スキルはこれを、コネクタが無い場合として扱う |
| `${CLAUDE_PLUGIN_DATA}` | スキルの本文で展開され、Bash のコマンドに入る。フックの環境変数と同じパスになる。`--plugin-dir` では、識別子は `work-inbox-inline` になる |
| SessionStart の `additionalContext` | Claude の最初の応答に届き、3行がそのまま出た |
| SessionStart の `systemMessage` | 確認できていない。`-p` では画面表示を見られないため。使っていない |
| `bin/` | `work-inbox-show` と `work-inbox-save` が、素のコマンド名で Bash ツールから実行できた。実行権限は、zip を `--plugin-dir` に渡した場合も残った。`/plugin install` での実行権限は確かめていない（設定を変えるため） |
| 開始時の自動更新 | 古い状態で起動すると、最初の応答で古い3行を出し、続けてスキルを呼び、裏で収集して、新しい3行を出した。最初の3行までは約7秒、更新が終わるまで約23秒 |
| 収集 | 約50件を1ページで読めた。`get_me`、`get_my_tasks`（1回）、保存、表示で、全体は約50秒、費用は約0.24ドル（`haiku` のサブエージェントと、呼び出し元の会話の合計） |
| コネクタが無い時 | `--strict-mcp-config` で Asana を外して起動し、「Asanaが読めなかった」の3行と、コネクタの接続が要るという案内が出た。状態ファイルには `Asana tools not found` が保存された |

収集の約0.24ドルと50秒は、呼び出し元のモデルも含む1回の実測で、ばらつく。
