#!/usr/bin/env python3
"""muse-heikit — 免登录读小黑盒帖子（只读，公开通道）。

通道事实（2026-12-20 实测）：
- 帖子页 https://www.xiaoheihe.cn/app/bbs/link/<id> 服务端直出静态正文
  <article id="post-static" data-post-id="...">，含标题/作者/时间/正文/图片，
  无需登录、无需签名。read 走这条。
- 评论、点赞数、搜索、热门 feed 走 api.xiaoheihe.cn，需要 hkey 签名参数；
  无签名请求实测返回 404 或 {"status":"failed"}。本工具不逆向签名、
  不模拟登录，search/hot 只做一次无签名探活并如实报错。
"""
import argparse
import html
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
    m = re.search(r"link_id=([0-9]+)", raw)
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
        m = re.search(r"<title>([^<]*)</title>", page)
        print(f"页面无静态正文（可能帖子已删/需登录可见）。title={m.group(1) if m else '?'}", file=sys.stderr)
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
    print("\n（点赞/评论数与评论区走签名接口，免登录通道拿不到，未显示）")
    print(f"[heikit] channel=web-ssr-static elapsed={time.time()-t0:.1f}s")
    return 0


def _probe_signed_api(path, params):
    """无签名探活一次，如实报告。返回 (ok, 说明)。"""
    url = f"{API}{path}?" + urllib.parse.urlencode(params)
    try:
        status, body = fetch(url, timeout=15)
        if '"status":"ok"' in body or '"status": "ok"' in body:
            return True, body[:2000]
        return False, f"HTTP {status} 响应: {body[:200]}"
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}（无签名被拒）"
    except Exception as e:
        return False, str(e)


def cmd_search(args):
    t0 = time.time()
    ok, info = _probe_signed_api("/bbs/app/api/search", {
        "search_text": args.keyword, "os_type": "web", "x_client_type": "web",
    })
    if ok:
        print(info)
    else:
        print(f"search 不可用：小黑盒搜索接口需要 hkey 签名，无签名探活结果 {info}。")
        print(f"兜底：用网页搜索 site:xiaoheihe.cn/app/bbs/link {args.keyword} 找帖，再用 heikit read 读。")
    print(f"[heikit] channel=api-unsigned-probe elapsed={time.time()-t0:.1f}s")
    return 0 if ok else 1


def cmd_hot(args):
    t0 = time.time()
    ok, info = _probe_signed_api("/bbs/app/feeds", {
        "pull": 0, "offset": 0, "heybox_id": -1, "os_type": "web", "x_client_type": "web",
    })
    if ok:
        print(info)
    else:
        print(f"hot 不可用：小黑盒推荐 feed 接口需要 hkey 签名，无签名探活结果 {info}。")
        print("兜底：活浏览器开 https://www.xiaoheihe.cn/ 看推荐流（不登录可见部分）。")
    print(f"[heikit] channel=api-unsigned-probe elapsed={time.time()-t0:.1f}s")
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(prog="heikit", description="免登录读小黑盒帖子（只读）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("read", help="读帖子正文")
    r.add_argument("link", help="帖子链接或 link id")
    r.add_argument("--max-chars", type=int, default=6000, help="正文截断字数，0=不截断")
    r.add_argument("--max-images", type=int, default=10)
    r.set_defaults(fn=cmd_read)

    s = sub.add_parser("search", help="搜索帖子（接口需签名，见 SKILL.md 限制）")
    s.add_argument("keyword")
    s.set_defaults(fn=cmd_search)

    h = sub.add_parser("hot", help="热门/推荐（接口需签名，见 SKILL.md 限制）")
    h.set_defaults(fn=cmd_hot)

    args = ap.parse_args()
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
