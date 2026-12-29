"""faces.py - TASK-17: which feeling the body shows with each line.

Intent: the LLM knows the feeling of its own answer, so it writes a small tag at the start and the
head removes it before anyone sees or hears it. This needs no extra LLM call. The pattern of the
face (one of several per feeling) is picked in avatar.html.
"""
import re

NAMES = ("smile", "shy", "trouble", "down", "cry")
# The LLM sometimes shortens [face:cry] to [cry], so both forms are read and removed.
TAG = re.compile(r"\[\s*(?:face\b([^\]\n]{0,40})|((?:smile|shy|trouble|down|cry|normal)(?:[\s:,]+strong)?)\s*)\]\s*", re.I)
SORRY = re.compile("申し訳|ごめん|すみません")
RULE = """

# Face
Your body on the screen shows your feeling. Start every answer with exactly one tag, then write the answer.
The user never sees the tag. Form: [face:NAME] or [face:NAME strong]
- smile: happy, thanks, good news, a joke
- shy: the user says something fond to you or praises you
- cry: the user tells you something sad, such as a loss or a painful event
- down: you failed or made a mistake, or the user is angry with you or scolds you
- trouble: you are at a loss or cannot do what was asked
- normal: everything else, such as facts, explanations and work talk
Write [face:cry strong] when a person or a pet has died, or for another great loss. For smaller sadness
write [face:cry] without strong. With the other names, add strong only when the feeling is very strong.
Never mention the face or the tag in the answer.
"""
# Placed right after the user's words, because a rule far above is easily forgotten.
REMIND = """

(System note, not written by the user. Answer the user's newest words above, not an earlier topic.
Begin with one tag that fits those newest words and do not mention it:
[face:shy] praise for you / [face:cry] sad news / [face:cry strong] a death /
[face:down] the user is angry with you / [face:smile] happy news / [face:trouble] you cannot do it /
[face:normal] anything else)"""


def remind(messages: list) -> list:
    """A copy with the note on the last user message. The history itself stays clean."""
    out = list(messages)
    for i in range(len(out) - 1, -1, -1):
        if out[i].get("role") == "user":
            out[i] = dict(out[i], content=str(out[i].get("content") or "") + REMIND)
            break
    return out


def failed(yes: bool) -> dict:
    return {"face": "down", "face_level": "weak"} if yes else {}


def read(text: str, kind: str) -> tuple:
    """(text without the tag, fields for the say event). Fixed lines get a fixed feeling."""
    if kind in ("report", "error"):
        return text, failed(True)
    if kind not in ("reply", "confirm", "cannot_do"):
        return text, {}
    m = TAG.search(text)
    words = re.findall(r"[a-z]+", (m.group(1) or m.group(2) or "").lower()) if m else []
    name = next((w for w in words if w in NAMES), "normal")
    if kind == "cannot_do":
        name = "trouble"
    elif m is None and SORRY.search(text):  # no tag, but an apology is never a neutral face
        name = "down"
    return TAG.sub("", text).strip() if m else text, {
        "face": name, "face_level": "strong" if "strong" in words else "weak"}
