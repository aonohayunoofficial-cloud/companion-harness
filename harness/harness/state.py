# harness.state — current.json の読み書き（検収3: 再起動後の復元に使う）
# 参照: SPEC-BASE-001（A:\state\current.json）/ IMPL-STEP2-001 手順7-0b
import json
import os
from . import config


def load() -> dict:
    """current.json を読む。無ければ空 dict（最初の起動時）。"""
    if not os.path.exists(config.FILE_STATE):
        return {}
    with open(config.FILE_STATE, "r", encoding="utf-8") as f:
        return json.load(f)


def save(state: dict) -> None:
    """current.json を保存（ディレクトリが無ければ作る。相対パスでも安全に）。"""
    d = os.path.dirname(config.FILE_STATE)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(config.FILE_STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def apply_pre_setup(pre_state) -> dict:
    """課題開始時: pre_setup.state（YAML）があれば current.json に書いて返す。
    null なら既存 state を壊さずそのまま返す（課題2/4の判定材料になる）。"""
    if pre_state is None:
        return load()
    save(pre_state)
    return pre_state
