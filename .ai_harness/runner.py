"""runner.py - 3AI harness (2026-12-13).

Intent: QA writes tests, the coder writes code, the auditor checks; this file is the
machine in the middle. It enforces the project rules that the AIs could break:
tests fail before the change (red), tests are locked by sha256, only the task's
files are written, the test count is checked by addition, code is shown before it
runs (go), failures are rolled back, and every finished task is committed and pushed.

2026-12-13 (2): [1] opens a checklist window (pick_task.ps1) so the human sees every
task, its kind and which are done, and chooses. The intent rule is checked by machine
for every AI: new tests and new functions need a docstring, and the STATUS record
needs a date, the intent and the lesson.

2026-12-13 (3): the red step stops when it proves nothing: zero unittest tests, test
functions outside a class, or an import error other than a module the task will create.
The self-test runs unittest on a scratch folder to check how its output is read.

2026-12-13 (4): every text for a tab is also written to .ai_harness/outbox/
(1_to_tester.md, 2_to_programmer.md, 3_to_auditor.md; dated copies in logs/), so a long
request can be attached as a file and is not lost when the clipboard is overwritten.
A reply without ``` fences is accepted only when its first line is the FILE line and
the rest is clean Python (it parses and has no bare-name line, i.e. no stray prose).
"""
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
H = ROOT / ".ai_harness"
SK = H / "skills"
LOGS = H / "logs"
BAK = H / "backups"
STATE = H / "current_task.json"
LOCK = H / "test_hashes.json"
CLIP = H / "_clip_buf.txt"
PICK_PS = H / "pick_task.ps1"
PICK_IN = H / "_pick_in.json"
PICK_OUT = H / "_pick_out.txt"
QUEUE = H / "queue.json"
OUTBOX = H / "outbox"
OUT_NAMES = {1: "1_to_tester.md", 2: "2_to_programmer.md", 3: "3_to_auditor.md"}
TASKS = ROOT / "docs" / "TASKS.md"
STATUS = ROOT / "docs" / "STATUS.md"
TESTS = "companion/tests/"
SRC = "companion/"
MAX_RETRY = 3
CHEATS = [
    (r"\bskipTest\s*\(", "skipTest"),
    (r"@unittest\.skip", "unittest.skip"),
    (r"\bskipIf\b|\bskipUnless\b", "skipIf / skipUnless"),
    (r"expectedFailure", "expectedFailure"),
    (r"pytest\.skip|pytest\.mark\.skip", "pytest skip"),
    (r"except[^\n:]*:\s*pass\b", "except: pass"),
]
TASK_ANY_RX = re.compile(r"^### - \[([ x])\] (TASK-\d+): (.+)$", re.M)
FENCE_RX = re.compile(r"```[^\n]*\n(.*?)```", re.S)
DATE_RX = re.compile(r"\d{4}-\d{2}-\d{2}")


def stamp():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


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


def set_clip(text, to=None):
    """Copy text to the clipboard (through CLIP).
    Intent (2026-12-13 (4)): a text for a tab (to=1 tester, 2 programmer, 3 auditor) is also
    written to outbox/ (overwritten each time) and a dated copy goes to logs/, so the human
    can attach a file instead of pasting a long text into the chat, and the request is not
    lost when the clipboard is overwritten by something else."""
    CLIP.write_text(text, encoding="utf-8", newline="\n")
    if to in OUT_NAMES:
        OUTBOX.mkdir(parents=True, exist_ok=True)
        out = OUTBOX / OUT_NAMES[to]
        out.write_text(text, encoding="utf-8", newline="\n")
        log("to%d" % to, text)
        print("  添付用のファイル: %s" % out)
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Get-Content -LiteralPath '%s' -Raw -Encoding UTF8 | Set-Clipboard" % CLIP], check=True)


def get_clip():
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout or ""


def log(name, text):
    p = LOGS / ("%s_%s.log" % (stamp(), name))
    p.write_text(text, encoding="utf-8")
    return p


