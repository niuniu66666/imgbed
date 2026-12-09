#!/usr/bin/env python3
"""imgfix M0 终推：gitee raw 图床 → Ozon pictures v2 → 稳定确认 → 清空图仓。
前置：gitee 上已建公开仓 L17839948409/imgbed（网页或 API 均可）。
"""
import json, os, subprocess, sys, time, hashlib

sys.path.insert(0, "/home/niuniu/LiuGuoweiWork/hero_imag/cockpit")
from pnl.ozon_cockpit import OzonClientAdapter
from imgfix.archive import Archive
import requests

PID, OFFER = 7286046150, "Интерактивные игруш003ки"
OWNER, REPO = "L17839948409", "imgbed"
D = "/tmp/gitee_imgbed"

manifest = {int(k): v for k, v in json.load(open("/tmp/gitee_imgbed_manifest.json")).items()}
orig = [json.load(open("/tmp/imgfix_m0_pre.json"))[str(i)] for i in range(10)]

def sh(*a, **kw):
    return subprocess.run(a, cwd=D, check=True, capture_output=True, text=True)

# ① 推图仓
print("== ① git push ==")
print(sh("git", "push", "-u", "origin", "master").stderr.strip()[-120:])

# ② raw URL 本地验证（giteeusercontent 百度CDN边缘对每请求抽风，逐张带重试；
#    git push 已保证字节完整，此处只为抽查，真判官=Ozon per-URL errors）
urls = {idx: f"https://gitee.com/{OWNER}/{REPO}/raw/master/{v['file']}" for idx, v in manifest.items()}
print("== ② raw URL 验证（逐张重试×5） ==")
verified = set()
for round_ in range(5):
    for idx, u in urls.items():
        if idx in verified:
            continue
        try:
            r = requests.get(u, timeout=30)
            if (r.status_code == 200 and r.headers.get("content-type", "").startswith("image/")
                    and len(r.content) == manifest[idx]["bytes"]):
                verified.add(idx)
        except Exception:
            pass
    if len(verified) == 10:
        break
    print(f"  第{round_+1}轮: {len(verified)}/10 就绪，8s 后重试"); time.sleep(8)
print(f"  本地验证 {len(verified)}/10 字节精确匹配（未过的由 Ozon 终判，git 内字节已保证）")

# ③ 传回（副图组全量替换，主图不动）
print("== ③ pictures v2 传回 ==")
ad = OzonClientAdapter()
r = ad.import_images(PID, [urls[i] for i in range(10)], offer_id=OFFER)
print(" ", r)
H = {"Client-Id": os.environ["OZON_CLIENT_ID"], "Api-Key": os.environ["OZON_API_KEY"]}
def state():
    it = requests.post("https://api-seller.ozon.ru/v2/product/pictures/info",
                       json={"product_id": [PID]}, headers=H, timeout=30).json()["items"][0]
    return it.get("photo") or [], it.get("errors") or []

# ④ 稳定确认：10张全转存成 ozonstatic + 零错误 + 连续3次一致
print("== ④ 稳定性轮询（错误会迟到60~120s，宁慢勿早）==")
clean = 0; ok = False
for i in range(12):
    time.sleep(30)
    gal, errs = state()
    n_static = sum(1 for u in gal if "static" in u)
    cur_ok = len(gal) == 10 and n_static == 10 and not errs
    clean = clean + 1 if cur_ok else 0
    print(f"  [{(i+1)*30}s] 副图组{len(gal)} · 转存{n_static} · 错误{len(errs)} · 连续干净{clean}")
    if errs:
        for e in errs[:3]: print("   err:", (e.get("url") or "")[:70], "|", e.get("message", "")[:80])
    if clean >= 3:
        ok = True; break

# ⑤ 入档 + 清仓 / 回滚
arc = Archive()
if ok:
    print("== ⑤ 转存确认，入档 + 清空图仓 ==")
    for idx, v in manifest.items():
        arc.mark_upload(v["row_id"], "uploaded", hosted_url=urls[idx], resp="gitee raw 传回转存确认(12-09 M0)")
    sh("git", "checkout", "-q", "--orphan", "clean")
    sh("git", "rm", "-rqf", ".")
    sh("git", "commit", "-q", "--allow-empty", "-m", "clean")
    sh("git", "branch", "-M", "master")
    sh("git", "push", "-qf", "origin", "master")
    print("  图仓已清空（orphan 强推，历史截断；服务端旧对象待其GC，彻底抹除可网页删仓）")
    print("✅ M0 终推完成：副图组=10张修正图(ozonstatic)，主图原样")
else:
    print("== ⑤ 未站稳，回滚原图 + 标失败 ==")
    for idx, v in manifest.items():
        arc.mark_upload(v["row_id"], "upload_failed", hosted_url=urls[idx], resp="gitee raw 传回未稳定")
    print("  回滚:", ad.import_images(PID, orig[1:], offer_id=OFFER))
    print("❌ M0 未成功（详见上面错误行）")
arc.close()
