"""ComfyUI の HTTP API を叩く生成バックエンド。

目的:
    `batch_runner.Backend` の `generate(prompt) -> パス` を、実機の ComfyUI で満たす。

意図:
    ComfyUI の呼び出し（/prompt → /history → /view）を UI 層から遠ざける。
    ワークフローはモデルごとに違うので、**コードに埋めずファイルから読む**。
    埋めると SD1.5 用のグラフが SDXL でも使われ、エラーではなく「別の絵」が出る。

前提:
    ComfyUI は別プロセスで起動済み（既定 `http://127.0.0.1:8188`）。
    本モジュールは起動・停止をしない。ワークフローは API 形式の JSON。

参照:
    SPEC-UI-062（施設マップと切替）/ SPEC-UI-068（滞在＝モデル解放）
    ComfyUI のサーバルート（/prompt, /history, /view, /interrupt, /free）
"""

import json
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlencode


class ComfyError(RuntimeError):
    """生成に失敗したことを表す。

    意図:
        batch_runner は RuntimeError を「1回だけ再試行してよい失敗」として扱う。
        ComfyUI 固有の事情（ノードのエラー、タイムアウト）はここで日本語に翻訳し、
        生のスタックトレースをUIに出さない。

    See:
        SPEC-UI-069（失敗時は1回だけ再試行）
    """


@dataclass(frozen=True)
class ComfyRoutes:
    """ComfyUI のルート。実機で違ったときに直すのはここ1箇所だけ。

    意図:
        エンドポイント名を本文に散らすと、版が上がったときに直し漏れる。
        テストもこの表を経由して叩くので、表を直せば両方に効く。

    See:
        IMPL-GEN-001「実機で確認する5点」
    """

    prompt: str = "/prompt"
    history: str = "/history/{prompt_id}"
    view: str = "/view"
    interrupt: str = "/interrupt"
    free: str = "/free"
    queue: str = "/queue"


@dataclass
class WorkflowSpec:
    """どのワークフローを、どのノードで書き換えるか。

    意図:
        「プロンプトを入れる場所」はワークフローによってノードIDが違う。
        IDをコードに書くと、ワークフローを差し替えた瞬間に黙って別の場所へ入る。
        差し替え時に一緒に指定させる。

    See:
        SPEC-UI-071（実況のプロンプトを絵に反映する）
    """

    path: str | Path
    positive_node: str = "6"
    negative_node: str = "7"
    seed_node: str = "3"
    save_node: str = "9"


@dataclass
class ComfyConfig:
    """接続先と待ち方。

    意図:
        待ち時間を1箇所に集める。タイムアウトを各所に散らすと、Cold の実測後に
        直す場所が増える。`seed=None` は「毎回違う絵」の意味で、固定したいときだけ数値を入れる。

    See:
        SPEC-UI-062-A（待ち時間の設計は実測値で決める）
    """

    base_url: str = "http://127.0.0.1:8188"
    timeout: float = 180.0        # 1枚の上限。Cold の実測が出たら見直す
    poll_interval: float = 0.5    # /history を見に行く間隔
    save_dir: str | Path = "outputs"
    negative: str = ""
    seed: int | None = None       # None なら毎回ランダム