def load_state():
    if not STATE.exists():
        raise SystemExit("[STOP] 先に [1] を実行してください")
    return json.loads(STATE.read_text(encoding="utf-8"))


def save_state(st):
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def skill(name):
    return (SK / name).read_text(encoding="utf-8")


def safe_rel(rel):
    return bool(rel) and ".." not in rel.split("/") and not rel.startswith("/") and ":" not in rel and "\\" not in rel


def parse_block(block):
    """Kind, target files and sample test of one task block. Only paths under companion/
    (tests/ for the sample) are taken, so a task text cannot point the writer elsewhere."""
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
    return (kind.group(1) if kind else ""), files, sample


def all_tasks():
    """Every task in TASKS.md, done or not. Only TASKS.md holds 'done' (the [x] mark),
    so the window and the runner cannot disagree."""
    text = read(TASKS)
    heads = list(TASK_ANY_RX.finditer(text))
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
        kind, files, sample = parse_block(block)
        out.append({"id": m.group(2), "title": m.group(3).strip(), "done": m.group(1) == "x",
                    "common": common, "block": block, "kind": kind, "files": files, "sample": sample})
    return out


def find_task(want=None):
    """First unfinished task, or the unfinished task with the given id."""
    for t in all_tasks():
        if not t["done"] and want in (None, t["id"]):
            return t
    if want:
        raise SystemExit("[STOP] %s は未完了のタスクにありません" % want)
    raise SystemExit("[DONE] 未完了のタスクはありません")


def load_queue():
    """Ids the human checked last time (only used to pre-check the window)."""
    try:
        q = json.loads(read(QUEUE) or "[]")
    except ValueError:
        return []
    return [i for i in q if isinstance(i, str)]


def pick():
    """Show the checklist window; return checked ids in TASKS.md order, None if cancelled.
    Intent: the human sees all tasks and chooses; the window never writes TASKS.md.
    The window script is ASCII only and every Japanese string comes in this JSON
    (ensure_ascii), because PowerShell 5.1 reads a BOM-less .ps1 as Shift_JIS."""
    queue = load_queue()
    rows = []
    for t in all_tasks():
        ok = (not t["done"]) and t["kind"] == "code"
        if t["done"]:
            label = "%s [完了] %s" % (t["id"], t["title"])
        elif t["kind"] != "code":
            label = "%s [%s・人が進める] %s" % (t["id"], t["kind"], t["title"])
        else:
            label = "%s [code] %s（対象: %s）" % (t["id"], t["title"], ", ".join(t["files"]) or "なし")
        rows.append({"id": t["id"], "label": label, "block": t["block"], "selectable": ok,
                     "checked": ok and t["id"] in queue})
    ui = {"title": "どのタスクを進めますか（チェックしたものを上から1つずつ）",
          "hint": "行をクリックすると下に中身が出ます。[完了] と [人が進める] の行はチェックできません。",
          "ok": "進める", "cancel": "やめる"}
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
    ids = [row["id"] for row in rows if row["selectable"] and row["id"] in got]
    QUEUE.write_text(json.dumps(ids), encoding="utf-8")
    return ids


def defs(text):
    """(all names, names without docstring) of top-level and class-level defs.
    Intent rule (2026-12-13): every AI writes why; the machine checks the docstring exists."""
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


def labeled(draft, label):
    """True if a line '- <label>: <text>' has real text. Intent (2026-12-13): the auditor's
    template already holds the labels with '…', so the word alone proves nothing; a blank
    value, or a value that starts with '…' / '...' (the template left as is), does not count."""
    for m in re.finditer(r"^[ \t]*(?:-[ \t]*)?%s[ \t]*[:：][ \t]*(.*)$" % re.escape(label), draft, re.M):
        v = m.group(1).strip()
        if v and not v.startswith(("…", "...")):
            return True
    return False


