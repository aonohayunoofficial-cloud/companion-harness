import json, struct, sys
src, logf, dst = sys.argv[1:4]

def load(path):
    with open(path, "rb") as f:
        d = f.read()
    magic, ver, total = struct.unpack_from("<4sII", d, 0)
    assert magic == b"glTF" and ver == 2 and total == len(d), "bad glb"
    js = blob = None
    p = 12
    while p < total:
        n, t = struct.unpack_from("<I4s", d, p)
        c = d[p + 8:p + 8 + n]
        if t == b"JSON":
            js = json.loads(c.decode("utf-8"))
        elif t == b"BIN\0":
            blob = c
        p += 8 + n
    assert js is not None and blob is not None and len(js["buffers"]) == 1
    return js, blob

def place(js, name):
    r = [p for me in js["meshes"] for p in me["primitives"]
         if js["materials"][p["material"]]["name"] == name]
    assert len(r) == 1, "%s primitives=%d" % (name, len(r))
    a = js["accessors"][r[0]["attributes"]["POSITION"]]
    assert a["componentType"] == 5126 and a["type"] == "VEC3" and "sparse" not in a
    bv = js["bufferViews"][a["bufferView"]]
    return a, bv.get("byteOffset", 0) + a.get("byteOffset", 0), bv.get("byteStride", 12)

mv = None
with open(logf, encoding="utf-8") as f:
    for line in f:
        if line.startswith("MOVE "):
            mv = json.loads(line[5:])
assert mv and mv["hair"] and mv["line"], "no MOVE line"
j, b = load(src)
data = bytearray(b)
allowed = set()
for name, rows in (("Noel_Hair", mv["hair"]), ("Noel_HairLine", mv["line"])):
    a, off, st = place(j, name)
    far = 0.0
    for r in rows:
        i, o, n = r[0], r[1:4], r[4:7]
        assert 0 <= i < a["count"], "vertex range"
        q = off + i * st
        cur = struct.unpack_from("<3f", data, q)
        assert max(abs(x - y) for x, y in zip(cur, o)) < 1e-6, "position mismatch %s %d" % (name, i)
        struct.pack_into("<3f", data, q, *n)
        allowed.update(range(q, q + 12))
        far = max(far, sum((x - y) ** 2 for x, y in zip(o, n)) ** 0.5)
    print("SHIFT", json.dumps({"part": name, "vertices": len(rows), "max_mm": round(far * 1000, 3)}))
for name in ("Noel_Hair", "Noel_HairLine"):
    a, off, st = place(j, name)
    v = [struct.unpack_from("<3f", data, off + i * st) for i in range(a["count"])]
    a["min"] = [min(p[k] for p in v) for k in range(3)]
    a["max"] = [max(p[k] for p in v) for k in range(3)]
js = json.dumps(j, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
js += b" " * (-len(js) % 4)
with open(dst, "xb") as f:
    f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(data)))
    f.write(struct.pack("<I4s", len(js), b"JSON") + js)
    f.write(struct.pack("<I4s", len(data), b"BIN\0") + bytes(data))
cj, cb = load(dst)
assert cb == bytes(data), "write check failed"
assert all(k in allowed for k in range(len(b)) if b[k] != cb[k]), "other data changed"
print("MOVE ok")