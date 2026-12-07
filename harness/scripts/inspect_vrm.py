"""inspect_vrm — VRMファイルの自動検査

目的:
    SPEC-UI-072 の「差し替え時に自動検査する」を、画面を出さずに実行できる形にする。
    REF-VRM-001 の「実測」欄（ポリゴン数・表情・ボーン）を、この1コマンドで埋める。

意図:
    three.js / three-vrm を使わず、GLBのJSONチャンクだけを読む純Pythonにしてある。
    理由は3つ:
      1. ブラウザを立てずに済む（Windowsの素のPythonで動く）
      2. ノードの走査をしないので、数万ノードのモデルでも一瞬で終わる
      3. Rustへ移すとき、移植先が「JSONを読むだけ」になり、移植の合格条件が明確になる
    判定を OK / WARN / NG の3値にしたのは、「登録はできるが既定にはできない」という
    中間状態が仕様にあるため（SPEC-UI-072）。2値にすると、その状態を表現できない。

前提:
    - 入力は .vrm（中身はGLB。先頭4バイトが "glTF"）
    - VRM 0.x と 1.0 の両方を読む。プリセット名が違うので別テーブルで持つ

参照:
    SPEC-CHAR-004 v1.13 SPEC-UI-072 / SPEC-UI-052 / REF-VRM-001
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

# VRM標準人間骨格のうち、モーション資産が依存する必須ボーン（SPEC-UI-052）
# モーション資産が依存する必須ボーン（SPEC-UI-052）。
# なぜ16本に絞るか: 指・目・肩の補助ボーンまで要求すると、フリーVRMの大半が
# 不合格になる。モーションが実際に使う骨だけを必須にし、残りは警告にしない。
REQUIRED_BONES = [
    "hips", "spine", "neck", "head",
    "leftUpperArm", "leftLowerArm", "leftHand",
    "rightUpperArm", "rightLowerArm", "rightHand",
    "leftUpperLeg", "leftLowerLeg", "leftFoot",
    "rightUpperLeg", "rightLowerLeg", "rightFoot",
]

# 表情の必須ライン（REF-VRM-001）: 瞬き・口パク・笑顔
# 表情の必須ライン（REF-VRM-001）: 瞬き・口パク・笑顔。
# 0.x と 1.0 でプリセット名が違う（a/aa、joy/happy）ため、版ごとに持つ。
REQUIRED_EXPRESSIONS = {
    "0.x": {"blink", "a", "joy"},
    "1.0": {"blink", "aa", "happy"},
}

# 0.x と 1.0 でプリセット名が違うので、意味でまとめて対応させる
# 意味 → 実際のプリセット名の候補。版をまたいで同じ意味として扱うための表。
EXPRESSION_ALIASES = {
    "blink": {"blink", "blink_l", "blink_r"},
    "aa": {"a", "aa", "A", "aa_l", "aa_r"},
    "joy": {"joy", "happy", "fun"},
}


def read_glb_json(path: Path) -> dict:
    """GLBのヘッダと最初のJSONチャンクを読む。

    意図:
        バイナリチャンク（メッシュ本体）は読まない。検査に必要なのは
        humanoid / expressions / accessors のメタ情報だけで、数十MBの読み込みを
        避けられる。読む量を最小にすることが、この関数の存在理由。

    Args:
        path: .vrm / .glb のパス。

    Returns:
        glTF JSON（dict）。

    Raises:
        ValueError: GLBでない、または最初のチャンクがJSONでない。

    See:
        glTF 2.0 のバイナリ形式（GLB）仕様
    """
    with path.open("rb") as f:
        magic = f.read(4)
        if magic != b"glTF":
            raise ValueError("GLB ではありません（先頭が glTF でない）")
        _version, _length = struct.unpack("<II", f.read(8))
        chunk_len, chunk_type = struct.unpack("<II", f.read(8))
        if chunk_type != 0x4E4F534A:  # 'JSON'
            raise ValueError("最初のチャンクが JSON ではありません")
        raw = f.read(chunk_len)
    return json.loads(raw.decode("utf-8-sig"))


def detect_version(gltf: dict) -> str:
    """VRMの版を判定する。

    意図:
        拡張の名前で判定する（1.0 は VRMC_vrm、0.x は VRM）。バージョン文字列を
        探すより確実で、片方しか無いファイルでも取り違えない。

    Args:
        gltf: glTF JSON。

    Returns:
        "1.0" / "0.x" / "unknown"。

    See:
        SPEC-UI-072（VRM版の判別）
    """
    ext = gltf.get("extensions") or {}
    if "VRMC_vrm" in ext:
        return "1.0"
    if "VRM" in ext:
        return "0.x"
    return "unknown"


def collect_bones(gltf: dict, version: str) -> set[str]:
    """ヒューマノイドのボーン名を集める。

    意図:
        0.x は配列（bone キー）、1.0 は辞書（キーがボーン名）と構造が違う。
        この差を1箇所に閉じ込め、呼び出し側に版の分岐を持ち込まない。

    Args:
        gltf: glTF JSON。
        version: detect_version() の戻り値。

    Returns:
        ボーン名の集合（見つからなければ空）。

    See:
        SPEC-UI-052（骨格の統一） / SPEC-UI-072（自動検査）
    """
    ext = gltf.get("extensions") or {}
    if version == "1.0":
        human = (((ext.get("VRMC_vrm") or {}).get("humanoid") or {}).get("humanBones") or {})
        return set(human.keys())
    if version == "0.x":
        human = (((ext.get("VRM") or {}).get("humanoid") or {}).get("humanBones") or [])
        # 0.x は [{"bone": "hips", "node": 0}, ...] の配列
        names = set()
        for item in human:
            if isinstance(item, dict) and "bone" in item:
                names.add(item["bone"])
        return names
    return set()


def collect_expressions(gltf: dict, version: str) -> set[str]:
    """表情（ブレンドシェイプ）のプリセット名を集める。

    意図:
        0.x は blendShapeGroups の配列で presetName を見る。1.0 は
        expressions.preset のキーがそのまま名前。名寄せは呼び出し側で行う。

    Args:
        gltf: glTF JSON。
        version: detect_version() の戻り値。

    Returns:
        プリセット名の集合。

    See:
        REF-VRM-001（表情の必須ライン） / SPEC-UI-072
    """
    ext = gltf.get("extensions") or {}
    if version == "1.0":
        preset = (((ext.get("VRMC_vrm") or {}).get("expressions") or {}).get("preset") or {})
        return set(preset.keys())
    if version == "0.x":
        groups = (((ext.get("VRM") or {}).get("blendShapeMaster") or {}).get("blendShapeGroups") or [])
        names = set()
        for g in groups:
            if isinstance(g, dict):
                if g.get("presetName"):
                    names.add(g["presetName"])
                elif g.get("name"):
                    names.add(g["name"])
        return names
    return set()


def count_polygons(gltf: dict) -> int:
    """三角形の数を数える。

    意図:
        index の要素数を3で割る（index は頂点番号の並びなので、3つで1三角形）。
        index が無いプリミティブは POSITION の頂点数で代用する。厳密な面数ではなく
        「重さの目安」が目的なので、この精度で足りる。

    Args:
        gltf: glTF JSON。

    Returns:
        三角形数（概算）。

    See:
        REF-VRM-001（ポリゴン数の実測ルール）
    """
    accessors = gltf.get("accessors") or []
    total = 0
    for mesh in gltf.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            idx = prim.get("indices")
            if idx is not None and idx < len(accessors):
                total += int(accessors[idx].get("count", 0))
            else:
                attrs = prim.get("attributes") or {}
                pos = attrs.get("POSITION")
                if pos is not None and pos < len(accessors):
                    total += int(accessors[pos].get("count", 0))
    return total // 3


def inspect(path: Path, max_polygons: int = 200_000) -> dict:
    """1ファイルを検査して合否を返す。

    意図:
        NG（登録不可）と WARN（登録可・既定不可）を分けているのは、仕様が
        「テスト用には使えるが既定キャラにはできない」状態を要求しているため。
        全部NGにすると試作モデルで開発できず、全部OKにすると破綻したモデルが
        既定になる。

    Args:
        path: .vrm のパス。
        max_polygons: 警告を出す三角形数の上限。常駐アプリの目安として20万。

    Returns:
        dict。verdict（OK/WARN/NG）、vrm_version、bones_missing、expressions、
        expressions_missing、polygons、reasons を含む。

    See:
        SPEC-UI-072
    """
    gltf = read_glb_json(path)
    version = detect_version(gltf)
    bones = collect_bones(gltf, version)
    exprs = collect_expressions(gltf, version)
    polys = count_polygons(gltf)

    missing_bones = [b for b in REQUIRED_BONES if b not in bones]
    need = REQUIRED_EXPRESSIONS.get(version, set())
    missing_expr = []
    for semantic in ("blink", "aa", "joy"):
        aliases = EXPRESSION_ALIASES[semantic]
        if not (exprs & aliases) and aliases & need or (exprs and not (exprs & aliases)):
            missing_expr.append(semantic)
    if not exprs:
        missing_expr = ["blink", "aa", "joy"]

    reasons = []
    verdict = "OK"

    if version == "unknown":
        verdict = "NG"
        reasons.append("VRM拡張が見つからない（VRM 0.x / 1.0 のどちらでもない）")
    if missing_bones:
        verdict = "NG"
        reasons.append(f"必須ボーン欠落: {', '.join(missing_bones)}")
    if missing_expr:
        verdict = "WARN" if verdict != "NG" else "NG"
        reasons.append(f"表情が無い: {', '.join(missing_expr)}（手作業で追加が要る）")
    if polys > max_polygons:
        if verdict == "OK":
            verdict = "WARN"
        reasons.append(f"ポリゴン過多: {polys:,}（{max_polygons:,} 超。常駐で重い）")
    if polys == 0:
        if verdict == "OK":
            verdict = "WARN"
        reasons.append("メッシュが読めない（ポリゴン数 0）")

    return {
        "file": str(path),
        "vrm_version": version,
        "verdict": verdict,
        "bones_found": len(bones),
        "bones_missing": missing_bones,
        "expressions": sorted(exprs),
        "expressions_missing": missing_expr,
        "polygons": polys,
        "reasons": reasons,
    }


def main(argv: list[str] | None = None) -> int:
    """コマンドライン入口。

    意図:
        終了コードを OK=0 / WARN=1 / NG=2 にしている。バッチ（複数ファイル）で
        一番悪い結果を返すので、スクリプトから「1体でもNGがあるか」を判定できる。

    Args:
        argv: 引数（未指定なら sys.argv）。

    Returns:
        終了コード（0/1/2）。

    See:
        TEST-COMFY-001 / REF-VRM-001
    """
    ap = argparse.ArgumentParser(description="VRM の自動検査（SPEC-UI-072）")
    ap.add_argument("files", nargs="+", help=".vrm / .glb のパス")
    ap.add_argument("--json", action="store_true", help="JSON で出す")
    ap.add_argument("--max-polygons", type=int, default=200_000,
                    help="警告を出すポリゴン数の上限（既定 200000）")
    args = ap.parse_args(argv)

    worst = 0
    for f in args.files:
        p = Path(f)
        try:
            r = inspect(p, args.max_polygons)
        except Exception as e:  # noqa: BLE001
            r = {"file": str(p), "verdict": "NG", "reasons": [f"読めない: {e}"]}
        if args.json:
            print(json.dumps(r, ensure_ascii=False, indent=2))
        else:
            print(f"[{r['verdict']}] {p.name}")
            if r.get("vrm_version"):
                print(f"  VRM {r['vrm_version']} / ポリゴン {r['polygons']:,} / "
                      f"ボーン {r.get('bones_found', 0)}")
            if r.get("expressions"):
                print(f"  表情: {', '.join(r['expressions'])}")
            for reason in r["reasons"]:
                print(f"  - {reason}")
        worst = max(worst, {"OK": 0, "WARN": 1, "NG": 2}[r["verdict"]])
    return 0 if worst == 0 else (1 if worst == 1 else 2)


if __name__ == "__main__":
    sys.exit(main())
