#!/usr/bin/env python3
"""muse-heikit — 免登录读小黑盒帖子（只读，公开通道）。

通道事实（2026-12-20 实测）：
- 帖子页 https://www.xiaoheihe.cn/app/bbs/link/<id> 服务端直出静态正文
  <article id="post-static" data-post-id="...">，含标题/作者/时间/正文/图片，
  无需登录、无需签名。read 走这条。
- 图文短帖无静态正文，详情走 api.xiaoheihe.cn/bbs/app/link/tree，需 Web 端
  hkey 签名（纯前端算法，主人 2026-12-20 批准复现）。read 静态失败自动落
  签名接口。仍不登录、不带账号 cookie、只读。
- search 走同签名 /bbs/app/api/general/search/v1（search_type=link，Web 端
  搜索页同款参数，2026-12-20 从页面 bundle 定位并实测通）；hot 走
  /bbs/app/feeds。搜索接口在前端验证码名单内，正常签名请求实测直通，
  若被风控要求验证码则如实报错，不绕验证码。
"""
import argparse
import hashlib
import html
import json
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
BASE = "https://www.xiaoheihe.cn"
API = "https://api.xiaoheihe.cn"


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": BASE + "/"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read().decode("utf-8", "ignore")


def normalize_link(raw):
    """接受完整链接、分享文本里的链接、或裸 link id（12 位十六进制/数字）。"""
    m = re.search(r"xiaoheihe\.cn/app/bbs/link/([0-9a-zA-Z]+)", raw)
    if m:
        return m.group(1)
    m = re.search(r"link_id=([0-9a-zA-Z]+)", raw)
    if m:
        return m.group(1)
    raw = raw.strip()
    if re.fullmatch(r"[0-9a-zA-Z]{6,32}", raw):
        return raw
    return None


