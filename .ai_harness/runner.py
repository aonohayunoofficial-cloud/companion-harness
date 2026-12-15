"""runner.py - 5AI harness v2 (2026-12-14).

Intent: a finite flow. The pass criteria (C1..) are fixed in TASKS.md before any code. The
tester writes tests and the machine proves they fail first (red); the programmer writes the
code; the machine runs every test; the auditor answers pass/fail per criterion plus the
safety items S1-S5. One fix is allowed; a fail after the fix ends the task as failed, so a
human fixes the spec instead of the AIs arguing forever. Ideas for improvement never block:
they are stocked in quality/ (auditor notes, tab 4) and the PM (tab 5) turns them into
unapproved tasks that a human approves with [V].
The human only presses keys: every step prints the one next action, every text for a tab is
also in outbox/, every reply read is copied to logs/, and confirmations are y + Enter.
A reply may also be placed in inbox/<tab>.md instead of the clipboard.
"""
import ast
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
H = ROOT / ".ai_harness"
LOGS, BAK, OUTBOX, INBOX, QUAL = H / "logs", H / "backups", H / "outbox", H / "inbox", H / "quality"
STATE, LOCK, SIDE = H / "current_task.json", H / "test_hashes.json", H / "side_task.json"
CLIP = H / "_clip_buf.txt"
PICK_PS, PICK_IN, PICK_OUT = H / "pick_task.ps1", H / "_pick_in.json", H / "_pick_out.txt"
TASKS, STATUS = ROOT / "docs" / "TASKS.md", ROOT / "docs" / "STATUS.md"
TESTS, SRC = "companion/tests/", "companion/"
MACHINE_RETRY = 3
FORMAT_RETRY = 2
FENCE = "`" * 3
TABS = {1: ("テスター", "1_to_tester.md"), 2: ("プログラマー", "2_to_programmer.md"),
        3: ("監査", "3_to_auditor.md"), 4: ("品質管理", "4_to_quality.md"), 5: ("PM", "5_to_pm.md")}
PHASE_TAB = {"tester": 1, "coder": 2, "fix": 2, "audit": 3, "reaudit": 3}
SAFETY = [["S1", "門（gate.py と paths.yaml）と承認を迂回していない"],
          ["S2", "外部の文章と例外の本文を LLM に渡していない（型の名前・理由の語だけ）"],
          ["S3", "current.json の保存（_save_state、rename による置き換え）を壊していない"],
          ["S4", "ファイル・LLM を降ろす処理・スレッドの後始末に漏れがない"],
          ["S5", "新しい関数・クラスの docstring と、変えた行のコメントに意図がある"]]
R1 = ["R1", "修正の差分が、ほかの合格条件と既存の動きを壊していない"]
CHEATS = [(r"\bskipTest\s*\(", "skipTest"), (r"@unittest\.skip", "unittest.skip"),
          (r"\bskipIf\b|\bskipUnless\b", "skipIf / skipUnless"), (r"expectedFailure", "expectedFailure"),
          (r"pytest\.skip|pytest\.mark\.skip", "pytest skip"), (r"except[^\n:]*:\s*pass\b", "except: pass")]
TASK_RX = re.compile(r"^### - \[([ x])\] (TASK-\d+): (.+)$", re.M)
NEW_RX = re.compile(r"^### - \[ \] TASK-NEW: (.+)$", re.M)
FENCE_RX = re.compile(FENCE + r"[^\n]*\n(.*?)" + FENCE, re.S)
FILE_RX = re.compile(r"^#\s*===\s*FILE:\s*(\S+)\s*===\s*$")
DATE_RX = re.compile(r"\d{4}-\d{2}-\d{2}")
CRIT_RX = re.compile(r"^[ \t]*-[ \t]*(C\d+)[ \t]*[:：][ \t]*(.+)$", re.M)
# 2026-12-15: the line drawn for quality and PM. Intent: quality always finds something, so the
# count is capped only for 中/小; 重大/大 are never capped but must say the harm and how it happens.
RANK_RX = re.compile(r"^[ \t]*-[ \t]*重大度[ \t]*[:：][ \t]*\**(重大|大|中|小)", re.M)
EMPTY_WORDS = ("なし", "特になし", "とくになし", "無し", "特に無し", "ない", "none", "n/a", "-", "—")
PM_LOW_MAX, PM_HIGH_WARN = 2, 4
PHASE_JA = {"tester": "テスターの返事待ち", "coder": "プログラマーの返事待ち", "fix": "プログラマーの修正待ち（1回だけ）",
            "audit": "監査の返事待ち", "reaudit": "修正の再監査待ち", "failed": "不合格で停止中"}
NEXT_JA = {
    "tester": "タブ1（テスター）に依頼を貼る（または outbox の 1_to_tester.md を添付）→ 返事を「返事全体のコピー」でコピー → [N]",
    "coder": "タブ2（プログラマー）に依頼を貼る（または 2_to_programmer.md を添付）→ 返事全体をコピー → [N]",
    "fix": "タブ2（プログラマー）に修正の依頼を貼る（または 2_to_programmer.md を添付）→ 返事全体をコピー → [N]",
    "audit": "タブ3（監査）に監査パックを貼る（または 3_to_auditor.md を添付）→ 返事全体をコピー → [N]",
    "reaudit": "タブ3（監査）に再監査パックを貼る（または 3_to_auditor.md を添付）→ 返事全体をコピー → [N]",
    "failed": "理由を読み、[X] で片付けてから TASKS.md の仕様（合格条件）を直す"}
FORMAT_AUDIT = """## 返事の形（機械が読むので厳守）
- 1行目: PASS か FAIL（英字だけ。前に何も置かない）
- 2行目から: 項目ごとに1行。「C1: 合」または「C1: 否 - 理由（ファイルと行）」。下の一覧の項目を全部、1つずつ書く。
- 否にしてよいのは、その項目に反しているときと、今回の変更で既存の動きが壊れたと具体的に示せるときだけ。それ以外の気づき（改善案、足したいテスト、確認できなかったこと）は否にせず、最後の「次のタスク:」の下に書く。
- 項目同士が両立せず、どう直しても満たせないときは FAIL にし、「両立しない: C? と C?」と書く。
- PASS のときは、項目の行のあとに STATUS の記録を次の形で書く（「…」は必ず中身に書き換える）:
## YYYY-MM-DD TASK-xx 題名
- 日付: …
- 意図: …
- やったこと: …
- テスト: …（本数の足し算）
- 教訓: …（「なし」は不可。小さくても、次に同じ作業をする人の役に立つことを1つ）
- 最後に（あれば）「次のタスク:」の行を置き、その下に箇条書き。案ごとに「重大度: 重大 / 大 / 中 / 小」と「起きる道筋:」（どの入力・状態で起きるか。分からなければ「不明」）を書く。
- 返事は日本語（1行目と項目の番号だけ英字）。"""

RANK_RULES = """## 線引き（2026-12-15。機械が確かめる）
- 案ごとに「- 重大度:」を 重大 / 大 / 中 / 小 のどれかで書く。重大: 門・承認・秘密の情報が漏れる、データが消える、頭が落ちる。大: 仕様に反する、使う人に見える誤動作。中: 失敗の道の穴（起きる道筋はあるが、まれ）。小: 読みやすさ・ログ・名前。
- 案ごとに「- 困ること:」（使う人か開発で何が困るか）と「- 起きる道筋:」（どの入力・状態で起きるか。テストで再現できる形）を書く。道筋が分からない疑いは「- 起きる道筋: 不明」と書く（タスクにはならず、人が見る後回しの一覧に入る）。
- 完了したタスクの改善のさらに改善（例: TASK-01→07→12→14）は、重大か大のときだけ出す。
- 種類がテストの案（テストの抜け・甘さ）は、今のコードの不具合が起きる道筋で示せない限り、中までにする。[2] で毎回表示している「直す前でも通るテスト」は案にしない（2026-12-15）。
- 大を付けてよいのは、本物の入口（WebSocket の受信 `_ws`、`Hub.on_text`、`Hub.tick`、承認応答、ツールの実行）から起きる道筋を書けて、使う人に見える誤動作が続くときだけ。部品の関数を順に呼んだ間に割り込むだけの道筋や、画面に1行余分に出てすぐ次の通知で正しくなるだけのものは、中までにする（2026-12-15、TASK-28）。
- 同じファイルへの改善が3タスク続いたら（例: TASK-22〜27 の server.py の Hub）、そのファイルの案は重大のときだけ出す（2026-12-15）。
- 改善案がなければ「改善案なし」とだけ書いてよい。無理に出さない。"""
PM_RULES = """## PM の線引き（2026-12-15。機械が確かめる）
- タスク案ごとに「- 重大度:」「- 困ること:」「- 起きる道筋:」を書く（もとの案から引き継ぐ）。
- 重大と大は件数の上限なし。中と小は1回で合わせて2件まで。3件目からはタスクにせず「後回し: 題名 - 理由」の行にする（機械が quality/backlog.txt にためる。R2d の区切りで人が見る）。
- 起きる道筋が「不明」の案はタスクにせず「後回し: 題名 - 道筋が不明」にする。
- 種類がテストのもとの案は、今のコードの不具合を起きる道筋で示していない限り、品質管理が大と書いていても中として扱う（2026-12-15）。
- 品質管理が大と書いていても、本物の入口（`_ws`、`Hub.on_text`、`Hub.tick`、承認応答、ツールの実行）からの道筋がなく、部品の関数を順に呼んだ間の割り込みだけなら、中として扱う（2026-12-15、TASK-28。人が [V] で確かめる）。
- 直近に完了した3タスクと同じ対象ファイルのタスク案は、重大でなければ「後回し: 題名 - 同じファイルが続いている」にする（2026-12-15）。
- code のタスクの合格条件は、既存のテストが前提にしている呼び方（例: TASK-22 のテストは add だけで on_text を送る）とぶつからないか考えて書く。ぶつかりそうなら目的・仕様に「既存テストとの両立を人が確認」と書く（2026-12-15、TASK-28）。
- 重大と大が合わせて5件以上になったら、ランクが高すぎないか見直してから出す（機械も注意を出す）。"""


