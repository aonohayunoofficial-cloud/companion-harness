"""line_engine — セリフ抽選の参照実装

目的:
    仕様（SPEC-UI-013/073/078/078-A）の判定を、UIを動かさずに検証できる形にする。
    「👍を押し続けたらどうなるか」を、実機を待たずに数値で出せるようにする。

意図:
    Pythonで書いたのは、この層が「実測と試行錯誤」の対象だから。Rustへ移す可能性は
    残っているが、移すときの合格条件として本ファイルのテスト16本を使う。そのため
    処理を1ファイルに閉じ、外部依存をゼロにしてある（standard library のみ）。
    クラスを Line / LineBook / DrawEngine に割ったのは、保存（状態）と抽選（規則）を
    分けるため。仕様変更で触るのは DrawEngine だけで済む。

前提:
    - 台本の行IDは SPEC-CHAR-004A と一致する
    - 保存先は A:\\state\\line_stats.json（SPEC-UI-078）
    - 抽選の順序は「抑制 → 直前除外 → 窓 → 重み付き」。この順序は仕様で固定

参照:
    SPEC-CHAR-004 v1.13 §2 / SPEC-UI-013 / 073 / 078 / 078-A
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

# レベル → 抽選の重み（SPEC-UI-078）
# レベル → 抽選の重み（SPEC-UI-078）。
# なぜ 1.6 : 0.6（2.67倍）に抑えるか: ここを大きくすると「全員👎→1本👍」で
# その1本が固定され、抽選でなくなる。2.67倍なら10本のタグで18%前後に収まる。
LEVEL_WEIGHT = {0: 0.0, 1: 0.6, 2: 0.8, 3: 1.0, 4: 1.6, 5: 2.5}

DEFAULT_LEVEL = 3      # 既定。減衰の戻り先であり、👍👎の起点
MIN_LEVEL = 1          # 👎 の下限。0 にはならない（0は明示抑制だけが作れる）
MAX_AUTO_LEVEL = 4     # 👍 の上限。5 は設定画面の手動のみ
MANUAL_MAX_LEVEL = 5   # 手動固定。窓ルールの対象外にするための目印

# 窓ルール（SPEC-UI-078-A）
# 窓ルール（SPEC-UI-078-A）。(窓の幅, 同じパターンの上限)
# なぜ本数で変えるか: 2本しかないタグに「5回中2回」を課すと、ほぼ交互に固定される。
# 3本未満は3回中2回が上限（それ以上は本数を増やすしかない）。
WINDOW_BIG = (5, 2)    # タグの本数 >= 4
WINDOW_SMALL = (3, 2)  # タグの本数 2..3


@dataclass
class Line:
    """台本1本ぶんのセリフと、その抽選状態。

    意図:
        セリフ本文と抽選状態を同じ構造体に入れている。分けると「台本を差し替えたのに
        レベルだけ残る」事故が起きるため、IDで1対1に保つ。
        last_spoken_seq は時刻ではなく通し番号にした。時刻だと時計の巻き戻しや
        タイムゾーンで壊れるが、番号なら単調増加が保証される。

    Attributes:
        id: 台本の行ID。SPEC-CHAR-004A と一致させる（音声ファイル名の元）。
        text: 表示・実況に使う本文。コピーにもこの文字列をそのまま使う。
        tag: 段階・状態のタグ。空文字は「汎用」（全滅時の最後の砦）。
        level: 0〜5。0は明示抑制のみ、5は手動固定のみ。
        last_spoken_seq: 最後に喋った通し番号。0 は未発話。

    See:
        SPEC-UI-078 / SPEC-UI-013
    """
    id: str
    text: str
    tag: str = ""              # 段階・状態のタグ。空は汎用（最後の砦）
    level: int = DEFAULT_LEVEL
    last_spoken_seq: int = 0   # 最後に喋った通し番号（0 は未発話）


@dataclass
class LineBook:
    """タグごとのセリフ束と、その履歴。

    意図:
        窓（履歴）をタグ単位で持つのは、段階をまたいで数えると「下書きの偏り」が
        「色の段階」の抽選に漏れ出すため。履歴は20件で切る（窓は最大5件なので十分）。

    See:
        SPEC-UI-078-A（窓ルール）
    """
    lines: dict[str, Line] = field(default_factory=dict)
    # tag -> 直近に喋った id の並び（新しい順ではなく古い順で持つ）
    history: dict[str, list[str]] = field(default_factory=dict)
    _seq: int = 0

    def add(self, line: Line) -> None:
        """セリフを束に加える。

        Args:
            line: 追加する1本。同じIDがあれば上書きされる。

        意図:
            IDをキーにした辞書にしているのは、台本を差し替えたときに同じセリフの
            レベルを引き継ぐため。リストにすると並び順でしか引けず、1行足すだけで
            全員のレベルがずれる。

        See:
            SPEC-UI-012（表の持ち方）
        """
        self.lines[line.id] = line

    def by_tag(self, tag: str) -> list[Line]:
        """タグに属するセリフを返す。

        Args:
            tag: 段階・状態のタグ。

        Returns:
            該当するセリフのリスト（順序は登録順）。

        意図:
            タグをキーにした辞書にしていないのは、1本を複数タグに属させたくなる
            （段階をまたいで文言を共有する）ため。仕様がそれを許しているので、
            検索で引く形を残す。

        See:
            SPEC-UI-071（段階間で文言を共有してよい）
        """
        return [ln for ln in self.lines.values() if ln.tag == tag]

    def fallback(self) -> list[Line]:
        """タグなしの汎用セリフを返す。

        意図:
            タグ側が全滅（全パターン明示抑制）しても無音にしないための最後の砦。
            「無音は失敗」という優先順位を、データ構造の側で担保している。

        Returns:
            汎用セリフ。無ければ空リスト（呼び出し側が強制抽選に落ちる）。

        See:
            SPEC-UI-078「抽選が空にならない保証」
        """
        return [ln for ln in self.lines.values() if ln.tag == ""]

    # ---- レベルの操作（SPEC-UI-078） -------------------------------------
    def thumb_up(self, line_id: str) -> int:
        """👍 を受けたときのレベル更新。

        意図:
            掛け算（×1.5）ではなく1段階の加算にしたのは、押すたびに効き方が変わると
            利用者が挙動を読めなくなるため。上限を4にしているのは、5（毎回出す）を
            利用者の明示（設定画面）だけに予約するため。抑制中（0）に👍が付いた場合は
            抑制を解いて3に戻す（押した意思の方が新しい）。

        Args:
            line_id: 台本の行ID。SPEC-CHAR-004A と一致している必要がある。

        Returns:
            更新後のレベル（1〜4。抑制から復帰した場合は3）。

        Raises:
            KeyError: 未知の行ID。呼び出し側の不具合なので握りつぶさない。

        See:
            SPEC-UI-078
        """
        ln = self.lines[line_id]
        if ln.level == 0:
            # 明示抑制中のものに 👍 が付いたら、抑制を解いて 3 に戻す
            ln.level = DEFAULT_LEVEL
            return ln.level
        ln.level = min(ln.level + 1, MAX_AUTO_LEVEL)
        return ln.level

    def thumb_down(self, line_id: str) -> int:
        """👎 を受けたときのレベル更新。

        意図:
            1で止めるのは、0（抽選からの除外）を👍👎で作らないため。除外は利用者の
            明示（「それやめて」）だけに限定する。自動で0まで落ちると、押し間違いで
            セリフが永久に出なくなる。

        Args:
            line_id: 台本の行ID。

        Returns:
            更新後のレベル（1〜3。抑制中は0のまま）。

        Raises:
            KeyError: 未知の行ID。

        See:
            SPEC-UI-078 / SPEC-UI-073
        """
        ln = self.lines[line_id]
        if ln.level == 0:
            return 0
        ln.level = max(ln.level - 1, MIN_LEVEL)
        return ln.level

    def suppress(self, line_id: str) -> None:
        """明示の「それやめて」を受けて抽選から外す（レベル0）。

        意図:
            0を作れる経路をここ1箇所に閉じている。👍👎からも減衰からも0にできない
            ようにすることで、「出なくなった理由」が常に説明可能になる。

        Args:
            line_id: 対象の行ID。

        See:
            SPEC-UI-073
        """
        self.lines[line_id].level = 0

    def fix(self, line_id: str) -> None:
        """設定画面での手動固定（レベル5）。

        意図:
            5は「窓ルールの対象外」という意味も持つ。利用者が明示的に固定したものを
            窓で弾くと、設定した意味が消えるため。

        Args:
            line_id: 対象の行ID。

        See:
            SPEC-UI-078「レベル5は窓ルールの対象外」
        """
        self.lines[line_id].level = MANUAL_MAX_LEVEL

    def restore(self, line_id: str) -> None:
        """設定画面から既定（レベル3）へ戻す。

        Args:
            line_id: 対象の行ID。

        意図:
            復帰先を3（既定）に固定している。元の値に戻す方式にすると「復帰」を
            押すたびに結果が変わり、利用者が結果を予測できない。

        See:
            SPEC-UI-073「復帰」
        """
        self.lines[line_id].level = DEFAULT_LEVEL

    def decay(self, days_since_last: dict[str, int], days: int = 30) -> list[str]:
        """長く触られていないセリフのレベルを1段階だけ3に近づける。

        意図:
            一度きりの👎で永久に順位が下がるのを防ぐ。ただし一気に戻すと、また同じ
            偏りが出るので1段階に限る。5（手動固定）と0（明示抑制）は動かさない
            — どちらも利用者の明示であり、時間で薄めてよいものではない。

        Args:
            days_since_last: 行ID → 最終操作からの経過日数。
            days: 減衰を始める日数（既定30日）。

        Returns:
            変更した行IDのリスト（ログとテスト用）。

        See:
            SPEC-UI-078「減衰」
        """
        changed = []
        for ln in self.lines.values():
            if ln.level in (0, MANUAL_MAX_LEVEL):
                continue
            if days_since_last.get(ln.id, 0) < days:
                continue
            if ln.level > DEFAULT_LEVEL:
                ln.level -= 1
                changed.append(ln.id)
            elif ln.level < DEFAULT_LEVEL:
                ln.level += 1
                changed.append(ln.id)
        return changed


class DrawEngine:
    """抽選の本体。

    意図:
        規則を「剥がせる順番」で並べている（抑制 → 直前除外 → 窓 → 重み）。
        各段で候補が空になったら、その段の規則だけを解除して先へ進む。こうしないと
        「規則を足すほど無音が増える」構造になり、機能を足せなくなる。

    前提:
        LineBook と1対1。1つの束に対して複数のエンジンを作らない（履歴が二重になる）。

    See:
        SPEC-UI-078 / 078-A
    """

    def __init__(self, book: LineBook, rng: random.Random | None = None):
        """エンジンを作る。

        Args:
            book: 抽選対象の束。
            rng: 乱数。テストで固定するために外から渡せるようにしてある。
        """
        self.book = book
        self.rng = rng or random.Random()

    # ---- 窓ルール --------------------------------------------------------
    def _window_blocked(self, tag: str, pool: list[Line]) -> set[str]:
        """窓ルールで今回は出せない行IDを返す。

        意図:
            「全部塞がったら窓ルールを諦める」判断をここに閉じている。呼び出し側で
            条件分岐すると、同じ判断が2箇所に増えて食い違う。

        Args:
            tag: 対象タグ（履歴のキー）。
            pool: レベル0を除いた候補。

        Returns:
            今回出さない行IDの集合。空なら制限なし。

        See:
            SPEC-UI-078-A「窓ルール」
        """
        n = len(pool)
        if n >= 4:
            size, limit = WINDOW_BIG
        elif n >= 2:
            size, limit = WINDOW_SMALL
        else:
            return set()
        recent = self.book.history.get(tag, [])[-size:]
        counts: dict[str, int] = {}
        for rid in recent:
            counts[rid] = counts.get(rid, 0) + 1
        blocked = {rid for rid, c in counts.items() if c >= limit}
        # レベル5（手動固定）は窓ルールの対象外
        blocked = {rid for rid in blocked if self.book.lines[rid].level != MANUAL_MAX_LEVEL}
        # 全部塞がるなら窓ルールを解除する（無音回避が最優先）
        if len(blocked) >= len([ln for ln in pool if ln.level > 0]):
            return set()
        return blocked

    def candidates(self, tag: str) -> tuple[list[Line], str]:
        """抽選の候補と、諦めた規則の名前を返す。

        意図:
            諦めた規則を戻り値で返すのは、テストとログで「無音を避けるために何を
            犠牲にしたか」を追えるようにするため。握りつぶすと、偏りの原因が
            分からなくなる。

        Args:
            tag: 対象タグ。未知のタグは汎用セリフに落ちる。

        Returns:
            (候補リスト, 注記)。注記は "normal" / "exclusion_released" /
            "window_released" / "fallback(no_tag)" / "fallback(all_suppressed)" /
            "forced(all_suppressed)" のいずれか。

        See:
            SPEC-UI-013（直前除外） / SPEC-UI-078（無音の禁止）
        """
        pool = self.book.by_tag(tag)
        notes = []
        if not pool:
            fb = self.book.fallback()
            return fb, "fallback(no_tag)"

        # 1) レベル0（明示抑制）を除く。全滅なら汎用1本へ
        alive = [ln for ln in pool if ln.level > 0]
        if not alive:
            fb = self.book.fallback()
            if fb:
                return fb, "fallback(all_suppressed)"
            # 汎用も無い場合はやむを得ず全滅した束から出す（無音にしない）
            return pool, "forced(all_suppressed)"

        # 2) 直前除外（SPEC-UI-013）
        last = pool[0].last_spoken_seq
        newest = max(pool, key=lambda x: x.last_spoken_seq)
        if newest.last_spoken_seq > 0:
            after_excl = [ln for ln in alive if ln.id != newest.id]
            if after_excl:
                alive = after_excl
            else:
                notes.append("exclusion_released")

        # 3) 窓ルール（SPEC-UI-078-A）
        blocked = self._window_blocked(tag, alive)
        if blocked:
            after_win = [ln for ln in alive if ln.id not in blocked]
            if after_win:
                alive = after_win
            else:
                notes.append("window_released")

        return alive, "+".join(notes) if notes else "normal"

    def draw(self, tag: str) -> tuple[Line | None, str]:
        """1本を抽選して、履歴を更新する。

        意図:
            重みが全て0になった場合に一様抽選へ落とすのは、設定の組み合わせで
            「全員レベル0相当」になったときの最後の逃げ道。ここを例外にすると
            アプリが止まる。

        Args:
            tag: 対象タグ。

        Returns:
            (選ばれたセリフ, 注記)。候補が皆無なら (None, 注記)。

        See:
            SPEC-UI-078（重み付き抽選） / SPEC-UI-078-A（窓ルール）
        """
        pool, note = self.candidates(tag)
        if not pool:
            return None, note
        weights = [LEVEL_WEIGHT[max(ln.level, 0)] for ln in pool]
        if sum(weights) <= 0:
            weights = [1.0] * len(pool)
        picked = self.rng.choices(pool, weights=weights, k=1)[0]
        self._commit(tag, picked)
        return picked, note

    def _commit(self, tag: str, picked: Line) -> None:
        """選ばれたセリフを履歴に記録する。

        Args:
            tag: 履歴のキー（空タグなら実際のタグを使う）。
            picked: 選ばれたセリフ。
        """
        self.book._seq += 1
        picked.last_spoken_seq = self.book._seq
        key = tag or picked.tag
        hist = self.book.history.setdefault(key, [])
        hist.append(picked.id)
        if len(hist) > 20:
            del hist[:-20]

    # ---- 永続化 ----------------------------------------------------------
    def dump(self, path: str | Path) -> None:
        """状態をJSONへ保存する。

        意図:
            YAMLではなくJSONにしているのは、プログラムが書き戻すため。YAMLは
            手で編集する台本・設定に使い、状態はJSONに分ける（人が触らない）。

        Args:
            path: 保存先。既定は A:\\state\\line_stats.json。

        意図:
            ensure_ascii=False にしているのは、台本の本文をそのまま読める形で
            残すため。設定画面で「なぜ出なくなったか」を人が追うときに効く。

        See:
            SPEC-UI-073（抑制の永続化）
        """
        data = {
            "seq": self.book._seq,
            "lines": {
                ln.id: {"text": ln.text, "tag": ln.tag, "level": ln.level,
                        "last_spoken_seq": ln.last_spoken_seq}
                for ln in self.book.lines.values()
            },
            "history": self.book.history,
        }
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2),
                              encoding="utf-8")

    @staticmethod
    def load(path: str | Path) -> tuple["LineBook", "DrawEngine"]:
        """保存した状態を読み戻す。

        Args:
            path: dump() で書いたJSON。

        Returns:
            (束, エンジン)。履歴と通し番号も復元する。

        意図:
            通し番号まで戻すのは、再起動をまたいで「直前除外」を効かせるため。
            0に戻すと、再起動直後に同じセリフが2回続く。

        See:
            SPEC-UI-013（直前除外）
        """
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        book = LineBook()
        for lid, d in data["lines"].items():
            book.add(Line(id=lid, text=d["text"], tag=d["tag"],
                          level=d["level"], last_spoken_seq=d.get("last_spoken_seq", 0)))
        book.history = {k: list(v) for k, v in data.get("history", {}).items()}
        book._seq = data.get("seq", 0)
        return book, DrawEngine(book)


def load_from_yaml(path: str | Path) -> LineBook:
    """台本YAMLから束を作る。

    意図:
        台本（SPEC-CHAR-004A）と設定をYAMLに置き、コードに文言を埋め込まない。
        文言の修正がコード変更になると、TTSの再生成とテストが毎回ついてくる。

    Args:
        path: 台本YAML。`blocks[].tag` と `blocks[].lines[].{id,text}`、
             `fallback[].{id,text}` を読む。

    Returns:
        レベル3で初期化された束。

    See:
        SPEC-CHAR-004A
    """
    import yaml
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    book = LineBook()
    for block in raw.get("blocks", []):
        tag = block.get("tag", "")
        for item in block.get("lines", []):
            book.add(Line(id=item["id"], text=item["text"], tag=tag))
    for item in raw.get("fallback", []):
        book.add(Line(id=item["id"], text=item["text"], tag=""))
    return book