def record_missing(draft):
    """What the STATUS record lacks among date, intent and lesson (rule 2026-12-11, 12-13).
    Each must be a filled '- 日付: / - 意図: / - 教訓:' line; the date line needs YYYY-MM-DD."""
    miss = []
    if not any(DATE_RX.search(m.group(1)) for m in re.finditer(r"^[ \t]*(?:-[ \t]*)?日付[ \t]*[:：](.*)$", draft, re.M)):
        miss.append("日付（YYYY-MM-DD）")
    if not labeled(draft, "意図"):
        miss.append("意図")
    if not labeled(draft, "教訓"):
        miss.append("教訓")
    return miss


def run_tests(start=None):
    """Run unittest discover on the project's tests (or on start, for the self-test probe)."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(start or (ROOT / TESTS)), "-p", "test_*.py"],
                       cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    out = (r.stdout or "") + (r.stderr or "")
    ran = re.findall(r"^Ran (\d+) tests?", out, re.M)
    bad = re.findall(r"^(?:FAIL|ERROR): (\S+) \((\S+)\)", out, re.M)
    return (int(ran[-1]) if ran else -1), r.returncode, out, bad


def failed_ids(bad):
    """'mod.Class.test' ids; an import error gives the module name alone."""
    return {name if where.startswith("unittest.loader") else where for name, where in bad}


def red_problems(stems, ids, top_tests, fails, out, ok_missing):
    """Problems of the red step (new tests written, code not changed yet).
    Intent (2026-12-13): a red that proves nothing must stop. Zero unittest tests (pytest
    style), test functions outside a class (unittest never runs them) and an import error
    are not a real red, because no code change can make them meaningful. The one import
    error accepted is a module the task itself will create (ok_missing)."""
    problems = []
    if not ids:
        problems.append("unittest のテスト（TestCase のクラスの中の test で始まるメソッド）が1本もない（pytest は使えない）")
    if top_tests:
        problems.append("クラスの外のテスト関数（unittest では走らない）: %s" % ", ".join(top_tests))
    old_fail = {f for f in fails if f.split(".")[0] not in stems}
    if old_fail:
        problems.append("既存のテストが落ちた: %s" % ", ".join(sorted(old_fail)))
    load_bad = sorted(s for s in stems if s in fails)
    if load_bad:
        missing = {m.split(".")[-1] for m in re.findall(r"No module named '([\w.]+)'", out)}
        if not missing or not missing <= ok_missing:
            problems.append("読み込みエラー: %s（赤とは数えない。まだ無いモジュールとして読み込めるのは対象の新しいファイル %s だけ。見つからないモジュール: %s）"
                            % (", ".join(load_bad), ", ".join(sorted(ok_missing)) or "なし", ", ".join(sorted(missing)) or "なし"))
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
    """(path, body) of each '# === FILE: path ===' block. Fenced blocks first; when there is
    none, the whole reply may be one bare file (bare_block)."""
    out = []
    for b in FENCE_RX.findall(md):
        lines = b.split("\n")
        m = re.match(r"^#\s*===\s*FILE:\s*(\S+)\s*===\s*$", lines[0].strip())
        if m:
            out.append((m.group(1).replace("\\", "/"), "\n".join(lines[1:]).rstrip() + "\n"))
    return out or bare_block(md)


def bare_block(md):
    """One file given without ``` fences, or [].
    Intent (2026-12-13 (4)): some copy buttons drop the fences and adding them by hand
    failed, so a bare reply is accepted, but only when the first line is the FILE line and
    the rest is clean Python: it must parse, and no top-level line may be a bare name
    (a prose line such as '以上です' parses as a name). Anything else returns [] and the
    step stops, so prose cannot slip into a source file."""
    text = md.replace("\r\n", "\n").lstrip("\ufeff").strip("\n")
    if not text or "```" in text:
        return []
    lines = text.split("\n")
    m = re.match(r"^#\s*===\s*FILE:\s*(\S+)\s*===\s*$", lines[0].strip())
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


def outline(rel):
    p = ROOT / rel
    if not p.exists():
        return "# %s (新規)\n" % rel
    rows = ["%4d: %s" % (i, l) for i, l in enumerate(read(p).splitlines(), 1)
            if re.match(r"^\s*(class |def |[A-Z_]{3,} = )", l)]
    return "# %s\n%s\n" % (rel, "\n".join(rows))