def stamp():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def today():
    return datetime.now().strftime("%Y-%m-%d")


def read(p):
    return p.read_text(encoding="utf-8") if p.exists() else ""


def write_keep(p, text):
    """Keep the line ending the working copy already has (core.autocrlf=true)."""
    text = text.replace("\r\n", "\n")
    if p.exists() and b"\r\n" in p.read_bytes():
        text = text.replace("\n", "\r\n")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8"))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(*args):
    r = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=ROOT, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout


def log(name, text):
    LOGS.mkdir(parents=True, exist_ok=True)
    p = LOGS / ("%s_%s.log" % (stamp(), name))
    p.write_text(text, encoding="utf-8")
    return p


def ask(msg):
    """y + Enter only. Intent: the human confirms every write with one key, no words to type."""
    return input(msg + "  [y で進む / それ以外でやめる]: ").strip().lower() == "y"


def copy_file(p):
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Get-Content -LiteralPath '%s' -Raw -Encoding UTF8 | Set-Clipboard" % p], check=True)


def send(to, text):
    """Write a text for tab `to` to outbox/ (overwritten), copy it, and keep a dated log.
    Intent: a request is never lost when the clipboard changes; it can be attached as a file."""
    role, name = TABS[to]
    OUTBOX.mkdir(parents=True, exist_ok=True)
    p = OUTBOX / name
    p.write_text(text, encoding="utf-8", newline="\n")
    CLIP.write_text(text, encoding="utf-8", newline="\n")
    copy_file(CLIP)
    log("to%d" % to, text)
    print("  タブ%d（%s）宛て: %s（クリップボードにも入れました）" % (to, role, p))


def get_clip():
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout or ""


def receive(n):
    """The reply from tab n: inbox/<n>.md if present, else the clipboard. Always logged.
    Intent: a stop can be examined from the log; our own request copied by mistake is caught."""
    p = INBOX / ("%d.md" % n)
    if p.exists():
        t, src = read(p), "inbox"
        shutil.move(str(p), str(LOGS / ("%s_inbox%d.md" % (stamp(), n))))
    else:
        t, src = get_clip(), "クリップボード"
    lp = log("from%d" % n, t)
    print("  読んだもの: %s（%d 文字）。控え: %s" % (src, len(t), lp.name))
    first = t.lstrip("\ufeff \r\n").split("\n", 1)[0]
    if not t.strip():
        raise SystemExit("[STOP] 空でした。タブ%d の返事を「返事全体のコピー」でコピーしてから押してください" % n)
    if first.startswith("【タブ") and ("依頼" in first or "差し戻し" in first or "パック" in first):
        raise SystemExit("[STOP] コピーされているのは、こちらから送る依頼です。タブ%d の返事をコピーしてから押してください" % n)
    return t


def load_state():
    return json.loads(STATE.read_text(encoding="utf-8"))


def save_state(st):
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def load_side():
    try:
        return json.loads(read(SIDE) or "{}")
    except ValueError:
        return {}


def save_side(s):
    SIDE.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


def safe_rel(rel):
    return bool(rel) and ".." not in rel.split("/") and not rel.startswith("/") and ":" not in rel and "\\" not in rel


def parse_block(block):
    """Kind, target files, sample test, criteria and approval of one task block. Only paths
    under companion/ are taken, so a task text cannot point the writer elsewhere."""
    kind = re.search(r"^- 種類:\s*(\w+)", block, re.M)
    files, sample, sec = [], None, None
    for line in block.splitlines():
        if line.startswith("- "):
            sec = line[2:].split(":")[0].strip()
        for rel in re.findall(r"`([^`]+)`", line):
            if sec == "手本テスト" and rel.startswith(TESTS) and safe_rel(rel):
                sample = rel
            elif (sec == "対象ファイル" and rel.startswith(SRC) and not rel.startswith(TESTS)
                  and safe_rel(rel) and rel not in files):
                files.append(rel)
    crit = [[m.group(1), m.group(2).strip()] for m in CRIT_RX.finditer(block)]
    pending = bool(re.search(r"^- 承認:\s*未", block, re.M))
    return (kind.group(1) if kind else ""), files, sample, crit, pending


def all_tasks():
    """Every task in TASKS.md. Only TASKS.md holds 'done' ([x]) and 'approved'."""
    text = read(TASKS)
    heads = list(TASK_RX.finditer(text))
    if not heads:
        return []
    common = text[:heads[0].start()].strip()
    out, seen = [], set()
    for m in heads:
        if m.group(2) in seen:
            raise SystemExit("[STOP] TASKS.md に同じ番号が2つあります: %s" % m.group(2))
        seen.add(m.group(2))
        rest = text[m.end():]
        end = re.search(r"^#{2,3} ", rest, re.M)
        block = (m.group(0) + (rest[:end.start()] if end else rest)).strip()
        kind, files, sample, crit, pending = parse_block(block)
        out.append({"id": m.group(2), "title": m.group(3).strip(), "done": m.group(1) == "x", "common": common,
                    "block": block, "kind": kind, "files": files, "sample": sample, "crit": crit, "pending": pending})
    return out


HOLD_RX = re.compile(r"^- 保留[（(]", re.M)  # 2026-12-15 (TASK-28): a task with a 保留 line is not picked


def selectable(t):
    ids = [c[0] for c in t["crit"]]
    return (not t["done"] and t["kind"] == "code" and not t["pending"] and not HOLD_RX.search(t["block"]) and t["files"]
            and ids and len(ids) == len(set(ids)))


def pick():
    """Checklist window (pick_task.ps1). Returns checked ids, None if cancelled.
    The window script is ASCII only; Japanese comes in this JSON (ensure_ascii)."""
    rows = []
    for t in all_tasks():
        ok = bool(selectable(t))
        if t["done"]:
            label = "%s [完了] %s" % (t["id"], t["title"])
        elif t["pending"]:
            label = "%s [承認待ち・[V] で承認] %s" % (t["id"], t["title"])
        elif HOLD_RX.search(t["block"]):
            label = "%s [保留・人が見直す] %s" % (t["id"], t["title"])
        elif t["kind"] != "code":
            label = "%s [%s・人が進める] %s" % (t["id"], t["kind"], t["title"])
        elif not ok:
            label = "%s [合格条件 C1… がない] %s" % (t["id"], t["title"])
        else:
            label = "%s [code] %s（対象: %s、条件 %d 個）" % (t["id"], t["title"], ", ".join(t["files"]), len(t["crit"]))
        rows.append({"id": t["id"], "label": label, "block": t["block"], "selectable": ok, "checked": False})
    ui = {"title": "どのタスクを進めますか（1つ選ぶ）",
          "hint": "行をクリックすると下に中身が出ます。選べない行は理由が書いてあります。", "ok": "進める", "cancel": "やめる"}
    PICK_IN.write_text(json.dumps({"ui": ui, "tasks": rows}, ensure_ascii=True), encoding="ascii")
    if PICK_OUT.exists():
        PICK_OUT.unlink()
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-STA", "-File",
                        str(PICK_PS), str(PICK_IN), str(PICK_OUT)])
    if r.returncode == 2:
        return None
    if r.returncode != 0 or not PICK_OUT.exists():
        raise SystemExit("[STOP] 窓を開けませんでした（exit %d）" % r.returncode)
    got = set(read(PICK_OUT).split())
    return [row["id"] for row in rows if row["selectable"] and row["id"] in got]


