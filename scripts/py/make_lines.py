# -*- coding: utf-8 -*-
# make_lines.py — lines.json の全行を AivisSpeech（常駐サービス経由）で一括生成
#   python make_lines.py <lines.json> <outdir> [--spk 888753760] [--speed 0.95] [--inton 1.0]
#                        [--svc http://127.0.0.1:10102] [--engine http://127.0.0.1:10101]
#   出力: <outdir>/<id>.wav  ＋ <outdir>/manifest.csv
#   常駐サービスが無ければエンジンを直接叩く（キャッシュなし）
import sys, os, json, time, urllib.parse, urllib.request

def parse():
    a = sys.argv[1:]
    if len(a) < 2:
        print("usage: make_lines.py <lines.json> <outdir> [--spk N] [--speed F] [--inton F] [--svc URL] [--engine URL]")
        raise SystemExit(2)
    cfg = {"json": a[0], "out": a[1], "spk": 888753760, "speed": 0.95, "inton": 1.0,
           "svc": "http://127.0.0.1:10102", "engine": "http://127.0.0.1:10101"}
    i = 2
    while i < len(a) - 1:
        k = a[i].lstrip('-')
        v = a[i + 1]
        cfg[k] = v
        i += 2
    cfg["spk"] = int(cfg["spk"]); cfg["speed"] = float(cfg["speed"]); cfg["inton"] = float(cfg["inton"])
    return cfg

def synth_direct(text, spk, speed, inton, engine):
    q = urllib.parse.quote(text)
    req = urllib.request.Request("%s/audio_query?text=%s&speaker=%d" % (engine, q, spk), data=b"", method="POST")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    with urllib.request.urlopen(req, timeout=60) as r:
        query = json.loads(r.read().decode("utf-8"))
    query["speedScale"] = speed
    query["intonationScale"] = inton
    body = json.dumps(query, ensure_ascii=False).encode("utf-8")
    req2 = urllib.request.Request("%s/synthesis?speaker=%d" % (engine, spk), data=body, method="POST")
    req2.add_header("Content-Type", "application/json; charset=utf-8")
    with urllib.request.urlopen(req2, timeout=180) as r:
        return r.read()

def synth_svc(text, spk, speed, inton, svc):
    url = "%s/say?text=%s&spk=%d&speed=%.2f&inton=%.2f" % (svc, urllib.parse.quote(text), spk, speed, inton)
    with urllib.request.urlopen(url, timeout=180) as r:
        return r.read(), r.headers.get("X-Cache", "?")

def main():
    c = parse()
    rows = json.load(open(c["json"], encoding="utf-8"))
    os.makedirs(c["out"], exist_ok=True)
    use_svc = True
    try:
        with urllib.request.urlopen(c["svc"] + "/health", timeout=5) as r:
            h = json.loads(r.read().decode("utf-8"))
        print("service: %s svc=%s version=%s" % (c["svc"], h.get("svc"), h.get("version")), flush=True)
    except Exception as e:
        print("service 不可 (%r) -> エンジン直叩き（キャッシュなし）" % (e,), flush=True)
        use_svc = False

    man = os.path.join(c["out"], "manifest.csv")
    new = not os.path.exists(man)
    ok = 0; fail = []
    with open(man, "a", encoding="utf-8-sig", newline="") as f:
        if new:
            f.write("id,cat,text,file,ms,bytes,cache\r\n")
        for n, row in enumerate(rows, 1):
            dst = os.path.join(c["out"], row["id"] + ".wav")
            t = time.time()
            try:
                if use_svc:
                    wav, cache = synth_svc(row["text"], c["spk"], c["speed"], c["inton"], c["svc"])
                else:
                    wav, cache = synth_direct(row["text"], c["spk"], c["speed"], c["inton"], c["engine"]), "-"
                if len(wav) < 2000:
                    raise RuntimeError("wav too small %d B" % len(wav))
                tmp = dst + ".part"
                with open(tmp, "wb") as g:
                    g.write(wav)
                os.replace(tmp, dst)
                ms = int((time.time() - t) * 1000)
                ok += 1
                f.write('%s,%s,"%s",%s,%d,%d,%s\r\n' % (row["id"], row["cat"], row["text"].replace('"', '""'),
                                                        row["id"] + ".wav", ms, len(wav), cache))
                print("%3d/%d  %-9s %5dms %6.1fKB %s | %s" % (n, len(rows), row["id"], ms, len(wav)/1024, cache, row["text"]), flush=True)
            except Exception as e:
                fail.append(row["id"])
                print("%3d/%d  %-9s FAIL %r | %s" % (n, len(rows), row["id"], e, row["text"]), flush=True)
    print("\n完了 %d / %d  (失敗 %s)" % (ok, len(rows), ",".join(fail) if fail else "なし"), flush=True)
    print("出力 %s" % os.path.abspath(c["out"]), flush=True)
    print("台帳 %s" % os.path.abspath(man), flush=True)
    raise SystemExit(0 if not fail else 2)

if __name__ == "__main__":
    main()
