#!/usr/bin/env python3
"""Read Xiaohongshu (rednote) notes from share links without login.

Route (verified 2026-12-21): share short link -> 302 with xsec_token params
-> request with mobile UA -> SSR page contains window.__INITIAL_STATE__
with noteData (title/desc/author/counts/images) and first-screen comments.
No login, no cookies, no signing. Bare note IDs without token 404;
desktop UA redirects to login. Comment pagination and search need
login+signing and are intentionally not implemented.
"""
import argparse, json, re, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta

UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
      "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
CST = timezone(timedelta(hours=8))

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.geturl(), r.read().decode("utf-8", "replace")

def extract_url(text):
    m = re.search(r"https?://[^\s\"'<>]+", text)
    return m.group(0).rstrip("，。；、）)") if m else text.strip()

def parse_state(html):
    m = re.search(r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*</script>", html, re.S)
    if not m:
        m = re.search(r"window\.__INITIAL_STATE__\s*=\s*(\{.*)", html, re.S)
    if not m:
        return None
    raw = m.group(1)
    # JS undefined -> null
    raw = re.sub(r":\s*undefined(?=[,}])", ":null", raw)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # trim trailing junk after balanced braces
        depth = 0
        for i, c in enumerate(raw):
            if c == "{": depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return json.loads(raw[:i+1])
        raise

def fmt_time(ms):
    if not ms: return "?"
    return datetime.fromtimestamp(ms/1000, CST).strftime("%Y-%m-%d %H:%M")

def cmd_read(args):
    t0 = time.time()
    url = extract_url(args.link)
    final, html = fetch(url)
    if "/login" in final:
        print("被跳登录页：链接可能缺 xsec_token，或 token 已失效。请用 App 分享出来的完整链接。")
        return 1
    if "/404" in final:
        print("帖子暂时无法浏览（404）：裸 ID 无 token 或 token 失效。请用 App 分享出来的完整链接。")
        return 1
    state = parse_state(html)
    if not state:
        print("页面里没有 __INITIAL_STATE__，可能被风控或页面结构变了。")
        return 1
    nd = (state.get("noteData") or {}).get("data") or {}
    note = nd.get("noteData") or {}
    if not note:
        print("SSR 里没有 noteData，帖子可能已删除或不可见。")
        return 1
    user = note.get("user") or {}
    inter = note.get("interactInfo") or {}
    print(f"标题: {note.get('title') or '(无标题)'}")
    print(f"作者: {user.get('nickName','?')}  时间: {fmt_time(note.get('time'))}  类型: {note.get('type','?')}")
    print(f"点赞 {inter.get('likedCount','?')}  收藏 {inter.get('collectedCount','?')}  评论 {inter.get('commentCount','?')}  分享 {inter.get('shareCount','?')}")
    desc = note.get("desc") or ""
    if args.max_chars and len(desc) > args.max_chars:
        desc = desc[:args.max_chars] + f"\n…(截断，共 {len(note.get('desc') or '')} 字，--max-chars 0 看全文)"
    print(f"\n正文:\n{desc}")
    imgs = note.get("imageList") or []
    if imgs:
        print(f"\n图片 ({len(imgs)}):")
        for im in imgs[:args.max_images]:
            print(f"  {im.get('url','')}")
    cd = nd.get("commentData") or {}
    comments = cd.get("comments") or []
    if comments:
        print(f"\n首屏评论 ({len(comments)}/{cd.get('commentCount','?')}，翻页需登录未接):")
        for c in comments:
            u=c.get("user") or {}; cu=u.get('nickname') or u.get('nickName','?')
            print(f"  [{cu}] {c.get('content','')}  (赞 {c.get('likeCount','?')})")
            for s in (c.get("subComments") or [])[:3]:
                u=s.get("user") or {}; su=u.get('nickname') or u.get('nickName','?')
                print(f"    ↳ [{su}] {s.get('content','')}")
    print(f"\n[hongkit] channel=share-ssr elapsed={time.time()-t0:.1f}s")
    return 0

def main():
    p = argparse.ArgumentParser(description="免登录读小红书分享链接帖子")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("read")
    r.add_argument("link")
    r.add_argument("--max-chars", type=int, default=6000)
    r.add_argument("--max-images", type=int, default=10)
    args = p.parse_args()
    return cmd_read(args)

if __name__ == "__main__":
    sys.exit(main())