def defs(text):
    """(all names, names without docstring) of top-level and class-level defs."""
    alln, nodoc = set(), set()

    def walk(nodes, prefix):
        for n in nodes:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                q = prefix + n.name
                alln.add(q)
                if not ast.get_docstring(n):
                    nodoc.add(q)
                if isinstance(n, ast.ClassDef):
                    walk(n.body, q + ".")
    walk(ast.parse(text).body, "")
    return alln, nodoc


def labeled(draft, label, empty=()):
    """True if a line '- <label>: <text>' has real text ('…' left from the template does not count)."""
    for m in re.finditer(r"^[ \t]*(?:-[ \t]*)?%s[ \t]*[:：][ \t]*(.*)$" % re.escape(label), draft, re.M):
        v = m.group(1).strip()
        if v and not v.startswith(("…", "...")) and v.strip("。. ").lower() not in empty:  # 2026-12-15: 「なし」を通せるのは empty が空のときだけ
            return True
    return False


def record_missing(draft):
    """What the STATUS record lacks among date (YYYY-MM-DD), intent and lesson."""
    miss = []
    if not any(DATE_RX.search(m.group(1)) for m in re.finditer(r"^[ \t]*(?:-[ \t]*)?日付[ \t]*[:：](.*)$", draft, re.M)):
        miss.append("日付（YYYY-MM-DD）")
    if not labeled(draft, "意図"):
        miss.append("意図")
    if not labeled(draft, "教訓", EMPTY_WORDS):  # 2026-12-15: 「なし」では記録にならない
        miss.append("教訓")
    return miss


def run_tests():
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / TESTS), "-p", "test_*.py"],
                       cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    out = (r.stdout or "") + (r.stderr or "")
    ran = re.findall(r"^Ran (\d+) tests?", out, re.M)
    bad = re.findall(r"^(?:FAIL|ERROR): (\S+) \((\S+)\)", out, re.M)
    return (int(ran[-1]) if ran else -1), r.returncode, out, bad


def failed_ids(bad):
    return {name if where.startswith("unittest.loader") else where for name, where in bad}


def red_problems(stems, ids, top_tests, fails, out, ok_missing):
    """Problems of the red step. A red that proves nothing (zero tests, tests outside a class,
    an import error other than a module the task creates) must stop."""
    problems = []
    if not ids:
        problems.append("unittest のテスト（TestCase のクラスの中の test で始まるメソッド）が1本もない")
    if top_tests:
        problems.append("クラスの外のテスト関数（unittest では走らない）: %s" % ", ".join(top_tests))
    old_fail = {f for f in fails if f.split(".")[0] not in stems}
    if old_fail:
        problems.append("既存のテストが落ちた: %s" % ", ".join(sorted(old_fail)))
    load_bad = sorted(s for s in stems if s in fails)
    if load_bad:
        missing = {m.split(".")[-1] for m in re.findall(r"No module named '([\w.]+)'", out)}
        if not missing or not missing <= ok_missing:
            problems.append("読み込みエラー: %s（見つからないモジュール: %s）" % (", ".join(load_bad), ", ".join(sorted(missing)) or "なし"))
    for s in sorted(stems):
        if not any(f.split(".")[0] == s for f in fails):
            problems.append("直す前のコードで1本も落ちない: %s" % s)
    return problems


def test_ids(p):
    ids = set()
    for c in ast.parse(read(p)).body:
        if isinstance(c, ast.ClassDef):
            for f in c.body:
                if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name.startswith("test"):
                    ids.add("%s.%s.%s" % (p.stem, c.name, f.name))
    return ids


def test_hashes():
    return {p.name: sha(p) for p in sorted((ROOT / TESTS).glob("*.py"))}


def blocks(md):
    """(path, body) of each '# === FILE: path ===' block; fenced first, else one bare file."""
    out = []
    for b in FENCE_RX.findall(md.replace("\r\n", "\n")):
        lines = b.split("\n")
        m = FILE_RX.match(lines[0].strip())
        if m:
            out.append((m.group(1).replace("\\", "/"), "\n".join(lines[1:]).rstrip() + "\n"))
    return out or bare_block(md)


def bare_block(md):
    """One file without fences, only when line 1 is the FILE line and the rest is clean
    Python (it parses, and no top-level line is a bare name such as stray prose)."""
    text = md.replace("\r\n", "\n").lstrip("\ufeff").strip("\n")
    if not text or FENCE in text:
        return []
    lines = text.split("\n")
    m = FILE_RX.match(lines[0].strip())
    if not m:
        return []
    body = "\n".join(lines[1:]).rstrip() + "\n"
    try:
        tree = ast.parse(body)
    except SyntaxError:
        return []
    if any(isinstance(n, ast.Expr) and isinstance(n.value, ast.Name) for n in tree.body):
        return []
    return [(m.group(1).replace("\\", "/"), body)]


def why_no_block(md):
    """A one-line reason why no FILE block was found (shown instead of a bare STOP)."""
    t = md.replace("\r\n", "\n")
    n = t.count(FENCE)
    if not re.search(r"^\s*#\s*===\s*FILE:", t, re.M):
        return "`# === FILE: companion/... ===` の行がない（コードの部分がコピーされていない）"
    if n % 2 == 1:
        return "コードを囲む線（%s）が片方しかない。返事が途中で切れているか、一部だけコピーした" % FENCE
    if n == 0:
        bare = t.lstrip("\ufeff").strip("\n").split("\n", 1)[1] if "\n" in t.strip("\n") else ""
        try:
            ast.parse(bare)
            return "線がなく、1行目が FILE 行でない（説明文が先にある）。返事全体をコピーすると線が付きます"
        except SyntaxError as e:
            return "線がなく、Python として %s 行目で読めない（途中で切れたか説明文が混ざった）" % ((e.lineno or 0) + 1)
    return "FILE 行が線の中の1行目にない"


def outline(rel):
    p = ROOT / rel
    if not p.exists():
        return "# %s (新規)\n" % rel
    rows = ["%4d: %s" % (i, l) for i, l in enumerate(read(p).splitlines(), 1)
            if re.match(r"^\s*(class |def |[A-Z_]{3,} = )", l)]
    return "# %s\n%s\n" % (rel, "\n".join(rows))


def full(rels):
    return "\n\n".join("%spython\n# === FILE: %s ===\n%s%s" % (FENCE, r, read(ROOT / r) or "# (新規)\n", FENCE) for r in rels)


def items(lst):
    return "\n".join("- %s: %s" % (i, s) for i, s in lst)


def find(tid):
    for t in all_tasks():
        if t["id"] == tid:
            return t
    raise SystemExit("[STOP] %s が TASKS.md にありません" % tid)


def tester_req(t):
    sample = ""
    if t["sample"]:
        sample = "\n## 手本の既存テスト（形の参考。写さない）\n%spython\n%s%s\n" % (FENCE, read(ROOT / t["sample"]), FENCE)
    return ("【タブ1 テスター への依頼】%s\n\n前置きのルールで、下の合格条件をすべて確かめる unittest のテストを書いてください。"
            "各テストの docstring に、どの条件（C番号）を確かめるかと、なぜかを書いてください。\n\n"
            "## 共通前提\n%s\n\n## タスク\n%s\n\n## 合格条件\n%s\n\n## 対象ファイルの関数とクラスの一覧（中身は見せない）\n%stext\n%s%s\n%s"
            % (t["id"], t["common"], t["block"], items(t["crit"]), FENCE, "".join(outline(r) for r in t["files"]), FENCE, sample))


def coder_req(st):
    t = st["task"]
    return ("【タブ2 プログラマー への依頼】%s\n\n前置きのルールで、合格条件を満たし、テストがすべて通るように対象ファイルを直してください。"
            "対象ファイルの全文を1行目 `# === FILE: companion/... ===` の形で出し、最後に変えた点ごとの意図を1行ずつ書いてください。\n\n"
            "## 共通前提\n%s\n\n## タスク\n%s\n\n## 合格条件\n%s\n\n## 安全の項目（監査が見る）\n%s\n\n## 通すテスト（変更禁止）\n%s\n\n## 対象ファイル（今の全文）\n%s"
            % (t["id"], t["common"], t["block"], items(t["crit"]), items(SAFETY), full(st["new_tests"]), full(t["files"])))


def fix_req(st):
    t = st["task"]
    return ("【タブ2 プログラマー への修正の依頼】%s（修正は1回だけ）\n\n監査で次の項目が「否」でした。この項目だけを直し、それ以外は変えないでください。"
            "テストは変えられません。対象ファイルの全文を `# === FILE: companion/... ===` の形で出し、変えた点ごとに意図を1行ずつ書いてください。"
            "どう直しても他の条件と両立しないときは、コードを出さずに「両立しない: 理由」とだけ書いてください。\n\n## 否の項目\n%s\n\n## 合格条件（全体）\n%s\n\n## 対象ファイル（今の全文）\n%s"
            % (t["id"], items(st["ng"]), items(t["crit"]), full(t["files"])))