class ComfyBackend:
    """ComfyUI で1枚生成し、保存したパスを返す。

    意図:
        WebSocket ではなく **/history のポーリング**にした。WSは進捗が細かく取れるが、
        接続が切れたときに「生成は進んでいるのにUIは失敗と思う」状態を作る。
        進捗表示が要るようになったら、`on_progress` を足す（今は不要）。

    See:
        SPEC-UI-062（1枚ずつ確実に）
    """

    def __init__(self, workflow: WorkflowSpec, config: ComfyConfig | None = None,
                 routes: ComfyRoutes | None = None):
        """生成の設定を固定する。

        Args:
            workflow: 使うワークフローと、書き換えるノード。
            config: 接続先・タイムアウト・保存先。
            routes: ルート名。省略時は既定。

        See:
            WorkflowSpec / ComfyConfig
        """
        self.workflow = workflow
        self.config = config or ComfyConfig()
        self.routes = routes or ComfyRoutes()
        self.client_id = str(uuid.uuid4())
        Path(self.config.save_dir).mkdir(parents=True, exist_ok=True)

    def generate(self, prompt: str) -> str:
        """1枚を生成し、保存したパスを返す。

        Args:
            prompt: ポジティブプロンプト。

        Returns:
            保存した画像のパス（文字列）。

        Raises:
            ComfyError: 投入に失敗／時間内に終わらない／画像が返らない。

        意図:
            途中で落ちても、**保存済みのファイルだけが成果**になるようにする。
            半分書けたファイルを残さないため、全部受けてから書く。

        See:
            SPEC-UI-068（連続生成）
        """
        if not prompt.strip():
            raise ComfyError("プロンプトが空です（空のまま生成すると別の絵が出ます）")
        prompt_id = self._submit(prompt)
        outputs = self._wait(prompt_id)
        return self._download(outputs)

    def unload(self) -> bool:
        """モデルをVRAMから降ろす（滞在に入るとき）。

        Returns:
            エンジンが受け付けたか。

        意図:
            解放に失敗しても滞在は続けたい。ここで例外を投げると「会話できない」に
            化けるので、戻り値で知らせて呼び出し側が判断する。

        See:
            SPEC-UI-068「滞在＝モデル解放→会話」
        """
        try:
            self._post(self.routes.free, {"unload_models": True, "free_memory": True})
            return True
        except ComfyError:
            return False

    def interrupt(self) -> bool:
        """実行中の生成を止める（中断ボタン）。

        意図:
            中断は「止まった」ことより「止められなかった」ことの方が困る。
            失敗しても例外にせず False を返し、UIは「まだ生成中」を表示し続ける。

        See:
            SPEC-UI-068「中断して再開」
        """
        try:
            self._post(self.routes.interrupt, {})
            return True
        except ComfyError:
            return False

    def _submit(self, prompt: str) -> str:
        """ワークフローを書き換えて投入し、prompt_id を返す。"""
        graph = self._load_graph(prompt)
        body = json.dumps({"prompt": graph, "client_id": self.client_id},
                           ensure_ascii=False).encode("utf-8")
        raw = self._post(self.routes.prompt, body)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ComfyError(f"投入の応答がJSONではありません（{exc}）") from exc
        if "prompt_id" not in payload:
            raise ComfyError(f"prompt_id が返りませんでした: {payload}")
        if payload.get("node_errors"):
            raise ComfyError(f"ワークフローが不正です: {payload['node_errors']}")
        return payload["prompt_id"]

    def _load_graph(self, prompt: str) -> dict:
        """ワークフローJSONを読み、プロンプトとシードを差し込む。"""
        path = Path(self.workflow.path)
        if not path.exists():
            raise ComfyError(f"ワークフローが見つかりません: {path}")
        try:
            graph = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ComfyError(f"ワークフローがJSONとして読めません: {path}（{exc}）") from exc
        for node, value in ((self.workflow.positive_node, prompt),
                            (self.workflow.negative_node, self.config.negative)):
            if node and node in graph:
                graph[node]["inputs"]["text"] = value
        if self.workflow.seed_node in graph:
            seed = self.config.seed if self.config.seed is not None \
                else int.from_bytes(uuid.uuid4().bytes[:4], "big") % (2 ** 31)
            graph[self.workflow.seed_node]["inputs"]["seed"] = seed
        return graph

    def _wait(self, prompt_id: str) -> list[dict]:
        """/history をポーリングして、出力画像のリストを返す。"""
        path = self.routes.history.format(prompt_id=prompt_id)
        deadline = time.monotonic() + self.config.timeout
        while time.monotonic() < deadline:
            raw = self._get(path)
            try:
                entry = json.loads(raw.decode("utf-8")).get(prompt_id)
            except (UnicodeDecodeError, json.JSONDecodeError):
                entry = None
            if entry:
                status = entry.get("status", {})
                if status.get("status_str") == "error":
                    raise ComfyError(f"生成ノードが失敗しました: {status.get('messages')}")
                images = [i for out in entry.get("outputs", {}).values()
                          for i in out.get("images", [])]
                if images:
                    return images
            time.sleep(self.config.poll_interval)
        raise ComfyError(
            f"{self.config.timeout:.0f}秒以内に生成が終わりませんでした（prompt_id={prompt_id}）")

    def _download(self, images: list[dict]) -> str:
        """最初の画像を /view から取り、保存先へ書いてパスを返す。"""
        first = images[0]
        query = urlencode({"filename": first.get("filename", ""),
                           "subfolder": first.get("subfolder", ""),
                           "type": first.get("type", "output")})
        data = self._get(f"{self.routes.view}?{query}")
        if not data:
            raise ComfyError("画像の中身が空でした")
        name = f"{time.strftime('%Y%m%d-%H%M%S')}_{first.get('filename', 'out.png')}"
        path = Path(self.config.save_dir) / name
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(data)
        tmp.replace(path)   # 途中で落ちたときに半端なファイルを残さない
        return str(path)

    def _get(self, path: str) -> bytes:
        return self._request("GET", path)

    def _post(self, path: str, payload: dict | bytes) -> bytes:
        body = payload if isinstance(payload, bytes) else json.dumps(
            payload, ensure_ascii=False).encode("utf-8")
        return self._request("POST", path, body)

    def _request(self, method: str, path: str, body: bytes | None = None) -> bytes:
        """1回投げる。失敗は ComfyError に翻訳する。

        意図:
            batch_runner 側が「1回だけ再試行」を決めるので、ここでは再試行しない。
            二重に再試行すると、4枚のつもりが8枚になり得る。
        """
        url = self.config.base_url.rstrip("/") + path
        req = urllib.request.Request(url, data=body, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.config.timeout) as res:
                return res.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read()[:300].decode("utf-8", "replace")
            raise ComfyError(f"{method} {path} → HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ComfyError(f"ComfyUI に接続できません（{self.config.base_url}）: {exc}") from exc
