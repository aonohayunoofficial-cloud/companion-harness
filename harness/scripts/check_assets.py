"""check_assets — 本物の素材がどこまで入ったかを1画面で出す。

意図: 「入れたつもりで入っていない」を防ぐ。VRM・面テクスチャ・家財を同じ表で見る。
See: ASSET-INTAKE.md
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from harness.ui import surface_slots as ss  # noqa: E402


def main() -> None:
    surf = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "harness/ui/screens/assets/surfaces"
    print("== 面テクスチャ ==")
    tex = ss.scan(surf)
    print(ss.report(tex))
    print(f"\n置き場所: {surf}")

    print("\n== VRM ==")
    av = Path("A:/workspace/avatars")
    found = sorted(p.name for p in av.glob("*.vrm")) if av.exists() else []
    print(f"{av}: {'、'.join(found) if found else '（この環境からは見えません。Windows 側で確認）'}")

    print("\n== 家財 ==")
    props = ROOT / "harness/ui/screens/assets/props"
    files = sorted(p.name for p in props.glob("*") if p.is_file()) if props.exists() else []
    print(f"{props}: {'、'.join(files) if files else '（空。手続き生成のまま）'}")


if __name__ == "__main__":
    main()
