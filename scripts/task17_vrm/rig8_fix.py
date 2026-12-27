import copy, json, struct, sys
import numpy as np
src, orig, dst = sys.argv[1:4]
SKIN = "N00_000_00_Body_00_SKIN"
BACK = "N00_000_00_HairBack_00_HAIR"

def log(k, v):
    print(k, json.dumps(v))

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

def acc(js, blob, i):
    a = js["accessors"][i]
    assert "sparse" not in a and "bufferView" in a, "unsupported accessor"
    bv = js["bufferViews"][a["bufferView"]]
    dt = np.dtype({5121: "<u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[a["componentType"]])
    nc = {"SCALAR": 1, "VEC3": 3}[a["type"]]
    off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    st = bv.get("byteStride", dt.itemsize * nc)
    return np.ndarray((a["count"], nc), dt, blob, off, (st, dt.itemsize)).copy()

def find(js, name):
    r = [(m, k) for m, me in enumerate(js["meshes"]) for k, p in enumerate(me["primitives"])
         if js["materials"][p["material"]]["name"] == name]
    assert len(r) == 1, "%s primitives=%d" % (name, len(r))
    return r[0]

def tris(js, blob, mk):
    p = js["meshes"][mk[0]]["primitives"][mk[1]]
    assert p.get("mode", 4) == 4 and "indices" in p
    ix = acc(js, blob, p["indices"]).reshape(-1, 3).astype(np.int64)
    return ix, acc(js, blob, p["attributes"]["POSITION"]).astype(np.float64)[ix]

def near(a, b):
    a = a.mean(axis=1)
    b = b.mean(axis=1)
    r = []
    for i in range(0, len(a), 256):
        d = a[i:i + 256, None, :] - b[None, :, :]
        r.append(np.sqrt((d * d).sum(axis=2).min(axis=1)))
    return np.concatenate(r)

j, b = load(src)
oj, ob = load(orig)
mk = find(j, SKIN)
ix, tp = tris(j, b, mk)
_, os_ = tris(oj, ob, find(oj, SKIN))
_, oh = tris(oj, ob, find(oj, BACK))
ds, dh = near(tp, os_), near(tp, oh)
mv = (dh < ds) & (dh < 0.003)
n = int(mv.sum())
log("COUNT", {"skin_r7": len(ix), "skin_orig": len(os_), "hairback_orig": len(oh),
              "moved": n, "ties": int(((dh == ds) & (dh < 0.003)).sum()),
              "unmatched_over_1mm": int((np.minimum(ds, dh) > 0.001).sum())})
if n == 0 or n > len(oh):
    print("ERROR nape triangles not identified")
    sys.exit(2)
log("MOVED", {"max_match_mm": round(float(dh[mv].max()) * 1000, 4),
              "min": tp[mv].min(axis=(0, 1)).round(4).tolist(),
              "max": tp[mv].max(axis=(0, 1)).round(4).tolist()})

nj = copy.deepcopy(j)
size = nj["buffers"][0]["byteLength"]
data = bytearray(b[:size])

def add(t):
    while len(data) % 4:
        data.append(0)
    raw = t.astype("<u4").tobytes()
    nj["bufferViews"].append({"buffer": 0, "byteOffset": len(data), "byteLength": len(raw), "target": 34963})
    data.extend(raw)
    nj["accessors"].append({"bufferView": len(nj["bufferViews"]) - 1, "componentType": 5125,
                            "count": int(t.size), "type": "SCALAR"})
    return len(nj["accessors"]) - 1

pr = nj["meshes"][mk[0]]["primitives"]
old = pr[mk[1]]
props = nj["extensions"]["VRM"]["materialProperties"]
assert len(props) == len(nj["materials"]), "material count mismatch"
mi = old["material"]
name = SKIN + "_NoLine"
mat = copy.deepcopy(nj["materials"][mi])
mat["name"] = name
prop = copy.deepcopy(props[mi])
prop["name"] = name
fl = prop.setdefault("floatProperties", {})
log("OUTLINE_BEFORE", {k: v for k, v in fl.items() if "Outline" in k})
fl["_OutlineWidthMode"] = 0
fl["_OutlineWidth"] = 0
prop["keywordMap"] = {k: v for k, v in prop.get("keywordMap", {}).items() if not k.startswith("MTOON_OUTLINE")}
nj["materials"].append(mat)
props.append(prop)
extra = copy.deepcopy(old)
extra["material"] = len(nj["materials"]) - 1
extra["indices"] = add(ix[mv])
old["indices"] = add(ix[~mv])
pr.append(extra)
while len(data) % 4:
    data.append(0)
nj["buffers"][0]["byteLength"] = len(data)
js = json.dumps(nj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
js += b" " * (-len(js) % 4)
with open(dst, "xb") as f:
    f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(data)))
    f.write(struct.pack("<I4s", len(js), b"JSON") + js)
    f.write(struct.pack("<I4s", len(data), b"BIN\0") + bytes(data))

cj, cb = load(dst)
a, _ = tris(cj, cb, find(cj, SKIN))
c, _ = tris(cj, cb, find(cj, name))
assert np.array_equal(a, ix[~mv]) and np.array_equal(c, ix[mv]), "triangle check failed"
assert cb[:size] == b[:size], "old data changed"
log("WROTE", {"skin_line": len(a), "skin_noline": len(c), "old_data_same": True})
print("FIX ok")