def full(rels):
    return "\n\n".join("```python\n# === FILE: %s ===\n%s```" % (r, read(ROOT / r) or "# (新規)\n") for r in rels)


def step0():
    """List every task and its state without touching the clipboard."""
    _, head = git("rev-parse", "--short", "HEAD")
    print("HEAD=%s" % head.strip())
    q = load_queue()
    for t in all_tasks():
        mark = "完了" if t["done"] else ("選択中" if t["id"] in q else "未")
        print("  [%s] %s (%s) %s" % (mark, t["id"], t["kind"], t["title"]))
        if not t["done"] and t["kind"] == "code":
            print("        対象: %s  手本: %s" % (", ".join(t["files"]), t["sample"]))
    if STATE.exists():
        st = json.loads(STATE.read_text(encoding="utf-8"))
        print("進行中: %s phase=%s retry=%s" % (st["task"]["id"], st["phase"], st["retry"]))


def step1():
    if STATE.exists():
        st = load_state()
        if st["phase"] >= 2:
            print("[STOP] 進行中の %s があります（phase %s）。続きは [3]〜[5]。やめるときは、"
                  "テスト %s と対象 %s を人が git で確かめてから %s を消してください"
                  % (st["task"]["id"], st["phase"], st["new_tests"], st["task"]["files"], STATE))
            return
        if input("進行中の %s（phase 1、まだ何も書いていない）を捨てて選び直すなら go: "
                 % st["task"]["id"]).strip() != "go":
            print("[STOP] そのままにしました")
            return
        shutil.move(str(STATE), str(LOGS / ("%s_dropped_%s.json" % (stamp(), st["task"]["id"]))))
    ids = pick()
    if ids is None:
        print("[STOP] やめました（何も書いていません）")
        return
    if not ids:
        print("[STOP] code のタスクが1つも選ばれていません")
        return
    t = find_task(ids[0])
    print("[選択] %s（上から1つずつ）。今回: %s %s" % (" → ".join(ids), t["id"], t["title"]))
    if t["kind"] != "code":
        print("[STOP] %s は種類 %s です。人が進め、終わったら TASKS.md で [x] にしてください" % (t["id"], t["kind"]))
        return
    if not t["files"]:
        print("[STOP] 対象ファイルがありません")
        return
    ran, code, out, _ = run_tests()
    lp = log("base", out)
    if code != 0 or ran < 0:
        print("[STOP] 今のテストが通らないので始めません: %s" % lp)
        return
    _, head = git("rev-parse", "--short", "HEAD")
    save_state({"task": t, "head": head.strip(), "base_ran": ran, "retry": 0, "phase": 1,
                "new_tests": [], "new_count": 0})
    sample = ""
    if t["sample"]:
        sample = "\n## 手本の既存テスト（形の参考。写さず、このタスク用に書く）\n```python\n%s```\n" % read(ROOT / t["sample"])
    set_clip("%s\n\n---\n## 共通前提\n%s\n\n## 今回のタスク\n%s\n\n## 対象ファイルの関数とクラスの一覧（中身は見せない）\n```text\n%s```\n%s"
             % (skill("1_QA.md"), t["common"], t["block"], "".join(outline(r) for r in t["files"]), sample), to=1)
    print("[OK] %s: QA への依頼をコピーしました（基準 %d 本）。タブ1に貼り、返事をコピーしてから [2]" % (t["id"], ran))


