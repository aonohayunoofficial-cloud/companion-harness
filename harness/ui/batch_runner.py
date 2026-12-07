"""batch_runner — S3b 連続生成・滞在・中断再開の参照実装

目的:
    「4枚つくって」の1回の滞在で、起動コストを1回だけ払い、失敗した枚だけを
    やり直し、途中で止めても残りを復元できる形にする。実機のComfyUIを待たずに、
    順序と状態遷移をテストで固定できるようにする。

意図:
    生成バックエンドを Protocol で外に出し、テストでは偽物を差し込む。実機の
    WebSocket や HTTP をこの層に持ち込むと、待ち時間の設計と通信の設計が混ざり、
    「4枚のうち2枚で失敗した」という状態を再現できなくなる。時計も外から渡す。
    こうすると、300秒の無操作や3往復の判定を、実際に5分待たずに検証できる。

前提:
    - バックエンドは generate(prompt) で保存済みパスを返す。失敗は例外で知らせる
    - 1枚ごとに保存し、state には残りのプロンプトだけを置く（画像は再生成しない）
    - 滞在の閾値は施設YAML（workshop.yaml の stay）が正で、ここは既定値を持つ

参照:
    SPEC-CHAR-004 v1.13 §6 / SPEC-UI-068 / 069 / 070
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable, Protocol


class StayLevel(str, Enum):
    """滞在の3段階（SPEC-UI-068）。

    意図:
        「プロセスが生きている」と「モデルがVRAMに載っている」を別の値にしている。
        文字列ではなくEnumにしたのは、比較の typo を実行前に落とすため。

    See:
        SPEC-UI-068
    """

    HOME = "home"        # 在宅: ComfyUI停止。LLMは使える
    STAY = "stay"        # 滞在: プロセス温・モデルは降りている。LLMは使える
    WORKING = "working"  # 作業中: モデル温。LLMは使えない


@dataclass
class Event:
    """UIへ流す1件の出来事。

    意図:
        文字列を直接UIへ渡さず、種別と枚数を持たせている。実況（S3c）と進捗表示は
        同じ出来事を別の見せ方で使うため、ここで構造を揃えておく。

    See:
        SPEC-UI-069「1枚ごとに保存し、進捗を出す」
    """

    kind: str                 # stay / progress / done / failed / interrupted / report
    message: str
    image_index: int = 0
    total: int = 0
    path: str | None = None


@dataclass
class BatchState:
    """中断・再開に必要な最小限の状態。

    意図:
        画像そのものではなく「まだ作っていないプロンプト」だけを残す。生成済みを
        残すと、再開時に作り直すのか再利用するのかが曖昧になり、二重生成が起きる。

    See:
        SPEC-UI-069「中断と再開」
    """

    total: int = 0
    done: int = 0
    remaining: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    finished: bool = False

    def to_dict(self) -> dict:
        """JSONへ書ける形にする。

        意図:
            dataclass をそのまま json.dump に渡すと、将来フィールドを足したときに
            古いstateを読めなくなる。明示的に並べて、読む側と対にする。

        Returns:
            保存用の辞書。

        See:
            SPEC-UI-069
        """
        return {
            "total": self.total,
            "done": self.done,
            "remaining": list(self.remaining),
            "failed": list(self.failed),
            "finished": self.finished,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "BatchState":
        """保存した辞書から復元する。

        意図:
            欠けたキーを既定値で埋める。stateはアプリの更新をまたぐので、厳密に
            必須にすると、1項目足しただけで「続きから再開」が壊れる。

        Args:
            data: to_dict が書いた辞書。

        Returns:
            復元した状態。

        See:
            SPEC-UI-069
        """
        return cls(
            total=int(data.get("total", 0)),
            done=int(data.get("done", 0)),
            remaining=list(data.get("remaining", [])),
            failed=list(data.get("failed", [])),
            finished=bool(data.get("finished", False)),
        )


class Backend(Protocol):
    """生成バックエンドの最小契約。

    意図:
        ComfyUI固有の呼び出しをこの層から遠ざける。テストでは即座にパスを返す偽物、
        実機ではHTTPクライアントを渡す。ここが1メソッドだけなら、差し替えで壊れる
        範囲が読める。

    See:
        SPEC-UI-062（施設マップと切替）
    """

    def generate(self, prompt: str) -> str:
        """1枚を生成し、保存済みパスを返す。

        Args:
            prompt: 生成に使うプロンプト。

        Returns:
            保存された画像のパス。

        Raises:
            RuntimeError: 生成に失敗した場合（呼び出し側が1回だけ再試行する）。

        意図:
            戻り値をパスに固定しているのは、UIが画像を再読込せずに済ませるため。
            バイト列を返すと、4枚分がメモリに残る。

        See:
            SPEC-UI-069
        """
        ...


class StayManager:
    """滞在レベルの遷移と、終了条件の判定。

    意図:
        時間の判定をここ1箇所に集める。生成側にも「5分」を書くと、必ずどちらかが
        取り残されて「5分のはずが10分残る」になる。時計は引数で受け取り、テストで
        5分を待たずに検査できるようにしてある。

    See:
        SPEC-UI-068 / SPEC-UI-070
    """

    def __init__(self, idle_return_sec: int = 300, turn_limit: int = 3):
        """滞在の閾値を決める。

        Args:
            idle_return_sec: 無操作で在宅へ戻す秒数（既定300）。
            turn_limit: 会話が続いたら在宅へ戻す往復数（既定3）。

        See:
            SPEC-UI-070
        """
        self.idle_return_sec = idle_return_sec
        self.turn_limit = turn_limit
        self.level = StayLevel.HOME
        self._turns = 0
        self._last_activity: float | None = None

    def to_working(self, now: float | None = None) -> Event | None:
        """作業中（モデル温）へ移す。

        Args:
            now: 現在時刻。省略時は time.monotonic()。

        Returns:
            状態が変わったときだけ Event、同じなら None。

        意図:
            同じ状態への遷移でイベントを出さないのは、2枚目以降に「到着しました」を
            再生しないため（SPEC-UI-069 の手順2）。

        See:
            SPEC-UI-068 / SPEC-UI-069
        """
        now = time.monotonic() if now is None else now
        prev = self.level
        self.level = StayLevel.WORKING
        self._turns = 0
        self._last_activity = now
        if prev == StayLevel.WORKING:
            return None
        return Event("stay", "作業中", total=0)

    def to_stay(self, now: float | None = None, announce: bool = True) -> Event | None:
        """滞在（プロセス温・モデル解放）へ移す。

        Args:
            now: 現在時刻。
            announce: キャラに一言言わせるか。完了直後は True、無操作は False。

        Returns:
            状態が変わったときだけ Event。

        意図:
            モデル温から滞在へ落とすのは、会話と次回生成の速さを両立させるため。
            ここで在宅まで落とすと、次回また全額（起動）を払うことになる。

        See:
            SPEC-UI-068
        """
        now = time.monotonic() if now is None else now
        prev = self.level
        self.level = StayLevel.STAY
        self._last_activity = now
        if prev == StayLevel.STAY:
            return None
        return Event("stay", "滞在" if announce else "", total=0)

    def to_home(self, reason: str = "manual", now: float | None = None,
                announce: bool = True) -> Event | None:
        """在宅へ戻す（プロセス終了）。

        Args:
            reason: idle / conversation / other_job / update / manual。
            now: 現在時刻。
            announce: 発話するか。無操作・別ジョブは False（誰も見ていない）。

        Returns:
            状態が変わったときだけ Event。

        意図:
            理由を引数に残しているのは、「なぜ戻ったか」を後からログで説明するため。
            無操作のときに黙るのは、画面の前にいない人へ話しかけないという原則。

        See:
            SPEC-UI-070
        """
        now = time.monotonic() if now is None else now
        prev = self.level
        self.level = StayLevel.HOME
        self._turns = 0
        self._last_activity = now
        if prev == StayLevel.HOME:
            return None
        message = f"そろそろ戻るね|{reason}" if announce else ""
        return Event("stay", message, total=0)

    def on_conversation(self, now: float | None = None) -> Event | None:
        """会話の1往復を数え、上限なら在宅へ戻す。

        Args:
            now: 現在時刻。

        Returns:
            在宅へ戻したときだけ Event。

        意図:
            「会話が主目的に変わった」を往復数で判定する。内容の分類は外れやすく、
            3往復という単純な数え方の方が説明できる。

        See:
            SPEC-UI-070
        """
        now = time.monotonic() if now is None else now
        self._turns += 1
        self._last_activity = now
        if self._turns >= self.turn_limit and self.level != StayLevel.HOME:
            return self.to_home("conversation", now=now)
        return None

    def tick(self, now: float) -> Event | None:
        """無操作の経過を見て、必要なら在宅へ戻す。

        Args:
            now: 現在時刻。

        Returns:
            在宅へ戻したときだけ Event。

        意図:
            判定を「滞在のときだけ」に限るのは、作業中のモデルを勝手に降ろすと
            生成が失敗するため。作業中は生成側の完了イベントが先に来る。

        See:
            SPEC-UI-070
        """
        if self.level != StayLevel.STAY or self._last_activity is None:
            return None
        if now - self._last_activity >= self.idle_return_sec:
            return self.to_home("idle", now=now, announce=False)
        return None


class BatchRunner:
    """1回の滞在でN枚を生成し、進捗・失敗・中断を扱う。

    意図:
        「全部やり直す」を構造的に不可能にしている。ループの各枚で生成→保存→記録を
        閉じ、失敗は同じプロンプトで1回だけ再試行する。残りはプロンプトの配列として
        state に置くので、再開時にできた枚を作り直さない。

    See:
        SPEC-UI-069 / SPEC-UI-063-A
    """

    def __init__(self, backend: Backend, stay: StayManager | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 state_path: str | Path | None = None):
        """ランナーを作る。

        Args:
            backend: 生成バックエンド。
            stay: 滞在管理。省略時は既定値で作る。
            clock: 現在時刻を返す関数。テストで固定する。
            state_path: state.current.json の保存先。Noneなら保存しない。

        See:
            SPEC-UI-069
        """
        self.backend = backend
        self.stay = stay or StayManager()
        self.clock = clock
        self.state_path = Path(state_path) if state_path else None
        self.state = BatchState()
        self._interrupt = False
        self.events: list[Event] = []

    def request_interrupt(self) -> None:
        """現在の1枚が終わった時点で止めるよう要求する。

        意図:
            生成中の1枚を捨てない。フラグを立てるだけで、ループの先頭で見る。
            即時キャンセルにすると、課金済みの計算を捨てることになる。

        See:
            SPEC-UI-069「中断と再開」
        """
        self._interrupt = True

    def start(self, prompts: list[str]) -> list[Event]:
        """バッチを開始し、完了または中断まで進める。

        Args:
            prompts: 生成するプロンプトの並び（1枚=1要素）。

        Returns:
            発生したイベントの並び。

        Raises:
            ValueError: prompts が空のとき。

        意図:
            10枚超でも分割を「提案」するのはUI側で、ここでは止めない。止めると
            「10枚と入力したら何も始まらない」体験になる。

        See:
            SPEC-UI-069
        """
        if not prompts:
            raise ValueError("prompts が空です")
        self.state = BatchState(total=len(prompts), remaining=list(prompts))
        self.events = []
        ev = self.stay.to_working(self.clock())
        if ev:
            self.events.append(ev)
        self._interrupt = False
        self._run()
        return self.events

    def _run(self) -> None:
        """残りのプロンプトを順に処理する。

        意図:
            for ではなく while にしているのは、失敗した枚をその場で1回だけ
            再試行するため。再試行を別ループにすると、進捗の番号がずれる。

        See:
            SPEC-UI-069
        """
        while self.state.remaining:
            if self._interrupt:
                self.state.finished = False
                self._save()
                self._emit(Event("interrupted", f"{self.state.done}/{self.state.total} で中断",
                                 image_index=self.state.done, total=self.state.total))
                return

            prompt = self.state.remaining.pop(0)
            index = self.state.done + 1
            path = self._generate_with_retry(prompt)
            if path is None:
                self.state.failed.append(prompt)
                self._emit(Event("failed", "あ、ここで詰まった", image_index=index,
                                 total=self.state.total))
                self._save()
                continue

            self.state.done += 1
            self._emit(Event("progress", f"{self.state.done}/{self.state.total} できた",
                             image_index=index, total=self.state.total, path=path))
            self._save()

        self.state.finished = True
        self._save()
        self._emit(Event("report", f"{self.state.done}枚できたよ",
                         image_index=self.state.done, total=self.state.total))
        ev = self.stay.to_stay(self.clock())
        if ev:
            self.events.append(ev)

    def _generate_with_retry(self, prompt: str) -> str | None:
        """1枚を最大2回まで試す。

        Args:
            prompt: 生成するプロンプト。

        Returns:
            保存済みパス。2回とも失敗したら None。

        意図:
            再試行を1回に限るのは、同じ失敗を繰り返す時間が「待ったのに何も
            得られない」に直結するため。2回目も駄目なら次の枚へ進み、できた分を残す。

        See:
            SPEC-UI-063-A
        """
        for _ in range(2):
            try:
                return self.backend.generate(prompt)
            except Exception:  # noqa: BLE001 - 失敗の種類はUIの判断に使わない
                continue
        return None

    def _emit(self, event: Event) -> None:
        """イベントを記録する。

        Args:
            event: 追加するイベント。

        See:
            SPEC-UI-069
        """
        self.events.append(event)

    def _save(self) -> None:
        """state.current.json を書く（保存先がある場合のみ）。

        意図:
            1枚ごとに書く。完了時だけ書くと、電源断で全部の進捗が消える。

        See:
            SPEC-UI-069
        """
        if not self.state_path:
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"batch": self.state.to_dict()}
        self.state_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                   encoding="utf-8")


def load_resume(path: str | Path) -> list[str]:
    """state.current.json から残りのプロンプトを読む。

    Args:
        path: state.current.json のパス。

    Returns:
        残りのプロンプト。無い・壊れている・完了済みなら空リスト。

    意図:
        再開の判断を「ファイルがあるか」ではなく「残りがあるか」で行う。完了済みの
        state が残っていても「続きやる？」と聞かないようにするため。

    See:
        SPEC-UI-069
    """
    p = Path(path)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return BatchState.from_dict(data.get("batch", {})).remaining
