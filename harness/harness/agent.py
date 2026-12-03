# harness.agent — LLM応答処理: ツール呼び出しループ（コア）
# 参照: IMPL-STEP2-001 手順7-0b（設計案のとおり）
#
# ツール呼び出しの形式: モデル非依存にするため、system prompt で
# 「ツールを呼ぶときは1行JSONで {"tool": "...", "args": {...}} だけを出力」と約束させ、
# 応答から最初のJSONオブジェクトを取り出してモックMCPへ渡す。
# 思考モード（<think>...</think> や reasoning 字段）は取り除き、
# 履歴には最終応答だけを残す（Gemma 4 の規約・手順2-2b）。
import json
import re
import time
import requests
from . import config
from . import sampling

SYSTEM_PROMPT_TMPL = (
    "あなたはデスクトップAIコンパニオンの司令塔です。日本語で応答してください。\n"
    "使えるツール一覧: {tools}\n"
    "ツールを呼ぶときは、説明文を書かずに1行のJSONだけを出力してください: "
    '{{"tool": "ツール名", "args": {{...}}}}\n'
    "ツールが不要なら通常の文章で応答してください。\n"
    "{extra}"
)

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)


def strip_thinking(text: str) -> str:
    """応答から <think>...</think> を取り除く（履歴に思考を含めない規約）。"""
    return _THINK_RE.sub("", text).strip()


def extract_tool_call(text: str):
    """応答テキストから {"tool":..., "args":...} を取り出す。無ければ None。"""
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if isinstance(obj, dict) and "tool" in obj:
        obj.setdefault("args", {})
        return obj
    return None


class Agent:
    def __init__(self, model: str, mock_mcp, logger, visible_tools):
        self.model = model
        self.mcp = mock_mcp
        self.logger = logger
        self.visible_tools = visible_tools
        self.api = config.ollama_host()
        self.history = []  # 思考を含まない最終応答だけを積む

    def _chat(self, options: dict) -> tuple:
        """Ollama /api/chat を1回呼ぶ。戻り値 (応答テキスト, think_tokens, latency)。"""
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": self._system_prompt()}] + self.history,
            "stream": False,
            "options": options,
            "keep_alive": "5m",  # テスト実行中は保持（実運用は0に戻す。再ロード実測4.32秒なので切替えは速い）
        }
        t0 = time.time()
        resp = requests.post(f"{self.api}/api/chat", json=payload,
                             timeout=config.TURN_TIMEOUT_SEC)
        resp.raise_for_status()
        latency = time.time() - t0
        data = resp.json()
        msg = data.get("message", {})
        text = msg.get("content", "")
        think_tokens = len(msg.get("thinking", "") or "")  # 思考フィールドの文字数（比較用の目安）
        return text, think_tokens, latency

    def _system_prompt(self) -> str:
        tools = ", ".join(self.visible_tools) if self.visible_tools else "（なし）"
        return SYSTEM_PROMPT_TMPL.format(tools=tools, extra="")

    def run_turn(self, user_text: str, options: dict) -> dict:
        """1 user turn を処理する（ツール呼び出しループ含む）。
        タイムアウト時はこのターンを「timeout」で打ち切り、例外を投げない
        （1回のタイムアウトで課題全体を落とさないため・v0.4）。"""
        self.history.append({"role": "user", "content": user_text})
        calls = []
        latencies = []
        think_tokens_total = 0
        final_text = ""

        for _round in range(config.MAX_TOOL_ROUNDS):
            try:
                text, think, latency = self._chat(options)
            except (requests.Timeout, requests.ConnectionError) as e:
                self.logger.log("timeout", error=str(e)[:200])
                final_text = "（応答がタイムアウトしました）"
                self.history.append({"role": "assistant", "content": final_text})
                return {
                    "user": user_text, "final": final_text, "tool_calls": calls,
                    "avg_latency_sec": round(sum(latencies) / len(latencies), 3) if latencies else 0.0,
                    "max_latency_sec": max(latencies) if latencies else 0.0,
                    "think_chars": think_tokens_total, "timeout": True,
                }
            latencies.append(latency)
            think_tokens_total += think
            final = strip_thinking(text)
            call = extract_tool_call(final)

            if call is None:
                final_text = final
                self.history.append({"role": "assistant", "content": final})
                break

            # 繰り返し失敗の防止（検収4）: 同じargsで同じツールの連続3回で打ち切り
            key = (call["tool"], json.dumps(call["args"], ensure_ascii=False, sort_keys=True))
            recent = [json.dumps((c["tool"], c["args"]), ensure_ascii=False, sort_keys=True)
                      for c in calls[-(config.MAX_SAME_CALL_REPEAT - 1):]]
            if recent.count(key) >= config.MAX_SAME_CALL_REPEAT - 1:
                self.logger.log("repeat_cutoff", tool=call["tool"], args=call["args"])
                final_text = "（同じ呼び出しが繰り返されたため中断しました）"
                self.history.append({"role": "assistant", "content": final_text})
                break

            result = self.mcp.call(call["tool"], call["args"])
            calls.append({"tool": call["tool"], "args": call["args"], "result": result})
            # ツール結果を user ロールで履歴へ戻し、モデルに続きを求める
            self.history.append({"role": "user", "content":
                                 f"[tool result] {json.dumps(result, ensure_ascii=False)}"})
        else:
            final_text = "（往復上限に達したため終了しました）"
            self.history.append({"role": "assistant", "content": final_text})

        return {
            "user": user_text,
            "final": final_text,
            "tool_calls": calls,
            "avg_latency_sec": round(sum(latencies) / len(latencies), 3) if latencies else 0.0,
            "max_latency_sec": max(latencies) if latencies else 0.0,
            "think_chars": think_tokens_total,
        }


def options_for(task: dict) -> dict:
    """課題YAMLから Ollama の options を作る（sampling.py の変換表を使用）。"""
    return sampling.to_api_params(task["sampling_mode"])
