import sys, pathlib
root = pathlib.Path(sys.argv[1]); mode = sys.argv[2]
OLD_FA = """    from flash_attn.flash_attn_interface import flash_attn_func as _flash_attn_func
    def flash_attn_func(*args, **kwargs):
        res = _flash_attn_func(*args, **kwargs)
        return res, None"""
NEW_FA = """    # T17 patch: no flash-attn on Windows, use PyTorch SDPA. layout (B, L, H, D)
    import torch as _t17
    def flash_attn_func(q, k, v, *args, **kwargs):
        q2, k2, v2 = q.transpose(1, 2), k.transpose(1, 2), v.transpose(1, 2)
        if q2.shape[1] != k2.shape[1]:
            r = q2.shape[1] // k2.shape[1]
            k2 = k2.repeat_interleave(r, dim=1)
            v2 = v2.repeat_interleave(r, dim=1)
        out = _t17.nn.functional.scaled_dot_product_attention(q2, k2.to(q2.dtype), v2.to(q2.dtype), is_causal=bool(kwargs.get("causal", False)))
        return out.transpose(1, 2), None"""
if mode == "sdpa":
    edits = [
        ("src/model/tokenrig.py", OLD_FA, NEW_FA),
        ("src/model/skin_vae_model.py", OLD_FA, NEW_FA),
        ("src/model/tokenrig.py", 'attn_implementation="flash_attention_2"', 'attn_implementation="sdpa"'),
        ("src/server/spec.py", '_attn_implementation="flash_attention_2"', '_attn_implementation="sdpa"'),
    ]
else:
    edits = [("src/model/spec.py", 'map_location="cpu", weights_only=False)', 'map_location="cpu", weights_only=True)')]
plan = {}
for rel, old, new in edits:
    if rel not in plan:
        plan[rel] = (root / rel).read_bytes().decode("utf-8")
    t = plan[rel]
    nl = "\r\n" if "\r\n" in t else "\n"
    o = old.replace("\n", nl); n = new.replace("\n", nl)
    c = t.count(o)
    if c == 1:
        plan[rel] = t.replace(o, n); print("PATCH OK", rel, old.strip().splitlines()[0][:60])
    elif c == 0 and t.count(n) >= 1:
        print("PATCH ALREADY", rel)
    else:
        print("PATCH NG", rel, "count", c); sys.exit(2)
for rel, t in plan.items():
    (root / rel).write_bytes(t.encode("utf-8"))
print("PATCH DONE", mode)