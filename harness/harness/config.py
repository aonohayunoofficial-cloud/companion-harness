# harness.config — 接続設定（環境変数から読む。YAMLには書かない）
# 参照: IMPL-STEP2-001 手順7-0 / SPEC-BASE-001 SPEC-DIR-001
import os


def ollama_host() -> str:
    """AgentUserのユーザー環境変数 OLLAMA_HOST（例: 127.0.0.1:11435）を読む。
    http:// スキーマを補って返す。未設定なら既定 11434 にフォールバックする。"""
    raw = os.environ.get("OLLAMA_HOST", "127.0.0.1:11434")
    if not raw.startswith("http"):
        raw = "http://" + raw
    return raw.rstrip("/")


def ollama_models_dir() -> str:
    """モデル置き場の確認用（ログに記録するため）。未設定なら None。"""
    return os.environ.get("OLLAMA_MODELS", "")


# パス規約（SPEC-BASE-001）
DIR_HARNESS = r"A:\workspace\harness"
DIR_PROMPTS = os.path.join(DIR_HARNESS, "prompts")
DIR_RESULTS = os.path.join(DIR_HARNESS, "results")
DIR_MOCK = os.path.join(DIR_HARNESS, "mock")
DIR_LOGS = r"A:\logs"
FILE_STATE = r"A:\state\current.json"

# ツール呼び出しループの上限（agent.py で使用）
MAX_TOOL_ROUNDS = 5
TURN_TIMEOUT_SEC = 120
MAX_SAME_CALL_REPEAT = 3  # 同じargsで同じツールを連続3回で打ち切り（検収4の繰り返し失敗防止）
