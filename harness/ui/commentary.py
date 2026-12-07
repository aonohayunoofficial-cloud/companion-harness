"""commentary — S3c 作業実況（テキストで成立する版）

目的:
    生成中の「会話できない時間」を、黙って待つ時間ではなく「目の前で作業している
    時間」に変える。TTSが未決定でも成立するよう、まずテキストだけで動かす。

意図:
    実況をLLMに書かせない。ComfyUIの進捗を段階に写像し、段階が変わった時だけ
    台本から1本引く。LLMを挟むと、モデルがVRAMから降りている間に実況が出せない
    という矛盾に戻る。段階の閾値と上限は引数にし、施設YAMLの値で上書きできる形に
    した（ノード名・イベント名は実機で確認するまでコードに埋めない）。

前提:
    - 台本は LineBook（SPEC-CHAR-004A）から渡す。タグは prepare/draft/color/finish/done
    - 進捗は 0.0〜1.0。None は「投入済み・サンプリング前」を意味する
    - 時計は外から渡す。30秒停滞を実際に待たずに検証するため

参照:
    SPEC-CHAR-004 v1.13 §6 / SPEC-UI-071 / SPEC-UI-013 / SPEC-UI-078-A
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable

from line_engine import DrawEngine, Line, LineBook

STAGES = ("prepare", "draft", "color", "finish")


@dataclass
class Utterance:
    """実際に出す1本の実況。

    意図:
        音声・吹き出し・ログの3箇所が同じ文字列を使うように、ここで1つに固める。
        別々に引くと、同じ段階で違うセリフが音声とログに出る。

    See:
        SPEC-UI-077（吹き出し）
    """

    stage: str
    text: str
    line_id: str
    image_index: int


def stage_for(progress: float | None) -> str:
    """進捗率を実況の段階へ写像する。

    Args:
        progress: 0.0〜1.0。None は投入直後。

    Returns:
        prepare / draft / color / finish のいずれか。

    意図:
        閾値をここ1箇所に置く。UI側にも書くと、音声と表示で段階がずれる。
        0.3/0.7 は仕様の目安で、実機のイベント名が分かったら置き換える。

    See:
        SPEC-UI-071「段階への写像」
    """
    if progress is None:
        return "prepare"
    if progress < 0.3:
        return "draft"
    if progress < 0.7:
        return "color"
    return "finish"


class CommentaryEngine:
    """段階の変化だけを拾って実況を出す。

    意図:
        「毎秒喋らせない」を、呼び出し側の自制ではなく状態として持たせている。
        現在の段階・枚ごとの回数・バッチ合計・最終発話時刻をここに閉じることで、
        進捗イベントが何百回来ても発話は最大6回に収まる。

    See:
        SPEC-UI-071「頻度の上限」
    """

    def __init__(self, draw: DrawEngine, max_per_image: int = 6,
                 batch_max: int = 24, stall_sec: int = 30):
        """実況エンジンを作る。

        Args:
            draw: 抽選エンジン（台本と履歴を持つ）。
            max_per_image: 1枚あたりの段階実況の上限（既定6）。
            batch_max: バッチ全体の上限（4枚×6＝24）。
            stall_sec: 段階が進まないときに1回だけ声をかける秒数。

        See:
            SPEC-UI-071
        """
        self.draw = draw
        self.max_per_image = max_per_image
        self.batch_max = batch_max
        self.stall_sec = stall_sec
        self.total = 0
        self._per_image: dict[int, int] = {}
        self._stage: dict[int, str] = {}
        self._last_change: dict[int, float] = {}
        self._stall_done: set[int] = set()
        self._last_line_id: str | None = None

    def on_progress(self, image_index: int, progress: float | None,
                    now: float | None = None) -> Utterance | None:
        """進捗を受けて、必要なら1本喋る。

        Args:
            image_index: 1始まりの枚番号。
            progress: 0.0〜1.0、または None（投入直後）。
            now: 現在時刻。省略時は time.monotonic()。

        Returns:
            喋る場合は Utterance、黙る場合は None。

        意図:
            同じ段階の再通知では喋らない。進捗は高頻度で来るので、ここで弾かないと
            「1枚あたり6回」が1秒で使い切られる。

        See:
            SPEC-UI-071
        """
        now = time.monotonic() if now is None else now
        stage = stage_for(progress)
        prev = self._stage.get(image_index)
        if prev != stage:
            self._stage[image_index] = stage
            self._last_change[image_index] = now
            return self._speak(stage, image_index)
        return None

    def on_stall(self, image_index: int, now: float | None = None) -> Utterance | None:
        """段階が進まないまま30秒経ったら1回だけ声をかける。

        Args:
            image_index: 枚番号。
            now: 現在時刻。

        Returns:
            喋る場合は Utterance。まだ早い・既に喋った・上限なら None。

        意図:
            「止まった」と思わせないための1回であって、定期報告ではない。1枚につき
            1回に固定し、進捗が動いたらリセットしない（動いたら段階実況が代わりに
            出るため、重ねる必要がない）。

        See:
            SPEC-UI-071「30秒停滞」
        """
        now = time.monotonic() if now is None else now
        if image_index in self._stall_done:
            return None
        started = self._last_change.get(image_index)
        if started is None or now - started < self.stall_sec:
            return None
        self._stall_done.add(image_index)
        return self._speak("stall", image_index, counts=False)

    def on_done(self, image_index: int, total: int | None = None) -> Utterance | None:
        """1枚の完了を告げる。

        Args:
            image_index: 枚番号。
            total: バッチの総枚数。指定時は「2枚目できた」のように進捗を付ける。

        Returns:
            喋る場合は Utterance。上限なら None。

        意図:
            完了は段階とは別枠で1回。ここを段階の1つとして数えると、finish と done が
            連続して「あと少し」「できた」が重なる。

        See:
            SPEC-UI-071「1枚完了」
        """
        ut = self._speak("done", image_index)
        if ut is None:
            return None
        if total:
            ut.text = f"{image_index}枚目できた"
        return ut

    def on_failed(self, image_index: int) -> Utterance | None:
        """失敗を告げる。

        Args:
            image_index: 枚番号。

        Returns:
            喋る場合は Utterance。

        意図:
            失敗の実況は回数制限の外に置く。失敗を上限の都合で黙ると、原因の説明が
            消える（SPEC-UI-063-A の3点報告に接続できない）。

        See:
            SPEC-UI-063-A
        """
        return self._speak("failed", image_index, counts=False)

    def _speak(self, tag: str, image_index: int, counts: bool = True) -> Utterance | None:
        """台本から1本引いて、回数を更新する。

        Args:
            tag: 段階のタグ。
            image_index: 枚番号。
            counts: 1枚あたり・バッチ合計の上限に数えるか。

        Returns:
            Utterance または None。

        意図:
            連続する同一IDをここでも弾く。DrawEngine の直前除外はタグ単位なので、
            段階をまたぐと（例: 前枚の finish → 次枚の finish）同じIDが続き得る。
            バッチ全体で「同じ文言を続けない」を満たすため、最後のIDを覚える。

        See:
            SPEC-UI-071「枚をまたぐと同じ文言を続けない」
        """
        used = self._per_image.get(image_index, 0)
        if counts and (used >= self.max_per_image or self.total >= self.batch_max):
            return None

        line, _note = self.draw.draw(tag)
        if line is None:
            return None
        if line.id == self._last_line_id and counts:
            line, _note = self.draw.draw(tag)
            if line is None or line.id == self._last_line_id:
                return None
        self._last_line_id = line.id

        if counts:
            self._per_image[image_index] = used + 1
            self.total += 1
        return Utterance(stage=tag, text=line.text, line_id=line.id,
                         image_index=image_index)


def load_lines(path: str, default_tag: str = "") -> LineBook:
    """YAMLの台本を LineBook にする。

    Args:
        path: 台本YAMLのパス。`lines: {タグ: [{id, text}, ...]}` の形。
        default_tag: タグが空の行に付けるタグ。

    Returns:
        読み込んだ LineBook。

    Raises:
        FileNotFoundError: 台本が無い場合。
        ValueError: 形が違う場合。

    意図:
        台本をコードに埋めない。文言の追加・修正は SPEC-CHAR-004A 側で行い、
        プログラムはタグで引くだけにする。

    See:
        SPEC-UI-071「セリフの全量は別紙」
    """
    import yaml

    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict) or "lines" not in data:
        raise ValueError(f"台本の形が違います: {path}")
    book = LineBook()
    for tag, rows in data["lines"].items():
        for row in rows:
            book.add(Line(id=str(row["id"]), text=str(row["text"]),
                          tag=str(tag) or default_tag))
    return book
