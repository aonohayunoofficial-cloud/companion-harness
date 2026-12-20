import sys, os, time
sys.path.insert(0, os.getcwd())
step = sys.argv[1]
WTS = ["experiments/articulation_xl_quantization_256_token_4/grpo_1400.ckpt", "experiments/skin_vae_2_10_32768/last.ckpt"]
def bpy_ver():
    import bpy
    print("bpy OK", bpy.app.version_string)
if step == "bpy":
    bpy_ver()
elif step == "bpy_torch":
    bpy_ver(); import torch; print("ok bpy->torch", torch.__version__)
elif step == "torch_bpy":
    import torch; bpy_ver(); print("ok torch->bpy")
elif step == "weights":
    import torch
    for p in WTS:
        try:
            ck = torch.load(p, map_location="cpu", weights_only=True)
            print("WONLY OK", p, type(ck).__name__)
        except Exception as e:
            print("WONLY NG", p, type(e).__name__, str(e).replace("\n", " ")[:300])
elif step == "imports":
    import torch
    print("sdp_kernel", hasattr(torch.backends.cuda, "sdp_kernel"))
    for m in ["src.model.michelangelo.models.modules.transformer_blocks", "src.model.skin_vae.autoencoders.miche_transformer_blocks", "src.model.skin_vae.attention_processor", "src.model.skin_vae_model", "src.model.tokenrig", "src.server.spec"]:
        try:
            __import__(m); print("IMPORT OK", m)
        except Exception as e:
            print("IMPORT NG", m, type(e).__name__, str(e).replace("\n", " ")[:300])
elif step == "load":
    import torch
    from src.server.spec import get_model
    t = time.time()
    model = get_model(WTS[0], None, "cuda")
    torch.cuda.synchronize()
    print("LOAD OK sec %.1f alloc_peak %.0f MiB" % (time.time() - t, torch.cuda.max_memory_allocated() / 2**20))
    print("attn", getattr(model.transformer.config, "_attn_implementation", "?"))