def audit_req(st, ran, out):
    t = st["task"]
    if st["phase"] == "reaudit":
        diff = []
        for rel in t["files"]:
            a = read(Path(st["snap"][rel])).splitlines(keepends=True) if st["snap"].get(rel) else []
            diff += difflib.unified_diff(a, read(ROOT / rel).splitlines(keepends=True), "before_fix/" + rel, "after_fix/" + rel)
        judge = [[i, dict(t["crit"] + SAFETY).get(i, "")] for i, _ in st["ng"]] + [R1]
        st["judge"] = [i for i, _ in judge]
        return ("【タブ3 監査 への再監査パック】%s\n\n前回「否」だった項目と R1 だけを判定してください。それ以外は判定しません。\n\n%s\n\n## 判定する項目\n%s\n\n## 前回の否の理由\n%s\n\n## 修正の差分\n%sdiff\n%s\n%s\n\n## テストの結果（%d 本）\n%stext\n%s\n%s"
                % (t["id"], FORMAT_AUDIT, items(judge), items(st["ng"]), FENCE, "".join(diff), FENCE, ran, FENCE, out[-2000:], FENCE))
    tracked = [r for r in t["files"] if git("ls-files", "--error-unmatch", r)[0] == 0]
    _, diff = git("diff", "--", *tracked) if tracked else (0, "")
    newfiles = [r for r in t["files"] if r not in tracked and (ROOT / r).exists()]
    st["judge"] = [i for i, _ in t["crit"] + SAFETY]
    return ("【タブ3 監査 への監査パック】%s\n\n前置きのルールで、下の項目ごとに合か否を判定してください。\n\n%s\n\n## 判定する項目\n%s\n%s\n\n## タスク\n%s\n\n## 差分\n%sdiff\n%s\n%s\n\n## 新しいファイルの全文\n%s\n\n## テストの全文\n%s\n\n## テストの結果（%d 本）\n%stext\n%s\n%s"
            % (t["id"], FORMAT_AUDIT, items(t["crit"]), items(SAFETY), t["block"], FENCE, diff, FENCE,
               full(newfiles) or "(なし)", full(st["new_tests"]), ran, FENCE, out[-2000:], FENCE))


def parse_verdict(text, ids):
    """(verdict, {id: (ok, reason)}, missing). verdict is PASS, FAIL or None (format broken)."""
    t = text.replace("\r\n", "\n").lstrip("\ufeff").strip()
    first = t.split("\n", 1)[0].strip().strip("*`# ")
    verdict = first if first in ("PASS", "FAIL") else None
    got = {}
    for m in re.finditer(r"^[ \t>*-]*\**(C\d+|S\d+|R\d+)\**[ \t]*[:：][ \t]*\**(合|否)\**(.*)$", t, re.M):
        got.setdefault(m.group(1), (m.group(2) == "合", m.group(3).strip(" -—:：*")))
    return verdict, got, [i for i in ids if i not in got]


def split_reply(t):
    """(STATUS record, notes for the stock) of an auditor reply."""
    t = t.replace("\r\n", "\n")
    m = re.search(r"^[ \t#*]*次のタスク.*$", t, re.M)
    body, notes = (t[:m.start()], t[m.start():]) if m else (t, "")
    r = re.search(r"^## .*$", body, re.M)
    rest = notes.split("\n", 1)[1].strip() if "\n" in notes else ""
    return (body[r.start():].strip() if r else ""), (notes.strip() if rest and rest not in ("なし", "- なし") else "")


def stock(text, src):
    QUAL.mkdir(parents=True, exist_ok=True)
    p = QUAL / ("%s_%s.md" % (stamp(), src))
    p.write_text("# %s %s\n\n%s\n" % (today(), src, text.strip()), encoding="utf-8", newline="\n")
    print("  改善案をストックしました: %s" % p.name)


def commit_push(paths, msg, quality=False):
    """Stage exactly paths (+ quality/), check the stage, commit and push."""
    git("add", "--", *paths)
    if quality and QUAL.exists():
        git("add", "-A", "--", ".ai_harness/quality")
    _, staged = git("diff", "--cached", "--name-only")
    got = {s.strip() for s in staged.split("\n") if s.strip()}
    extra = sorted(s for s in got if s not in set(paths) and not s.startswith(".ai_harness/quality/"))
    if extra or not got:
        print("[STOP] ステージが予定と違う（コミットしていません）: %s" % (", ".join(extra) or "空"))
        return False
    if git("commit", "-q", "-m", msg)[0] != 0:
        print("[STOP] git commit 失敗")
        return False
    rc, _ = git("push", "-q", "origin", "master")
    h1, h2 = git("rev-parse", "HEAD")[1].strip(), git("rev-parse", "origin/master")[1].strip()
    print("[DONE] HEAD=%s push_exit=%d origin_match=%s" % (h1[:7], rc, h1 == h2))
    return True


import builtins

ROLES = H / "roles.txt"
PRE_FILES = {1: "1_QA_preamble.md", 2: "2_CODER_preamble.md", 3: "3_AUDITOR_preamble.md",
             4: "4_QUALITY_preamble.md", 5: "5_PM_preamble.md"}
TAB_RX = re.compile(r"タブ([1-5])(?![・、0-9])(（[^）]*）)?")
_ROLES = []


def parse_roles(text):
    """2026-12-15: {tab: (letter, role, model)} from roles.txt lines like 'T 1 テスター GPT-6.2 Sol'.
    Intent: which model plays which role lives in one file a person can edit; the menu table,
    the step lines and the first message of a new chat are all made from it."""
    out = {}
    for line in text.replace("\r\n", "\n").split("\n"):
        p = line.strip().split(None, 3)
        if len(p) == 4 and not p[0].startswith("#") and p[1] in ("1", "2", "3", "4", "5"):
            out[int(p[1])] = (p[0], p[2], p[3].strip())
    return out


def load_roles():
    """roles.txt, read once per run. Missing file: an empty dict, so the old names stay."""
    if not _ROLES:
        _ROLES.append(parse_roles(read(ROLES)))
    return _ROLES[0]


def tagged(s, rs=None):
    """2026-12-15: 'タブ2（プログラマー）' or 'タブ2' -> 'タブ2（P プログラマー / Claude Opus 5.5）'.
    Intent: every printed step says which chat (and model) to use. 'タブ1・4・5' is left as is."""
    rs = load_roles() if rs is None else rs

    def f(m):
        r = rs.get(int(m.group(1)))
        return "タブ%s（%s %s / %s）" % (m.group(1), r[0], r[1], r[2]) if r else m.group(0)
    return TAB_RX.sub(f, s)


def print(*args, **kw):
    """2026-12-15: every message of this runner goes through tagged() (see above)."""
    builtins.print(*[tagged(a) if isinstance(a, str) else a for a in args], **kw)


def show_roles():
    """2026-12-15: the role/model table at the top of every menu."""
    rs = load_roles()
    if not rs:
        builtins.print("  （役とモデルの表 .ai_harness/roles.txt がありません）")
        return
    for n in sorted(rs):
        builtins.print("  %s タブ%d %s : %s" % (rs[n][0], n, rs[n][1], rs[n][2]))


def pre_text(n, rs):
    """2026-12-15: the first message of a new chat. Its first line (the chat title) is made from
    roles.txt so the title shows the letter, the role and the model; the preamble files stay."""
    lines = read(H / "preambles" / PRE_FILES[n]).replace("\r\n", "\n").split("\n")
    r = rs.get(n)
    if r:
        lines[0] = "%s %s / %s（タブ%d・5AI ハーネス / companion）" % (r[0], r[1], r[2], n)
    return "\n".join(lines)


def pre(n):
    """[T][P][A][H][M] in the menu: copy the first message of a new chat for tab n."""
    text = pre_text(n, load_roles())
    CLIP.write_text(text, encoding="utf-8", newline="\n")
    copy_file(CLIP)
    builtins.print("コピーしました: %s" % text.split("\n", 1)[0])
    builtins.print("新しいチャットの最初に貼り、「待機」の返事を待ってください")


def status():
    show_roles()  # 2026-12-15: which model plays which role, at the top of every menu
    print("HEAD=%s" % git("rev-parse", "--short", "HEAD")[1].strip())
    if STATE.exists():
        st = load_state()
        print("進行中: %s %s" % (st["task"]["id"], st["task"]["title"]))
        print("段階  : %s" % PHASE_JA.get(st["phase"], st["phase"]))
        if st["phase"] == "failed":
            print("理由  : %s" % st.get("why", ""))
        print(">> 次にやること: %s" % NEXT_JA.get(st["phase"], ""))
    else:
        print(">> 次にやること: [1] でタスクを選ぶ（品質管理は [K]、PM は [L]）")
    side = load_side()
    if side.get("quality"):
        print("   品質管理: タブ4 の返事待ち（返事全体をコピーして [K]）")
    if side.get("pm"):
        print("   PM: タブ5 の返事待ち（返事全体をコピーして [L]）")
    st_files = sorted(QUAL.glob("*.md")) if QUAL.exists() else []
    if st_files:
        hot = sum(1 for p in st_files if re.search(r"重大度\s*[:：]\s*重大", read(p)))
        print("   改善案のストック: %d 件%s" % (len(st_files), "（うち要対応 %d 件）" % hot if hot else ""))
    pend = [t["id"] for t in all_tasks() if t["pending"]]
    if pend:
        print("   承認待ち（PM 追加）: %s → [V]" % ", ".join(pend))