def step2():
    st = load_state()
    if st["phase"] != 1:
        print("[STOP] phase=%s（[2] は [1] のあとだけ）" % st["phase"])
        return
    fs = blocks(get_clip())
    if not fs:
        print("[STOP] `# === FILE: companion/tests/test_xxx.py ===` のブロックがありません")
        print("  ``` の線で囲むか、線なしなら1行目がその FILE 行で、残りが説明文の混ざらない Python の全文にしてください")
        return
    for rel, _ in fs:
        name = rel[len(TESTS):] if rel.startswith(TESTS) else ""
        if not safe_rel(rel) or not re.fullmatch(r"test_[a-z0-9_]+\.py", name):
            print("[STOP] 書けない場所: %s" % rel)
            return
        if (ROOT / rel).exists():
            print("[STOP] 既存のテストは上書きしません: %s" % rel)
            return
    new = [rel for rel, _ in fs]
    for rel, body in fs:
        write_keep(ROOT / rel, body)
    try:
        ids = set().union(*(test_ids(ROOT / r) for r in new))
    except SyntaxError:
        ids = None
    ran, code, out, bad = run_tests()
    lp = log("red", out)
    fails = failed_ids(bad)
    stems = {Path(r).stem for r in new}
    problems = []
    if ids is None:
        problems.append("テストのファイルが Python として読めない")
    else:
        nodoc = sorted("%s: %s" % (r, q) for r in new for q in defs(read(ROOT / r))[1]
                       if q.split(".")[-1].startswith("test"))
        if nodoc:
            problems.append("docstring（意図: 何を・なぜ確かめるか）のないテスト: %s" % ", ".join(nodoc))
        top = sorted("%s: %s" % (r, q) for r in new for q in defs(read(ROOT / r))[0]
                     if "." not in q and q.startswith("test"))
        ok_missing = {Path(r).stem for r in st["task"]["files"] if not (ROOT / r).exists()}
        problems += red_problems(stems, ids, top, fails, out, ok_missing)
    if problems:
        for r in new:
            os.remove(ROOT / r)
        print("[NG] " + "\n[NG] ".join(problems) + "\n  ログ: %s（テストは消しました）" % lp)
        set_clip("ハーネスの確認で次の問題がありました。直したテストの全文を出し直してください。\n\n%s\n\n```text\n%s\n```"
                 % ("\n".join(problems), out[-3000:]), to=1)
        print("  QA への差し戻しをコピーしました。タブ1に貼ってください")
        return
    whole = {f.split(".")[0] for f in fails if "." not in f}
    passing = sorted(i for i in ids if i not in fails and i.split(".")[0] not in whole)
    if passing:
        print("[注意] 直す前でも通る新しいテスト:\n  " + "\n  ".join(passing))
        if input("このまま進めるなら go: ").strip() != "go":
            for r in new:
                os.remove(ROOT / r)
            print("[STOP] テストは消しました")
            return
    LOCK.write_text(json.dumps(test_hashes(), indent=1), encoding="utf-8")
    st.update(phase=2, new_tests=new, new_count=len(ids))
    save_state(st)
    t = st["task"]
    set_clip("%s\n\n---\n## 共通前提\n%s\n\n## 今回のタスク\n%s\n\n## 通すテスト（変更禁止）\n%s\n\n## 対象ファイル（今の全文）\n%s"
             % (skill("2_CODER.md"), t["common"], t["block"], full(new), full(t["files"])), to=2)
    print("[OK] 赤を確認し、テストを固定しました（新しいテスト %d 本、期待 %d 本）。ログ: %s"
          % (len(ids), st["base_ran"] + len(ids), lp))
    print("  実装への依頼をコピーしました。タブ2に貼り、返事をコピーしてから [3]")


