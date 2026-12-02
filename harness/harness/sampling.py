# harness.sampling — sampling_mode → Ollama API パラメータの変換表
# 参照: IMPL-STEP2-001 手順2-2b / 2-2c / 7-0e（凍結済みの値）
#
# 3モード:
#   general  = Qwen3.6 汎用thinking（temp=1.0, presence_penalty=1.5）
#   precise  = Qwen3.6 精密コーディング（temp=0.6, presence_penalty=0）
#   instruct = Qwen3.6 非thinking（temp=0.7, top_p=0.8）
#
# Ollamaが対応しないパラメータは UNAPPLIED に記録し、summary.csv の notes に自動転記する
# （比較の公平性を保つため。手順2-2bの要求）。

MODES = {
    "general":  {"temperature": 1.0, "top_p": 0.95, "top_k": 20},
    "precise":  {"temperature": 0.6, "top_p": 0.95, "top_k": 20},
    "instruct": {"temperature": 0.7, "top_p": 0.80, "top_k": 20},
}

# Ollama /api/chat が受け付けない公式推奨パラメータ（記録専用）
UNAPPLIED = ["min_p", "presence_penalty", "repetition_penalty"]

VALID_MODES = list(MODES.keys())


def to_api_params(sampling_mode: str) -> dict:
    """YAMLの sampling_mode を Ollama API の options に変換する。
    不正なモード名は ValueError にする（scenario.py の検証でも弾くが二重チェック）。"""
    if sampling_mode not in MODES:
        raise ValueError(
            f"unknown sampling_mode: {sampling_mode!r} (must be one of {VALID_MODES})")
    return dict(MODES[sampling_mode])


def unapplied_note(sampling_mode: str) -> str:
    """summary.csv の notes に入れる、適用できなかったパラメータの記録。"""
    if sampling_mode not in MODES:
        return f"invalid_mode:{sampling_mode}"
    return "unapplied=" + ",".join(UNAPPLIED)