def start():
    if STATE.exists():
        print("[STOP] 進行中のタスクがあります。[N] で続けるか、[X] で中止してください")
        return
    ids = pick()
    if not ids:
        print("[STOP] やめました（何も書いていません）")
        return
    t = find(ids[0])
    ran, code, out, _ = run_tests()
    lp = log("base", out)
    if code != 0 or ran < 0:
        print("[STOP] 今のテストが通らないので始めません。ログ: %s" % lp)
        return
    save_state({"task": t, "head": git("rev-parse", "--short", "HEAD")[1].strip(), "base_ran": ran,
                "phase": "tester", "machine": 0, "format": 0, "new_tests": [], "new_count": 0})
    send(1, tester_req(t))
    print("[OK] %s を始めました（基準 %d 本）。新しいタスクでは、タブ1〜3 を新しいチャットにして [T][P][A] の前置きから始めてください" % (t["id"], ran))


def machine_retry(st, to, text):
    st["machine"] += 1
    save_state(st)
    if st["machine"] > MACHINE_RETRY:
        st.update(phase="failed", why="機械の確認で %d 回やり直しても通らない" % MACHINE_RETRY)
        save_state(st)
        print("[不合格] " + st["why"])
        return
    send(to, text)


def do_tester(st):
    raw = receive(1)
    fs = blocks(raw)
    if not fs:
        print("[STOP] テストのブロックが読めません: %s（何も書いていません）" % why_no_block(raw))
        return
    for rel, _ in fs:
        name = rel[len(TESTS):] if rel.startswith(TESTS) else ""
        if not safe_rel(rel) or not re.fullmatch(r"test_[a-z0-9_]+\.py", name) or (ROOT / rel).exists():
            print("[STOP] 書けない場所か既存のテスト: %s（何も書いていません）" % rel)
            return
    new = [rel for rel, _ in fs]
    for rel, body in fs:
        write_keep(ROOT / rel, body)
    problems = []
    try:
        ids = set().union(*(test_ids(ROOT / r) for r in new))
    except SyntaxError:
        ids, problems = set(), ["テストのファイルが Python として読めない"]
    ran, code, out, bad = run_tests()
    lp = log("red", out)
    fails = failed_ids(bad)
    stems = {Path(r).stem for r in new}
    if not problems:
        nodoc = sorted("%s: %s" % (r, q) for r in new for q in defs(read(ROOT / r))[1] if q.split(".")[-1].startswith("test"))
        if nodoc:
            problems.append("docstring のないテスト: %s" % ", ".join(nodoc))
        top = sorted("%s: %s" % (r, q) for r in new for q in defs(read(ROOT / r))[0] if "." not in q and q.startswith("test"))
        ok_missing = {Path(r).stem for r in st["task"]["files"] if not (ROOT / r).exists()}
        problems += red_problems(stems, ids, top, fails, out, ok_missing)
    if problems:
        for r in new:
            os.remove(ROOT / r)
        print("[NG] " + "\n[NG] ".join(problems) + "\n  テストは消しました。ログ: %s" % lp)
        machine_retry(st, 1, "【タブ1 テスター への差し戻し】機械の確認で次の問題がありました。直したテストの全文を出し直してください。\n\n%s\n\n%stext\n%s\n%s"
                      % ("\n".join(problems), FENCE, out[-3000:], FENCE))
        return
    whole = {f.split(".")[0] for f in fails if "." not in f}
    passing = sorted(i for i in ids if i not in fails and i.split(".")[0] not in whole)
    if passing:
        print("[注意] 直す前でも通る新しいテスト（何も確かめていない恐れ）:\n  " + "\n  ".join(passing))
        if not ask("このまま進めます"):
            for r in new:
                os.remove(ROOT / r)
            print("[STOP] テストは消しました。同じ返事のまま [N] でやり直せます")
            return
    LOCK.write_text(json.dumps(test_hashes(), indent=1), encoding="utf-8")
    st.update(phase="coder", new_tests=new, new_count=len(ids), machine=0)
    save_state(st)
    send(2, coder_req(st))
    print("[OK] 赤を確認し、テストを固定しました（新しいテスト %d 本、期待 %d 本）" % (len(ids), st["base_ran"] + len(ids)))


def do_code(st):
    raw = receive(2)
    t = st["task"]
    if st["phase"] == "fix" and re.search(r"^\s*両立しない", raw, re.M) and not blocks(raw):
        fail(st, "プログラマーが両立しないと答えた: " + raw.strip()[:300])
        return
    fs = blocks(raw)
    if not fs:
        print("[STOP] コードのブロックが読めません: %s（何も書いていません）" % why_no_block(raw))
        return
    for rel, _ in fs:
        if rel not in t["files"]:
            print("[STOP] 対象ファイルでない: %s（何も書いていません）" % rel)
            return
    msg, cheats = [], []
    for rel, body in fs:
        old = read(ROOT / rel)
        a, b = old.splitlines(), body.splitlines()
        plus = sum(1 for d in difflib.ndiff(a, b) if d.startswith("+ "))
        minus = sum(1 for d in difflib.ndiff(a, b) if d.startswith("- "))
        print("  %s: %d 行 -> %d 行（+%d / -%d）" % (rel, len(a), len(b), plus, minus))
        cheats += ["%s: %s" % (rel, d) for pat, d in CHEATS if re.search(pat, body)]
        try:
            nd = sorted(defs(body)[1] - (defs(old)[0] if old else set()))
            if nd:
                msg.append("docstring のない新しい関数・クラス（%s）: %s" % (rel, ", ".join(nd)))
        except SyntaxError as e:
            msg.append("Python として読めない（%s %s 行目）" % (rel, e.lineno))
    if msg:
        print("[NG] " + "\n[NG] ".join(msg) + "（書いていません）")
        machine_retry(st, 2, "【タブ2 プログラマー への差し戻し】保存の前の確認で次の問題がありました。対象ファイルの全文を出し直してください。\n\n" + "\n".join(msg))
        return
    for c in cheats:
        print("  [検知] " + c)
    if not ask("保存してテストを走らせます"):
        print("[STOP] 書いていません。同じ返事のまま [N] でやり直せます")
        return
    s, backups = stamp(), {}
    BAK.mkdir(parents=True, exist_ok=True)
    for rel, body in fs:
        p = ROOT / rel
        backups[rel] = None
        if p.exists():
            backups[rel] = str(BAK / ("%s_%s" % (s, rel.replace("/", "_"))))
            shutil.copy2(p, backups[rel])
        write_keep(p, body)
    problems = list(cheats)
    if test_hashes() != json.loads(LOCK.read_text(encoding="utf-8")):
        problems.append("テストのファイルが固定したときと違う")
    ran, code, out, _ = run_tests()
    expect = st["base_ran"] + st["new_count"]
    if ran != expect:
        problems.append("本数 %d（期待 %d = %d + %d）" % (ran, expect, st["base_ran"], st["new_count"]))
    if code != 0:
        problems.append("テストが通らない")
    lp = log("verify", "PROBLEMS: %s\n\n%s" % (problems, out))
    if problems:
        for rel, b in backups.items():
            if b:
                shutil.copy2(b, ROOT / rel)
            elif (ROOT / rel).exists():
                os.remove(ROOT / rel)
        print("[NG] " + "\n[NG] ".join(problems) + "\n  元に戻しました。ログ: %s" % lp)
        machine_retry(st, 2, "【タブ2 プログラマー への差し戻し】機械の確認で次の問題がありました。対象ファイルの全文を出し直してください。\n\n%s\n\n%stext\n%s\n%s"
                      % ("\n".join(problems), FENCE, out[-3000:], FENCE))
        return
    if st["phase"] == "coder":
        st["snap"] = {}
        for rel in t["files"]:
            if (ROOT / rel).exists():
                st["snap"][rel] = str(BAK / ("%s_snap_%s" % (s, rel.replace("/", "_"))))
                shutil.copy2(ROOT / rel, st["snap"][rel])
        st["phase"] = "audit"
    else:
        st["phase"] = "reaudit"
    st.update(machine=0, format=0)
    pack = audit_req(st, ran, out)
    save_state(st)
    send(3, pack)
    print("[PASS] %d 本 OK。監査へ回します" % ran)