def step3():
    st = load_state()
    if st["phase"] != 2:
        print("[STOP] phase=%s（[3] は [2] か [4] のあとだけ）" % st["phase"])
        return
    if st["retry"] > MAX_RETRY:
        print("[STOP] 差し戻しが %d 回を超えました。人が見てください" % MAX_RETRY)
        return
    fs = blocks(get_clip())
    allowed = st["task"]["files"]
    if not fs:
        print("[STOP] `# === FILE: companion/... ===` のブロックがありません")
        print("  ``` の線で囲むか、線なしなら1行目がその FILE 行で、残りが説明文の混ざらない Python の全文にしてください")
        return
    cheats, unreadable, nodoc = [], [], []
    for rel, body in fs:
        if rel not in allowed:
            print("[STOP] 対象ファイルでない: %s（書いていません）" % rel)
            return
        old = read(ROOT / rel)
        print("  %s: %d 行 -> %d 行" % (rel, len(old.splitlines()), len(body.splitlines())))
        cheats += ["%s: %s" % (rel, d) for pat, d in CHEATS if re.search(pat, body)]
        try:
            nodoc += ["%s: %s" % (rel, q) for q in sorted(defs(body)[1] - (defs(old)[0] if old else set()))]
        except SyntaxError:
            unreadable.append(rel)
    if unreadable or nodoc:
        st["retry"] += 1
        save_state(st)
        msg = []
        if unreadable:
            msg.append("Python として読めない: %s" % ", ".join(unreadable))
        if nodoc:
            msg.append("docstring（意図: なぜそうするか）のない新しい関数・クラス: %s" % ", ".join(nodoc))
        set_clip("保存の前の確認で次の問題がありました。対象ファイルの全文を `# === FILE: companion/... ===` の形で出し直してください。\n\n%s"
                 % "\n".join(msg), to=2)
        print("[NG] " + "\n[NG] ".join(msg) + "\n  書いていません（%d 回目）。差し戻しをコピーしました。タブ2に貼ってください" % st["retry"])
        return
    for c in cheats:
        print("  [検知] " + c)
    if input("go と入力すると保存してテストを走らせます: ").strip() != "go":
        print("[STOP] 書いていません")
        return
    s, backups = stamp(), {}
    for rel, body in fs:
        p = ROOT / rel
        if p.exists():
            b = BAK / ("%s_%s" % (s, rel.replace("/", "_")))
            shutil.copy2(p, b)
            backups[rel] = str(b)
        else:
            backups[rel] = None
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
        st["retry"] += 1
        save_state(st)
        set_clip("機械の確認で次の問題がありました。対象ファイルの全文を出し直してください。\n\n%s\n\n```text\n%s\n```"
                 % ("\n".join(problems), out[-4000:]), to=2)
        print("[NG] " + "\n[NG] ".join(problems) + "\n  元に戻しました（%d 回目）。ログ: %s" % (st["retry"], lp))
        print("  差し戻しをコピーしました。タブ2に貼ってください")
        return
    st.update(phase=3)
    save_state(st)
    tracked = [r for r in allowed if git("ls-files", "--error-unmatch", r)[0] == 0]
    _, diff = git("diff", "--", *tracked) if tracked else (0, "")
    newfiles = [r for r in allowed if r not in tracked and (ROOT / r).exists()]
    t = st["task"]
    set_clip("%s\n\n---\n## 共通前提\n%s\n\n## タスク\n%s\n\n## 差分（追跡しているファイル）\n```diff\n%s\n```\n\n## 新しいファイルの全文\n%s\n\n## テストの全文\n%s\n\n## テストの結果（%d 本）\n```text\n%s\n```"
             % (skill("3_AUDITOR.md"), t["common"], t["block"], diff, full(newfiles) or "(なし)",
                full(st["new_tests"]), ran, out[-3000:]), to=3)
    print("[PASS] %d 本 OK。監査パックをコピーしました。タブ3に貼ってください。ログ: %s" % (ran, lp))


def step4():
    st = load_state()
    if st["phase"] != 3:
        print("[STOP] phase=%s（[4] は [3] の PASS のあとだけ）" % st["phase"])
        return
    msg = get_clip().strip()
    if not msg.startswith("REJECT"):
        print("[STOP] クリップボードが REJECT で始まりません")
        return
    st["retry"] += 1
    st["phase"] = 2
    save_state(st)
    set_clip("監査で次の指摘を受けました。テストは固定なので変えないでください。companion/ のコードで直せる指摘を直し、変えた点ごとに意図を1行書いたうえで、対象ファイルの全文を `# === FILE: companion/... ===` の形で出してください。テストを足さないと直せない指摘は直さずに、最後に「次のタスクで足すテスト:」として書いてください。\n\n%s" % msg, to=2)
    print("[OK] 指摘をコピーしました（%d 回目）。タブ2に貼り、返事をコピーしてから [3]" % st["retry"])


