"""tools_voice.py - TASK-17: the user changes the voice by asking in the chat.

Intent: the LLM picks fixed words only. The numbers behind them (voice.py) stay inside the range
the user listened to and accepted, so a request cannot turn voice A into another voice.
"""
from voice import PITCHES, SPEEDS, STYLES

CHOICES = {"speed": tuple(SPEEDS), "pitch": tuple(PITCHES), "style": tuple(STYLES)}


def adjust(args: dict) -> dict:
    """Checks the words. The head merges and saves them, because only the head writes state."""
    given = {k: args.get(k) for k in CHOICES if args.get(k) not in (None, "")}
    if not given:
        return {"result": "error", "error": "no_voice_setting"}
    if any(v not in CHOICES[k] for k, v in given.items()):
        return {"result": "error", "error": "bad_voice_setting"}
    return {"result": "ok", "voice_update": given}


def make_voice_tools(cfg: dict) -> dict:
    """No voice section in head.yaml = no tool, so the LLM never offers what cannot work."""
    if not cfg.get("voice"):
        return {}
    return {"voice_adjust": {
        "decl": {"name": "voice_adjust", "level": "L0", "writes": [], "external": False, "path_args": {}},
        "description": (
            "Change how your own speaking voice sounds when the user asks for it "
            "(slower, faster, lower, higher, calm, cheerful, whisper, playful). It works from your next words "
            "and is remembered. Give only the settings to change; the others stay as they are. "
            "The present settings are in current_json under voice; a missing one is normal. "
            "For a request like 'more' or 'a little', move one step from the present setting. "
            "To go back to the usual voice, set speed, pitch and style to normal. "
            "Do not call it when the user did not ask about the voice."),
        "parameters": {"type": "object", "properties": {
            "speed": {"type": "string", "enum": list(CHOICES["speed"]), "description": "talking speed"},
            "pitch": {"type": "string", "enum": list(CHOICES["pitch"]), "description": "voice height"},
            "style": {"type": "string", "enum": list(CHOICES["style"]), "description": "way of talking"}},
            "required": []},
        "voice_update": True,
        "run": adjust,
    }}