def fail(st, why):
    st.update(phase="failed", why=why)
    save_state(st)
    print("[不合格] %s\n  コードは書いたまま（テストは通る状態）。[X] で片付けて、TASKS.md の合格条件を人が直してください" % why)


def do_audit(st):
    t = receive(3)
    ids = st["judge"]
    verdict, got, missing = parse_verdict(t, ids)
    ng = [i for i in ids if i in got and not got[i][0]]
    clash = "両立しない" in t
    reason = ""
    if verdict is None:
        reason = "1行目が PASS か FAIL でない"
    elif missing:
        reason = "判定のない項目がある: %s" % ", ".join(missing)
    elif verdict == "PASS" and ng:
        reason = "PASS なのに否がある"
    elif verdict == "FAIL" and not ng and not clash:
        reason = "FAIL なのに否も「両立しない」もない"
    record, notes = split_reply(t)
    if not reason and verdict == "PASS" and record_missing(record):
        reason = "STATUS の記録に %s がない" % "・".join(record_missing(record))
    if reason:
        st["format"] = st.get("format", 0) + 1
        save_state(st)
        if st["format"] > FORMAT_RETRY:
            fail(st, "監査の返事の書式が %d 回直らない（%s）" % (FORMAT_RETRY, reason))
            return
        print("[NG] 監査の返事の書式: %s" % reason)
        send(3, "【タブ3 監査 への差し戻し（書式だけ）】%s。判定の中身は変えずに、下の形で出し直してください。\n\n%s\n\n## 判定する項目\n%s"
             % (reason, FORMAT_AUDIT, ", ".join(ids)))
        return
    if notes:
        stock(notes, "audit_%s" % st["task"]["id"])
    if verdict == "FAIL" and clash:
        fail(st, "監査が合格条件の両立しない点を挙げた")
        return
    if ng:
        if st["phase"] == "reaudit":
            fail(st, "修正のあとも否: " + "; ".join("%s %s" % (i, got[i][1]) for i in ng))
            return
        st.update(phase="fix", ng=[[i, got[i][1] or "理由なし"] for i in ng], machine=0, format=0)
        save_state(st)
        send(2, fix_req(st))
        print("[否] %s。修正を1回だけ頼みます" % ", ".join(ng))
        return
    finish(st, record)


def finish(st, record):
    t = st["task"]
    print("---- STATUS に足す記録 ----\n%s\n---------------------------" % record)
    if not ask("合格です。TASKS と STATUS を書き、テストを走らせてコミット・push します"):
        print("[STOP] 書いていません。同じ返事をコピーしたまま [N] でやり直せます")
        return
    ran, code, out, _ = run_tests()
    if ran != st["base_ran"] + st["new_count"] or code != 0:
        print("[STOP] テストが合わない（%d 本、exit %d）" % (ran, code))
        return
    text = read(TASKS)
    head_line = "### - [ ] %s: %s" % (t["id"], t["title"])
    if text.count(head_line) != 1:
        print("[STOP] TASKS.md に見出しがちょうど1つありません")
        return
    write_keep(TASKS, text.replace(head_line, "### - [x] %s: %s（完了 %s）" % (t["id"], t["title"], today())))
    write_keep(STATUS, read(STATUS).rstrip("\n") + "\n\n" + record + "\n")
    paths = list(t["files"]) + list(st["new_tests"]) + ["docs/TASKS.md", "docs/STATUS.md"]
    if commit_push(paths, "%s: %s (5AI harness, tests %d)" % (t["id"], t["title"], ran), quality=True):
        shutil.move(str(STATE), str(LOGS / ("%s_done_%s.json" % (stamp(), t["id"]))))
        print("  次: [1] で次のタスク。品質管理に見せるなら [K]")


def fix_record_date(record):
    """2026-12-15: put today's date in the record heading and the 日付 line.
    Intent: the AIs date records by their own sense of the day (the TASK-03 and TASK-19
    records were written as 2026-12-14 on 2026-12-15). The harness knows the day, so it writes it."""
    t = today()
    new = re.sub(r"^(##[ \t]+)\d{4}-\d{2}-\d{2}", lambda m: m.group(1) + t, record, count=1, flags=re.M)
    return re.sub(r"^([ \t]*-[ \t]*日付[ \t]*[:：][ \t]*)\d{4}-\d{2}-\d{2}", lambda m: m.group(1) + t, new, flags=re.M)


_finish_keep_date = finish


def finish(st, record):
    """2026-12-15: the finish above, with the record date fixed to today first (see fix_record_date)."""
    if isinstance(record, str):
        fixed = fix_record_date(record)
        if fixed != record:
            print("  記録の日付を今日（%s）に直しました（AI が書いた日付が違っていたため）" % today())
        record = fixed
    return _finish_keep_date(st, record)


def next_step():
    if not STATE.exists():
        print("[STOP] 進行中のタスクがありません。[1] で始めてください")
        return
    st = load_state()
    ph = st["phase"]
    if ph == "tester":
        do_tester(st)
    elif ph in ("coder", "fix"):
        do_code(st)
    elif ph in ("audit", "reaudit"):
        do_audit(st)
    else:
        print("[STOP] 不合格で止まっています: %s。[X] で片付けてください" % st.get("why", ""))


def recopy():
    """Copy the current request again (the clipboard was overwritten)."""
    if not STATE.exists():
        print("[STOP] 進行中のタスクがありません")
        return
    to = PHASE_TAB.get(load_state()["phase"])
    if not to:
        print("[STOP] 今は送るものがありません")
        return
    copy_file(OUTBOX / TABS[to][1])
    print("[OK] タブ%d（%s）宛ての依頼をもう一度コピーしました: %s" % (to, TABS[to][0], OUTBOX / TABS[to][1]))


def abort():
    if not STATE.exists():
        print("[STOP] 進行中のタスクがありません")
        return
    st = load_state()
    t = st["task"]
    print("中止します: %s。対象 %s を HEAD に戻し、新しいテスト %s を消します（どちらも控えを取る）"
          % (t["id"], ", ".join(t["files"]), ", ".join(st["new_tests"]) or "なし"))
    if not ask("中止します"):
        print("[STOP] そのままにしました")
        return
    s = stamp()
    BAK.mkdir(parents=True, exist_ok=True)
    for rel in t["files"] + st["new_tests"]:
        if (ROOT / rel).exists():
            shutil.copy2(ROOT / rel, BAK / ("%s_abort_%s" % (s, rel.replace("/", "_"))))
    for rel in t["files"]:
        if git("ls-files", "--error-unmatch", rel)[0] == 0:
            git("checkout", "--", rel)
        elif (ROOT / rel).exists():
            os.remove(ROOT / rel)
    for rel in st["new_tests"]:
        if (ROOT / rel).exists():
            os.remove(ROOT / rel)
    shutil.move(str(STATE), str(LOGS / ("%s_aborted_%s.json" % (s, t["id"]))))
    _, porc = git("status", "--porcelain", "-uall")
    print("[OK] 中止しました。控え: %s の *_abort_*。未コミット: %s" % (BAK, porc.strip() or "なし"))


def quality():
    side = load_side()
    if side.get("quality"):
        stock(receive(4), "quality")
        side.pop("quality")
        save_side(side)
        print("  次: 貯まったら [L] で PM へ")
        return
    rc, h = git("log", "-1", "--format=%h", "--", "companion")
    h = h.strip()
    if not h:
        print("[STOP] companion/ のコミットがありません")
        return
    _, show = git("show", "--stat", "-p", h, "--", "companion")
    common = all_tasks()[0]["common"] if all_tasks() else ""
    send(4, ("【タブ4 品質管理 への依頼】コミット %s\n\n前置きのルールで、このコミットの改善案を出してください。合否は出しません。\n\n## 共通前提\n%s\n\n## コミットの内容\n%sdiff\n%s\n%s"
             % (h, common, FENCE, show[:60000], FENCE)) + "\n\n" + RANK_RULES)
    side["quality"] = h
    save_side(side)
    print("  次: タブ4 に貼る → 返事全体をコピー → [K]")


PM_TITLE = re.compile(r"### - \[ \] TASK-\d+: \S")


def pm_blocks(t, nxt):
    """Cut the PM reply into task blocks numbered from nxt, each marked unapproved.
    Intent: a block ends at the next '# ' or '## ' heading, a '---' line or a line starting
    with 却下. The search starts after the block's own heading line. Before 2026-12-14 it
    started one character in, so '### ' looked like '## ' and every block became '#'."""
    heads = list(NEW_RX.finditer(t))
    news = []
    for k, m in enumerate(heads):
        end = heads[k + 1].start() if k + 1 < len(heads) else len(t)
        body = t[m.start():end]
        nl = body.find("\n")
        rest = body[nl + 1:] if nl >= 0 else ""
        stop = re.search(r"^(#{1,2} |-{3,}[ \t]*$|却下|後回し|[-*][ \t]*\**(却下|後回し)\**[ \t]*[:：])", rest, re.M)  # 2026-12-15: 後回しの行でも切る
        if nl >= 0 and stop:
            body = body[:nl + 1 + stop.start()]
        lines = body.strip().split("\n")
        lines[0] = lines[0].replace("TASK-NEW", "TASK-%02d" % (nxt + k))
        lines = [l for l in lines if not l.startswith("- 承認:")]
        lines.insert(1, "- 承認: 未（PM 追加 %s）" % today())
        news.append("\n".join(lines))
    return news