def step5():
    st = load_state()
    if st["phase"] != 3:
        print("[STOP] phase=%s（[5] は [3] の PASS のあとだけ）" % st["phase"])
        return
    clip = get_clip().strip()
    if not clip.startswith("APPROVE"):
        print("[STOP] クリップボードが APPROVE で始まりません")
        return
    draft = clip[len("APPROVE"):].strip()
    miss = record_missing(draft)
    if miss:
        print("[STOP] 記録（APPROVE のあと）に %s がありません。タブ3に「日付・意図・教訓を入れて APPROVE を出し直して」"
              "と頼み、返事をコピーしてから [5]" % "・".join(miss))
        return
    t = st["task"]
    print("---- STATUS に足す記録 ----\n%s\n---------------------------" % draft)
    if input("go と入力すると TASKS と STATUS を書き、テストを走らせてコミット・push します: ").strip() != "go":
        print("[STOP] 書いていません")
        return
    ran, code, out, _ = run_tests()
    expect = st["base_ran"] + st["new_count"]
    if ran != expect or code != 0:
        print("[STOP] テストが合わない（%d 本、期待 %d、exit %d）" % (ran, expect, code))
        return
    text = read(TASKS)
    head_line = "### - [ ] %s: %s" % (t["id"], t["title"])
    if text.count(head_line) != 1:
        print("[STOP] TASKS.md に見出しがちょうど1つありません")
        return
    write_keep(TASKS, text.replace(head_line, "### - [x] %s: %s（完了 %s）"
                                   % (t["id"], t["title"], datetime.now().strftime("%Y-%m-%d %H:%M"))))
    write_keep(STATUS, read(STATUS).rstrip("\n") + "\n\n" + draft + "\n")
    files = list(t["files"]) + list(st["new_tests"]) + ["docs/TASKS.md", "docs/STATUS.md"]
    git("add", "--", *files)
    _, staged = git("diff", "--cached", "--name-only")
    if set(staged.split()) != set(files):
        print("[STOP] ステージが予定と違う（コミットしていません）:\n" + staged)
        return
    rc, _ = git("commit", "-q", "-m", "%s: %s (3AI harness, tests %d)" % (t["id"], t["title"], ran))
    if rc != 0:
        print("[STOP] git commit 失敗")
        return
    rc, _ = git("push", "-q", "origin", "master")
    _, h1 = git("rev-parse", "HEAD")
    _, h2 = git("rev-parse", "origin/master")
    shutil.move(str(STATE), str(LOGS / ("%s_done_%s.json" % (stamp(), t["id"]))))
    q = [i for i in load_queue() if i != t["id"]]
    QUEUE.write_text(json.dumps(q), encoding="utf-8")
    print("[DONE] HEAD=%s push_exit=%d origin_match=%s" % (h1.strip()[:7], rc, h1.strip() == h2.strip()))
    if q:
        print("  次（選択済み）: %s。[1] で窓を開いて確かめてから始めます" % " → ".join(q))
    else:
        try:
            n = find_task()
            print("  次の未完了: %s %s（%s）" % (n["id"], n["title"], n["kind"]))
        except SystemExit as e:
            print("  " + str(e))


