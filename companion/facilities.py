"""R2e-6: read the facility list from <folder>/<id>.yaml (BHV-066, SPEC-UI-066).

Intent:
- Facilities are data. The program only reads the list and never names a
  facility in code (line 2 of each facility yaml), so adding a facility means
  adding one yaml file.
- null stays null. The yaml files say numbers must not be made up before they
  are measured, so nothing is filled in here.
- Only a few fields are checked (id, name, backend, zone, installed). The rest
  is used in R2d and is returned as is.
- A broken file raises FacilityError (a ValueError), so the head stops at start
  instead of losing a facility silently.
"""
from __future__ import annotations

import os

import yaml

SUFFIX = ".yaml"
TEXT_KEYS = ("id", "name", "backend", "zone")


class FacilityError(ValueError):
    """A facility file or folder is not usable."""


def _read_one(path: str, fid: str) -> dict:
    name = os.path.basename(path)
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = yaml.safe_load(f)
    except (yaml.YAMLError, UnicodeDecodeError) as e:
        raise FacilityError("%s: cannot read yaml (%s)" % (name, e)) from e
    if not isinstance(data, dict):
        raise FacilityError("%s: top level must be a mapping" % name)
    for key in TEXT_KEYS:
        v = data.get(key)
        if not isinstance(v, str) or not v:
            raise FacilityError("%s: %s must be a non-empty string" % (name, key))
    if data["id"] != fid:
        raise FacilityError("%s: id %r does not match the file name" % (name, data["id"]))
    if not isinstance(data.get("installed"), bool):
        raise FacilityError("%s: installed must be true or false" % name)
    return data


def load_facilities(folder: str) -> dict:
    """Return {id: facility dict} for every <id>.yaml file directly in folder.

    Other files (.yml, .bak, .txt) and sub folders are ignored. A missing folder
    is an error; an empty folder gives {}.
    """
    if not os.path.isdir(folder):
        raise FacilityError("facility folder not found: %s" % folder)
    out = {}
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if not name.endswith(SUFFIX) or not os.path.isfile(path):
            continue
        fid = name[: -len(SUFFIX)]
        out[fid] = _read_one(path, fid)
    return out
