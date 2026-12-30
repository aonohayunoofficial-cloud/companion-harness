"""rest.py - TASK-31: fixed lines and the GPU release for the rest (DESIGN v0.29, v0.30).

Intent: while a game has the GPU the LLM is not loaded, so every answer comes from a file.
"""
from __future__ import annotations

import os
import random

import requests
import yaml

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "lines.yaml")
SCENES = ("yield", "rest", "ask", "back")
FALLBACK = "優しい"  # used until a personality has its own lines


def load(path: str = FILE) -> dict:
    """A damaged file stops the start, like the personality file."""
    with open(path, encoding="utf-8") as f:
        people = yaml.safe_load(f)["lines"]
    if FALLBACK not in people:
        raise ValueError("lines.yaml needs the fallback personality")
    for scenes in people.values():
        for s in SCENES:
            if not 8 <= len(set(scenes[s])) == len(scenes[s]) <= 10:
                raise ValueError("8 to 10 different lines are needed: " + s)
    return people


class Lines:
    def __init__(self, rng=None):
        self.people = load()
        self.rng = rng or random.Random()
        self.last = {}

    def pick(self, name, scene: str, skip: str = "") -> str:
        """A random line, never the same twice in a row. Lines with the word skip are left out."""
        name = name if name in self.people else FALLBACK
        key = (name, scene)
        line = self.rng.choice([t for t in self.people[name][scene]
                                if t != self.last.get(key) and not (skip and skip in t)])
        self.last[key] = line
        return line


def free_comfy(port) -> bool:
    """Ask ComfyUI to drop its models. True when nothing is left to free."""
    if not isinstance(port, int):
        return True
    s = requests.Session()
    s.trust_env = False
    try:
        r = s.post("http://127.0.0.1:%d/free" % port, json={"unload_models": True, "free_memory": True},
                   timeout=10, allow_redirects=False)
    except requests.ConnectionError:
        return True  # not running
    except requests.RequestException:
        return False
    return r.status_code == 200