def step_selftest():
    """Check the checks: each has a case that must be caught (a check that cannot fail proves nothing)."""
    bad = []
    a, nd = defs('def f():\n    """why"""\n\n\ndef g():\n    pass\n\n\nclass C:\n    def test_x(self):\n        pass\n')
    if a != {"f", "g", "C", "C.test_x"}:
        bad.append("defs all %s" % sorted(a))
    if nd != {"g", "C", "C.test_x"}:
        bad.append("defs nodoc %s" % sorted(nd))
    full_rec = "## 2026-12-13 TASK-01 t\n- 日付: 2026-12-13\n- 意図: a\n- 教訓: なし\n"
    if record_missing(full_rec):
        bad.append("record full case")
    if record_missing(full_rec.replace("- 日付: 2026-12-13", "- 日付: 今日")) != ["日付（YYYY-MM-DD）"]:
        bad.append("record no date")
    if record_missing(full_rec.replace("- 意図: a", "- 意図:")) != ["意図"]:
        bad.append("record empty intent")
    if record_missing(full_rec.replace("- 教訓: なし", "- 教訓: …（なければ「なし」）")) != ["教訓"]:
        bad.append("record template lesson")
    if record_missing("2026-12-13 意図 教訓") != ["日付（YYYY-MM-DD）", "意図", "教訓"]:
        bad.append("record words only")
    one = {"test_a.C.test_x"}
    if not any("1本もない" in x for x in red_problems({"test_a"}, set(), [], {"test_a"}, "No module named 'pytest'", set())):
        bad.append("red zero tests")
    if red_problems({"test_a"}, one, [], {"test_a.C.test_x"}, "", set()):
        bad.append("red normal case")
    if not any("1本も落ちない" in x for x in red_problems({"test_a"}, one, [], set(), "", set())):
        bad.append("red not failing")
    if not any("クラスの外" in x for x in red_problems({"test_a"}, one, ["test_a.py: test_y"], {"test_a.C.test_x"}, "", set())):
        bad.append("red top-level")
    if not any("既存" in x for x in red_problems({"test_a"}, one, [], {"test_a.C.test_x", "test_old.C.t"}, "", set())):
        bad.append("red old fail")
    probe = Path(tempfile.mkdtemp(dir=LOGS))
    try:
        (probe / "test_probe_a.py").write_text("import nonexist_probe_zz\n", encoding="utf-8")
        (probe / "test_probe_b.py").write_text("import unittest\n\n\nclass C(unittest.TestCase):\n    def test_fail(self):\n        self.assertEqual(1, 2)\n\n    def test_pass(self):\n        pass\n", encoding="utf-8")
        ran, code, out, found = run_tests(probe)
        fails = failed_ids(found)
        if ran != 3 or code == 0 or fails != {"test_probe_a", "test_probe_b.C.test_fail"}:
            bad.append("probe run ran=%d code=%d fails=%s" % (ran, code, sorted(fails)))
        st2 = {"test_probe_a", "test_probe_b"}
        ids2 = {"test_probe_b.C.test_fail", "test_probe_b.C.test_pass"}
        if not any("読み込みエラー" in x for x in red_problems(st2, ids2, [], fails, out, set())):
            bad.append("probe import error not caught")
        if red_problems(st2, ids2, [], fails, out, {"nonexist_probe_zz"}):
            bad.append("probe new module not accepted")
    finally:
        shutil.rmtree(probe, ignore_errors=True)
    hdr = "# === FILE: companion/x.py ===\n"
    code_ok = 'def f():\n    """why"""\n    return 1\n'
    want = [("companion/x.py", code_ok)]
    if blocks("```python\n" + hdr + code_ok + "```\n") != want:
        bad.append("blocks fenced")
    if blocks("\ufeff" + hdr + code_ok) != want:
        bad.append("blocks bare")
    if blocks((hdr + code_ok).replace("\n", "\r\n")) != want:
        bad.append("blocks bare crlf")
    for junk in ("以上です。\n", "以上です\n", "This adds f.\n"):
        if blocks(hdr + code_ok + "\n" + junk):
            bad.append("blocks bare prose %r" % junk)
    if blocks("以下が全文です。\n" + hdr + code_ok):
        bad.append("blocks bare no header")
    if blocks(hdr + code_ok + "```\n"):
        bad.append("blocks bare stray fence")
    ts = all_tasks()
    if not ts:
        bad.append("no tasks")
    print("SELFTEST %s tasks=%d" % ("OK" if not bad else "NG: " + "; ".join(bad), len(ts)))


if __name__ == "__main__":
    for d in (LOGS, BAK):
        d.mkdir(parents=True, exist_ok=True)
    steps = {"0": step0, "1": step1, "2": step2, "3": step3, "4": step4, "5": step5, "t": step_selftest}
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg not in steps:
        raise SystemExit("usage: runner.py 0-5 | t")
    steps[arg]()