def pm_limits(news):
    """2026-12-15: the line drawn for the PM. Returns (problems, warning).
    Intent: quality always finds something, so without a line the fixes never end
    (TASK-01→07→12→14). The count is capped only for 中/小 (PM_LOW_MAX per reply); 重大/大 are
    never capped (the user does not want a third serious issue dropped), but every task must say
    what goes wrong (困ること) and how it happens (起きる道筋), so a high rank alone does not let a
    vague idea through. Many 重大/大 only warn, for a person to check the ranks."""
    prob, low, high = [], 0, 0
    for n in news:
        title = n.split("\n")[0][:40]
        m = RANK_RX.search(n)
        if not m:
            prob.append("%s: 重大度（重大/大/中/小）がない" % title)
            continue
        if m.group(1) in ("中", "小"):
            low += 1
        else:
            high += 1
        if not labeled(n, "困ること"):
            prob.append("%s: 困ることがない" % title)
        way = re.search(r"^[ \t]*-[ \t]*起きる道筋[ \t]*[:：][ \t]*(.*)$", n, re.M)
        if not labeled(n, "起きる道筋") or (way and way.group(1).strip().startswith("不明")):
            prob.append("%s: 起きる道筋がない（不明なら「後回し:」にする）" % title)
    if low > PM_LOW_MAX:
        prob.append("中と小が %d 件（1回 %d 件まで。残りは「後回し:」にする）" % (low, PM_LOW_MAX))
    warn = ""
    if high > PM_HIGH_WARN:
        warn = "[注意] 重大と大が %d 件あります。ランクが高すぎないか、承認の前に人が確かめてください" % high
    return prob, warn


def backlog_rows(t):
    """2026-12-15: the '後回し:' lines of a PM reply, without list marks or bold."""
    return [re.sub(r"^[ \t>-]*", "", x.replace("*", "")).strip()
            for x in re.findall(r"^[ \t>*-]*後回し\**[ \t]*[:：].*$", t, re.M)]


def backlog_add(t):
    """2026-12-15: append the PM's '後回し:' lines to quality/backlog.txt with the date.
    Intent: 中/小 beyond the limit and ideas without a known way to happen are not thrown away;
    a person reads them at the R2d break."""
    rows = backlog_rows(t)
    if rows:
        QUAL.mkdir(parents=True, exist_ok=True)
        with open(QUAL / "backlog.txt", "a", encoding="utf-8", newline="\n") as f:
            for r in rows:
                f.write("%s %s\n" % (today(), r))
    return len(rows)



def pm():
    side = load_side()
    if side.get("pm"):
        t = receive(5).replace("\r\n", "\n")
        nums = [int(x.group(2)[5:]) for x in TASK_RX.finditer(read(TASKS))]
        news = pm_blocks(t, max(nums or [0]) + 1)
        cut = [n.split("\n")[0] for n in news if not PM_TITLE.match(n) or n.count("\n") < 2]
        if cut:  # 2026-12-14: never write a block without a title and body into TASKS.md
            print("[STOP] PM の返事を読み取れませんでした（%s）。TASKS.md は書いていません" % cut[0][:60])
            return
        prob, warn = pm_limits(news)  # 2026-12-15: the line drawn (rank, harm, way; 中/小 at most 2)
        if prob:
            print("[STOP] PM の返事が線引きに合いません: %s。TASKS.md は書いていません。タブ5 に直してもらい、返事をコピーして [L]" % "; ".join(prob[:4]))
            return
        if warn:
            print(warn)
        if not news:
            print("[STOP] `### - [ ] TASK-NEW: 題名` の形のタスクがありません（却下だけなら、改善案は done に移します）")
        for n in news:
            print("  + " + n.split("\n")[0])
        if not ask("TASKS.md の「PM 追加（未承認）」に %d 件足し、読んだ改善案を done に移してコミット・push します" % len(news)):
            print("[STOP] 書いていません")
            return
        text = read(TASKS).rstrip("\n")
        if news:
            if "## PM 追加（未承認）" not in text:
                text += "\n\n## PM 追加（未承認）"
            text += "\n\n" + "\n\n".join(news)
        write_keep(TASKS, text + "\n")
        n_back = backlog_add(t)  # 2026-12-15: 後回し lines are kept for a person (R2d break)
        if n_back:
            print("  後回し %d 件を quality/backlog.txt に足しました" % n_back)
        (QUAL / "done").mkdir(parents=True, exist_ok=True)
        for name in side.get("pm_files", []):
            if (QUAL / name).exists():
                shutil.move(str(QUAL / name), str(QUAL / "done" / name))
        log("pm_reply_applied", t)
        side.pop("pm")
        side.pop("pm_files", None)
        save_side(side)
        commit_push(["docs/TASKS.md"], "PM: add %d unapproved task(s), review quality stock (%s)" % (len(news), today()), quality=True)
        print("  次: [V] で承認すると [1] で選べるようになります")
        return
    files = sorted(QUAL.glob("*.md")) if QUAL.exists() else []
    if not files:
        print("[STOP] 改善案のストックがありません")
        return
    stock_text = "\n\n".join("### %s\n%s" % (f.name, read(f)) for f in files)
    send(5, ("【タブ5 PM への依頼】改善案 %d 件\n\n前置きのルールで、改善案を精査してタスク案にしてください。\n\n## 今の TASKS.md\n%smarkdown\n%s\n%s\n\n## STATUS の冒頭\n%stext\n%s\n%s\n\n## 改善案のストック\n%s"
             % (len(files), FENCE, read(TASKS), FENCE, FENCE, "\n".join(read(STATUS).splitlines()[:30]), FENCE, stock_text))
             + "\n\n" + RANK_RULES + "\n" + PM_RULES)
    side.update(pm=True, pm_files=[f.name for f in files])
    save_side(side)
    print("  次: タブ5 に貼る → 返事全体をコピー → [L]")


APPROVE_WARN = re.compile(r"直す前でも(テストが)?通")


def approve_note(block):
    """2026-12-14 (TASK-09): a task the current code may already satisfy stops at the red step
    ("no new test fails before the fix"). A note in TASKS.md alone did not stop the approval,
    so warn on the approval screen and let a person check first."""
    if APPROVE_WARN.search(block):
        return ("[注意] このタスクは、今のコードがすでに満たしている見込みがあります。承認して進めると [2] の"
                "「直す前のコードで1本も落ちない」で止まります。人が確かめてから承認してください")
    return ""


def approve():
    ts = [t for t in all_tasks() if t["pending"]]
    if not ts:
        print("承認待ちのタスクはありません")
        return
    text = read(TASKS)
    ok = []
    for t in ts:
        print("\n" + t["block"] + "\n")
        note = approve_note(t["block"])  # 2026-12-14 (TASK-09): warn before approving
        if note:
            print(note)
        if ask("%s を承認します（[1] で選べるようになる）" % t["id"]):
            new_block = re.sub(r"^- 承認:\s*未.*$", "- 承認: 済 %s" % today(), t["block"], count=1, flags=re.M)
            text = text.replace(t["block"], new_block, 1)
            ok.append(t["id"])
    if ok:
        write_keep(TASKS, text)
        commit_push(["docs/TASKS.md"], "approve %s (%s)" % (", ".join(ok), today()))


