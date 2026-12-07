"""check_js — ビルドした HTML のモジュールを構文検査する。

目的:
    生成した HTML の中の `<script type="module">` を node に構文検査させ、
    「変数の二重宣言」「import の書き間違い」でモジュール全体が止まる事故を、
    画面を撮る前に止める。

意図:
    v0.29 で `const SURF` が二重宣言になり、画面が真っ暗のまま1時間使った。
    撮影で気づくのではなく、ビルドの直後に1秒で気づけるようにする。

前提:
    - node が PATH にある（この環境には入っている）
    - 構文だけを見る。import 先の解決はしない（それでも二重宣言は捕まる）

参照:
    IMPL-UI-110 / CONV-CODE-001
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path


def modules_in(html: str) -> list[str]:
    """HTML から `type="module"` のスクリプト本文を順に取り出す。See main()."""
    pat = re.compile(r'<script[^>]*type="module"[^>]*>(.*?)</script>', re.S)
    return [m.group(1) for m in pat.finditer(html)]


def check(path: Path) -> int:
    """1ファイルを検査し、落ちた本文のエラー行を出す。戻り値は落ちた本数。See main()."""
    if not path.exists():
        print(f"  NG  {path}（無い）")
        return 1
    bad = 0
    for i, src in enumerate(modules_in(path.read_text(encoding="utf-8"))):
        with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False, encoding="utf-8") as f:
            f.write(src)
            tmp = f.name
        r = subprocess.run(["node", "--check", tmp], capture_output=True, text=True)
        Path(tmp).unlink(missing_ok=True)
        if r.returncode == 0:
            print(f"  ok  {path.name} module#{i + 1}（{len(src.splitlines())}行）")
        else:
            bad += 1
            print(f"  NG  {path.name} module#{i + 1}")
            for line in (r.stderr or "").strip().splitlines()[:4]:
                print("      " + line)
    return bad


def main() -> None:
    """引数の HTML を検査し、落ちたら終了コード1。See IMPL-UI-110."""
    targets = [Path(a) for a in sys.argv[1:]] or [
        Path("harness/ui/screens/shell_v3.html"),
        Path("harness/ui/screens/voice_settings.html"),
        Path("harness/ui/screens/vrm_settings.html"),
    ]
    total = sum(check(t) for t in targets)
    print(f"\n{len(targets)}ファイル / 失敗 {total}")
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