class ArticleParser(HTMLParser):
    """抽 post-static 静态正文：标题、作者、时间、段落、图片。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_article = False
        self.depth = 0
        self.post_id = None
        self.title = ""
        self.author = ""
        self.time_text = ""
        self.time_iso = ""
        self.blocks = []          # 正文段落（纯文本）
        self.images = []
        self._tag = None
        self._buf = []
        self._seen_h1 = False
        self._seen_author = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "article" and a.get("id") == "post-static":
            self.in_article = True
            self.depth = 1
            self.post_id = a.get("data-post-id")
            return
        if not self.in_article:
            return
        if tag in ("article", "div", "section", "ul", "ol"):
            self.depth += 1
        if tag == "img" and a.get("src"):
            self.images.append(a["src"])
        if tag == "time":
            self.time_iso = a.get("datetime", "")
        if tag in ("h1", "h2", "h3", "h4", "p", "li", "time"):
            self._flush()
            self._tag = tag
            self._buf = []
        elif tag == "br":
            self._buf.append("\n")

    def handle_endtag(self, tag):
        if not self.in_article:
            return
        if tag in ("h1", "h2", "h3", "h4", "p", "li", "time") and tag == self._tag:
            self._flush()
            self._tag = None
        if tag in ("article", "div", "section", "ul", "ol"):
            self.depth -= 1
            if self.depth <= 0:
                self.in_article = False

    def handle_data(self, data):
        if self.in_article and self._tag:
            self._buf.append(data)

    def _flush(self):
        if not self._tag:
            return
        text = re.sub(r"[ \t]+", " ", "".join(self._buf)).strip()
        text = re.sub(r"\n{2,}", "\n", text)
        if not text:
            return
        if self._tag == "h1" and not self._seen_h1:
            self.title = text
            self._seen_h1 = True
        elif self._tag == "time":
            self.time_text = text
        elif self._tag == "p" and self._seen_h1 and not self._seen_author and not self.blocks:
            self.author = text
            self._seen_author = True
        else:
            prefix = "## " if self._tag in ("h2", "h3", "h4") else ("- " if self._tag == "li" else "")
            self.blocks.append(prefix + text)


# --- Web 端 hkey 签名（纯前端算法，公开 JS bundle 同款；主人 2026-12-20 批准复现）---
_SIGN_CS = "AB45STUVWZEFGJ6CH01D237IXYPQRKLMN89"


def _vm(e):
    return (255 & ((e << 1) ^ 27)) if e & 128 else e << 1


def _qm(e):
    return _vm(e) ^ e


def _dm(e):
    return _qm(_vm(e))


def _ym(e):
    return _dm(_qm(_vm(e)))


def _gm(e):
    return _ym(e) ^ _dm(e) ^ _qm(e)


def _km(a):
    e = a[:]
    t = [_gm(e[0]) ^ _ym(e[1]) ^ _dm(e[2]) ^ _qm(e[3]),
         _qm(e[0]) ^ _gm(e[1]) ^ _ym(e[2]) ^ _dm(e[3]),
         _dm(e[0]) ^ _qm(e[1]) ^ _gm(e[2]) ^ _ym(e[3]),
         _ym(e[0]) ^ _dm(e[1]) ^ _qm(e[2]) ^ _gm(e[3])]
    e[:4] = t
    return e


def _map_cs(s, cut=0):
    cs = _SIGN_CS[:cut] if cut else _SIGN_CS
    return "".join(cs[ord(c) % len(cs)] for c in s)


def make_hkey(path, ts, nonce):
    parts = [x for x in path.split("/") if x]
    norm = "/" + "/".join(parts) + "/"
    comps = [_map_cs(str(ts), -2), _map_cs(norm), _map_cs(nonce)]
    inter = "".join(comps[j][k] for k in range(max(map(len, comps)))
                    for j in range(3) if k < len(comps[j]))[:20]
    md = hashlib.md5(inter.encode()).hexdigest()
    return _map_cs(md[:5], -4) + f"{sum(_km([ord(c) for c in md[-6:]])) % 100:02d}"


def signed_api(path, params):
    ts = int(time.time())
    nonce = "".join(random.choice("0123456789ABCDEF") for _ in range(32))
    q = {
        "os_type": "web", "app": "heybox", "client_type": "web",
        "version": "999.0.4", "web_version": "2.5", "x_client_type": "web",
        "x_app": "heybox_website", "heybox_id": "", "x_os_type": "Windows",
        "device_info": "Chrome",
        "device_id": "".join(random.choice("0123456789abcdef") for _ in range(32)),
        "hkey": make_hkey(path, ts, nonce), "_time": ts, "nonce": nonce,
    }
    q.update(params)
    url = f"{API}{path}?" + urllib.parse.urlencode(q)
    status, body = fetch(url, timeout=15)
    return json.loads(body)


def read_via_api(link_id, args, t0):
    """签名接口读帖子详情（图文短帖通道）。成功返回 0，失败返回 None。"""
    try:
        data = signed_api("/bbs/app/link/tree", {
            "link_id": link_id, "is_share": 1, "offset": 0, "limit": 3,
            "use_concept_type": "",
        })
    except Exception as e:
        print(f"签名接口请求失败: {e}", file=sys.stderr)
        return None
    if data.get("status") != "ok":
        print(f"签名接口报错: {data.get('msg') or data.get('status')}", file=sys.stderr)
        return None
    link = (data.get("result") or {}).get("link") or {}
    if not link:
        return None
    user = link.get("user") or {}
    print(f"# {link.get('title') or '(无标题)'}")
    meta = []
    if user.get("username"):
        meta.append(f"作者: {user['username']}")
    if link.get("create_at"):
        meta.append("时间: " + time.strftime(
            "%Y-%m-%d %H:%M", time.localtime(link["create_at"])))
    if link.get("ip_location"):
        meta.append(f"IP属地: {link['ip_location']}")
    meta.append(f"post_id: {link.get('linkid')}")
    print(" | ".join(meta))
    print(f"点赞 {link.get('link_award_num')} · 收藏 {link.get('favour_count')} · "
          f"评论 {link.get('comment_num')}")
    print(f"链接: {BASE}/app/bbs/link/{link_id}")
    print()
    blocks, images = [], []
    try:
        for b in json.loads(link.get("text") or "[]"):
            if b.get("type") == "text" and b.get("text"):
                blocks.append(html.unescape(b["text"]))
            elif b.get("type") == "img" and b.get("url"):
                images.append(b["url"])
            elif b.get("type") == "html" and b.get("text"):
                blocks.append(re.sub(r"<[^>]+>", "", html.unescape(b["text"])).strip())
    except (json.JSONDecodeError, TypeError):
        if link.get("description"):
            blocks.append(link["description"])
    body = "\n\n".join(x for x in blocks if x)
    if args.max_chars and len(body) > args.max_chars:
        body = body[: args.max_chars] + f"\n\n…（正文截断，全文 {len(body)} 字，--max-chars 0 看全部）"
    print(body)
    if images:
        print(f"\n图片 {len(images)} 张:")
        for src in images[: args.max_images]:
            print(f"  {src}")
    print(f"[heikit] channel=api-signed elapsed={time.time()-t0:.1f}s")
    return 0


def cmd_read(args):
    t0 = time.time()
    link_id = normalize_link(args.link)
    if not link_id:
        print("无法识别小黑盒帖子链接，期望形如 https://www.xiaoheihe.cn/app/bbs/link/<id>", file=sys.stderr)
        return 2
    url = f"{BASE}/app/bbs/link/{link_id}"
    try:
        status, page = fetch(url)
    except urllib.error.HTTPError as e:
        print(f"抓取失败 HTTP {e.code}: {url}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"抓取失败: {e}", file=sys.stderr)
        return 1

    p = ArticleParser()
    p.feed(page)
    if not p.title and not p.blocks:
        # 图文短帖无静态正文，落签名接口
        rc = read_via_api(link_id, args, t0)
        if rc is not None:
            return rc
        m = re.search(r"<title>([^<]*)</title>", page)
        print(f"页面无静态正文且签名接口失败（可能帖子已删/需登录可见）。title={m.group(1) if m else '?'}", file=sys.stderr)
        return 1

    print(f"# {p.title}")
    meta = []
    if p.author:
        meta.append(f"作者: {p.author}")
    if p.time_text:
        meta.append(f"时间: {p.time_text}")
    if p.post_id:
        meta.append(f"post_id: {p.post_id}")
    print(" | ".join(meta))
    print(f"链接: {url}")
    print()
    body = "\n\n".join(p.blocks)
    if args.max_chars and len(body) > args.max_chars:
        body = body[: args.max_chars] + f"\n\n…（正文截断，全文 {len(body)} 字，--max-chars 0 看全部）"
    print(body)
    if p.images:
        print(f"\n图片 {len(p.images)} 张:")
        for src in p.images[: args.max_images]:
            print(f"  {src}")
    print("\n（静态正文通道不含点赞/评论数）")
    print(f"[heikit] channel=web-ssr-static elapsed={time.time()-t0:.1f}s")
    return 0


def cmd_search(args):
    """签名接口站内搜帖（Web 搜索页同款：search_type=link 只看内容）。"""
    t0 = time.time()
    try:
        data = signed_api("/bbs/app/api/general/search/v1", {
            "q": args.keyword, "search_type": "link", "is_pull_down": 0,
            "offset": 0, "limit": 30, "dw": 628,
        })
    except Exception as e:
        print(f"search 失败: {e}")
        print(f"兜底：用网页搜索 site:xiaoheihe.cn/app/bbs/link {args.keyword} 找帖，再用 heikit read 读。")
        print(f"[heikit] channel=api-signed elapsed={time.time()-t0:.1f}s")
        return 1
    if data.get("status") != "ok":
        print(f"search 失败: {data.get('msg') or data.get('status')}"
              "（该接口在前端验证码名单内，可能被风控要求验证码；不绕验证码）")
        print(f"兜底：用网页搜索 site:xiaoheihe.cn/app/bbs/link {args.keyword} 找帖，再用 heikit read 读。")
        print(f"[heikit] channel=api-signed elapsed={time.time()-t0:.1f}s")
        return 1
    items = (data.get("result") or {}).get("items") or []
    links = [i["info"] for i in items if i.get("type") == "link" and i.get("info")]
    print(f"搜索「{args.keyword}」共 {len(links)} 条帖子（第一页），显示前 {min(args.limit, len(links))} 条：")
    for i, l in enumerate(links[: args.limit], 1):
        m = re.search(r"link_id=([0-9a-zA-Z]+)", l.get("share_url") or "")
        link_id = m.group(1) if m else ""
        title = re.sub(r"<[^>]+>", "", html.unescape(l.get("title") or "")).strip()
        print(f"{i}. {title or '(无标题)'}")
        meta = []
        user = l.get("user") or {}
        if user.get("username"):
            meta.append(f"作者: {user['username']}")
        if l.get("create_at"):
            meta.append("时间: " + time.strftime(
                "%Y-%m-%d %H:%M", time.localtime(l["create_at"])))
        meta.append(f"点赞 {l.get('link_award_num')} · 评论 {l.get('comment_num')}")
        if link_id:
            meta.append(f"link_id: {link_id}")
        print("   " + " | ".join(meta))
        desc = re.sub(r"<[^>]+>", "", html.unescape(l.get("description") or ""))
        desc = desc.replace("\n", " ").strip()
        if desc:
            print(f"   {desc[:100]}")
        if link_id:
            print(f"   {BASE}/app/bbs/link/{link_id}")
    print(f"[heikit] channel=api-signed elapsed={time.time()-t0:.1f}s")
    return 0


def cmd_hot(args):
    t0 = time.time()
    try:
        data = signed_api("/bbs/app/feeds", {"pull": 0, "offset": 0, "heybox_id": -1})
    except Exception as e:
        print(f"hot 失败: {e}")
        print(f"[heikit] channel=api-signed elapsed={time.time()-t0:.1f}s")
        return 1
    if data.get("status") != "ok":
        print(f"hot 失败: {data.get('msg') or data.get('status')}")
        print(f"[heikit] channel=api-signed elapsed={time.time()-t0:.1f}s")
        return 1
    links = (data.get("result") or {}).get("links") or []
    for i, l in enumerate(links[:20], 1):
        print(f"{i}. {l.get('title')}")
        desc = (l.get("description") or "").replace("\n", " ")[:100]
        if desc:
            print(f"   {desc}")
    print(f"[heikit] channel=api-signed elapsed={time.time()-t0:.1f}s")
    return 0

def main():
    ap = argparse.ArgumentParser(prog="heikit", description="免登录读小黑盒帖子（只读）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("read", help="读帖子正文")
    r.add_argument("link", help="帖子链接或 link id")
    r.add_argument("--max-chars", type=int, default=6000, help="正文截断字数，0=不截断")
    r.add_argument("--max-images", type=int, default=10)
    r.set_defaults(fn=cmd_read)

    s = sub.add_parser("search", help="站内搜帖（签名接口，search_type=link）")
    s.add_argument("keyword")
    s.add_argument("--limit", type=int, default=10, help="显示条数（默认 10，第一页共约 10 条帖子）")
    s.set_defaults(fn=cmd_search)

    h = sub.add_parser("hot", help="热门/推荐 feed（签名接口）")
    h.set_defaults(fn=cmd_hot)

    args = ap.parse_args()
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
