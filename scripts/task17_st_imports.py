import sys, os, importlib, pathlib
sys.path.insert(0, os.getcwd())
for m in ["scipy", "diffusers", "transformers", "gradio", "requests", "bpy"]:
    try:
        x = importlib.import_module(m); print("PKG OK", m, getattr(x, "__version__", getattr(getattr(x, "app", None), "version_string", "?")))
    except Exception as e:
        print("PKG NG", m, type(e).__name__, str(e).replace("\n", " ")[:200])
mods = []
for d in ["src/model", "src/data", "src/tokenizer", "src/rig_package"]:
    for p in sorted(pathlib.Path(d).rglob("*.py")):
        m = ".".join(p.with_suffix("").parts)
        if m.endswith(".__init__"): m = m[:-9]
        mods.append(m)
mods.append("src.server.spec")
ng = 0
for m in mods:
    try:
        importlib.import_module(m)
    except Exception as e:
        ng += 1; print("IMPORT NG", m, type(e).__name__, str(e).replace("\n", " ")[:220])
print("IMPORT DONE modules %d ng %d" % (len(mods), ng))