def selftest():
    """Check the checks: each has a case that must be caught."""
    bad = []
    hdr = "# === FILE: companion/x.py ===\n"
    code_ok = 'def f():\n    """why"""\n    return 1\n'
    want = [("companion/x.py", code_ok)]
    if blocks(FENCE + "python\n" + hdr + code_ok + FENCE + "\n") != want:
        bad.append("blocks fenced")
    if blocks("\ufeff" + hdr + code_ok) != want or blocks((hdr + code_ok).replace("\n", "\r\n")) != want:
        bad.append("blocks bare")
    for junk in ("以上です。\n", "以上です\n"):
        if blocks(hdr + code_ok + "\n" + junk):
            bad.append("blocks prose")
    if blocks("全文です。\n" + hdr + code_ok) or blocks(hdr + code_ok + FENCE + "\n"):
        bad.append("blocks no header / stray fence")
    ids = ["C1", "C2", "S1"]
    v, g, m = parse_verdict("PASS\nC1: 合\n- C2: 合 - よい\nS1: 合\n", ids)
    if v != "PASS" or m or not all(x[0] for x in g.values()):
        bad.append("verdict pass")
    v, g, m = parse_verdict("**FAIL**\nC1: 否 - head.py 10 行\nC2: 合\n", ids)
    if v != "FAIL" or m != ["S1"] or g["C1"][0]:
        bad.append("verdict fail/missing")
    if parse_verdict("判定: PASS\nC1: 合", ids)[0] is not None:
        bad.append("verdict first line")
    rec = "## 2026-12-14 TASK-01 t\n- 日付: 2026-12-14\n- 意図: a\n- 教訓: b\n"
    r, n = split_reply("PASS\nC1: 合\n" + rec + "次のタスク:\n- テストを足す\n")
    if r.strip() != rec.strip() or "テストを足す" not in n or record_missing(r):
        bad.append("split/record")
    if split_reply("PASS\n" + rec + "次のタスク:\nなし\n")[1]:
        bad.append("notes none")
    if record_missing(rec.replace("- 意図: a", "- 意図: …")) != ["意図"] or record_missing(rec.replace("2026-12-14\n- 意", "今日\n- 意")) != ["日付（YYYY-MM-DD）"]:
        bad.append("record missing")
    blk = "### - [ ] TASK-09: t\n- 種類: code\n- 承認: 未\n- 対象ファイル:\n  - `companion/head.py`\n- 合格条件:\n  - C1: a\n  - C2：b\n"
    k, f, s, c, p = parse_block(blk)
    if k != "code" or f != ["companion/head.py"] or [x[0] for x in c] != ["C1", "C2"] or not p:
        bad.append("parse_block")
    one = {"test_a.C.test_x"}
    if red_problems({"test_a"}, one, [], {"test_a.C.test_x"}, "", set()):
        bad.append("red normal")
    if not any("1本も落ちない" in x for x in red_problems({"test_a"}, one, [], set(), "", set())):
        bad.append("red not failing")
    ts = all_tasks()
    if not ts:
        bad.append("no tasks")
    # 2026-12-14: the real PM reply shape (rejections, '---', '## ' sections, two tasks)
    pm_txt = ("前置き\n\n---\n\n## 却下した案\n\n- 却下: 案 - 理由\n\n---\n\n## タスク案（承認待ち）\n\n"
              "### - [ ] TASK-NEW: 一つ目\n- 種類: code\n- 合格条件:\n  - C1: a\n\n"
              "### - [ ] TASK-NEW: 二つ目\n- 種類: design\n- 承認: 済\n\n---\n\n## 終わりの節\n")
    got = pm_blocks(pm_txt, 9)
    if ([g.split("\n")[0] for g in got] != ["### - [ ] TASK-09: 一つ目", "### - [ ] TASK-10: 二つ目"]
            or any(g.split("\n")[1] != "- 承認: 未（PM 追加 %s）" % today() for g in got)
            or "  - C1: a" not in got[0] or "終わり" in got[1] or "- 承認: 済" in got[1]
            or not all(PM_TITLE.match(g) for g in got)):
        bad.append("pm_blocks: %r" % [g.split("\n")[0] for g in got])
    # 2026-12-14 (TASK-09): warn before approving a task that may already pass
    if (not approve_note("- 目的・仕様:\n  - 直す前でもテストが通ってしまう\n")
            or approve_note("- 種類: code\n- 合格条件:\n  - C1: a\n")):
        bad.append("approve_note")
    # 2026-12-15 (TASK-28): a task with a 保留 line is never picked; the word inside a condition is fine
    h0 = {"done": False, "kind": "code", "pending": False, "files": ["companion/a.py"],
          "crit": [("C1", "a")], "block": "### - [ ] TASK-99: t\n- 種類: code\n"}
    h1 = dict(h0, block="### - [ ] TASK-99: t\n- 保留（2026-12-15）: x\n- 種類: code\n")
    h2 = dict(h0, block="### - [ ] TASK-99: t\n- 合格条件:\n  - C1: 保留の語があっても選べる\n")
    if not selectable(h0) or selectable(h1) or not selectable(h2):
        bad.append("hold")
    # 2026-12-15: the PM line drawn (rank, harm, way; 中/小 at most 2; 重大/大 never capped)
    def pmb(i, rank, way="current.json の保存を1回失敗させる"):
        return "### - [ ] TASK-%02d: t%d\n- 承認: 未\n- 重大度: %s\n- 困ること: x\n- 起きる道筋: %s\n" % (i, i, rank, way)
    if pm_limits([pmb(1, "重大"), pmb(2, "大"), pmb(3, "重大"), pmb(4, "中"), pmb(5, "小")])[0]:
        bad.append("pm_limits ok")
    if not pm_limits([pmb(1, "中"), pmb(2, "小"), pmb(3, "中")])[0]:
        bad.append("pm_limits low cap")
    if (not pm_limits([pmb(1, "大", "不明")])[0]
            or not pm_limits(["### - [ ] TASK-01: t\n- 重大度: 大\n- 起きる道筋: a\n"])[0]
            or not pm_limits(["### - [ ] TASK-01: t\n- 困ること: x\n- 起きる道筋: a\n"])[0]):
        bad.append("pm_limits rank/harm/way")
    if not pm_limits([pmb(i, "大") for i in range(1, 6)])[1] or pm_limits([pmb(i, "大") for i in range(1, 5)])[1]:
        bad.append("pm_limits warn")
    if (labeled("- 教訓: なし\n", "教訓", EMPTY_WORDS) or labeled("- 教訓: 特になし。\n", "教訓", EMPTY_WORDS)
            or not labeled("- 教訓: 先に読む\n", "教訓", EMPTY_WORDS)
            or record_missing(rec.replace("- 教訓: b", "- 教訓: なし")) != ["教訓"]):
        bad.append("lesson words")
    if backlog_rows("x\n- 後回し: a - b\n**後回し**: c\n後回しにした\n") != ["後回し: a - b", "後回し: c"]:
        bad.append("backlog_rows")
    got2 = pm_blocks("### - [ ] TASK-NEW: a\n- 種類: code\n- 後回し: b - c\n", 1)
    if len(got2) != 1 or "後回し" in got2[0]:
        bad.append("pm_blocks 後回し")
    # 2026-12-15: the role/model table (roles.txt), the tagged step lines and the chat title
    rs = parse_roles("# c\nT 1 テスター GPT-6.2 Sol\nP 2 プログラマー Claude Opus 5.5\nx\nQ 9 a b\n")
    if rs != {1: ("T", "テスター", "GPT-6.2 Sol"), 2: ("P", "プログラマー", "Claude Opus 5.5")}:
        bad.append("roles parse")
    if (tagged("タブ2（プログラマー）宛て", rs) != "タブ2（P プログラマー / Claude Opus 5.5）宛て"
            or tagged("タブ1 に貼る", rs) != "タブ1（T テスター / GPT-6.2 Sol） に貼る"
            or tagged("タブ1・4・5", rs) != "タブ1・4・5" or tagged("タブ3（監査）", rs) != "タブ3（監査）"
            or tagged(tagged("タブ2", rs), rs) != tagged("タブ2", rs)):
        bad.append("roles tagged")
    head1 = pre_text(1, rs).split("\n")
    if head1[0] != "T テスター / GPT-6.2 Sol（タブ1・5AI ハーネス / companion）" or len(head1) < 3:
        bad.append("pre_text")
    if sorted(parse_roles(read(ROLES))) != [1, 2, 3, 4, 5]:
        bad.append("roles.txt")
    # 2026-12-15: a record dated on the wrong day is fixed to today (dates in the body stay)
    if (fix_record_date("## 2000-01-01 TASK-01 t\n- 日付: 2000-01-01\n- 意図: 2000-01-01 のこと\n")
            != "## %s TASK-01 t\n- 日付: %s\n- 意図: 2000-01-01 のこと\n" % (today(), today())):
        bad.append("fix_record_date")
    print("SELFTEST %s tasks=%d selectable=%s" % ("OK" if not bad else "NG: " + "; ".join(bad), len(ts),
                                                 ",".join(t["id"] for t in ts if selectable(t)) or "なし"))


if __name__ == "__main__":
    for d in (LOGS, BAK, OUTBOX, INBOX):
        d.mkdir(parents=True, exist_ok=True)
    steps = {"start": start, "next": next_step, "status": status, "copy": recopy, "abort": abort,
             "quality": quality, "pm": pm, "approve": approve, "t": selftest}
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "pre" and len(sys.argv) > 2 and sys.argv[2] in ("1", "2", "3", "4", "5"):  # 2026-12-15: [T][P][A][H][M]
        pre(int(sys.argv[2]))
        raise SystemExit(0)
    if arg not in steps:
        raise SystemExit("usage: runner.py " + " | ".join(steps))
    steps[arg]()
