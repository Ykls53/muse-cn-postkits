#!/usr/bin/env python3
"""bilikit — 免登录读 B站（哔哩哔哩）公开接口。

只用公开接口，不登录、不带任何账号 cookie、不做签名绕风控。
唯一 cookie 是访问首页时服务端下发的匿名 buvid3（游客标识，非账号凭据），
没有它 api.bilibili.com 直接回 412。被风控（412 / -352 / -509）时如实报错。
"""
import argparse
import gzip
import html
import http.cookiejar
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Referer": "https://www.bilibili.com/",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Accept-Encoding": "gzip",
}
API = "https://api.bilibili.com"
CST = timezone(timedelta(hours=8))
_start = time.time()
_opener = None
_channel = "api.bilibili.com"


class BiliError(Exception):
    pass


def _get_opener():
    """建会话并先访首页拿匿名 buvid3，否则接口回 412。"""
    global _opener
    if _opener is None:
        cj = http.cookiejar.CookieJar()
        _opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(cj))
        try:
            _raw("https://www.bilibili.com/")
        except BiliError:
            pass
    return _opener


def _raw(url):
    req = urllib.request.Request(url, headers=UA)
    try:
        with _get_opener().open(req, timeout=20) as r:
            body = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            return body.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 412:
            raise BiliError(
                "HTTP 412：被 B站风控拦截（当前出口 IP 可能被限）。"
                "本工具不登录、不绕风控，请稍后再试或换网络出口。")
        raise BiliError(f"HTTP {e.code} 请求失败：{url}")
    except urllib.error.URLError as e:
        raise BiliError(f"网络错误：{e.reason}（{url}）")


def api(path, **params):
    url = API + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    text = _raw(url)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise BiliError(f"接口返回非 JSON：{text[:200]}")
    code = data.get("code")
    if code != 0:
        msg = data.get("message", "")
        if code == -352:
            raise BiliError("code=-352 风控校验失败：该接口对游客限流，"
                            "本工具不登录、不绕风控。")
        if code == -509:
            raise BiliError("code=-509 请求过于频繁，请稍后再试。")
        if code == -404:
            raise BiliError("code=-404 内容不存在（可能已删除或 ID 有误）。")
        raise BiliError(f"接口报错 code={code} message={msg}")
    return data.get("data") or {}


def fmt_num(n):
    if n is None:
        return "-"
    n = int(n)
    if n >= 100_000_000:
        return f"{n / 1e8:.2f}亿"
    if n >= 10_000:
        return f"{n / 1e4:.1f}万"
    return str(n)


def fmt_time(ts):
    if not ts:
        return "-"
    return datetime.fromtimestamp(int(ts), CST).strftime("%Y-%m-%d %H:%M")


def clean(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def resolve_short(s):
    """b23.tv 短链先解析成真实链接再识别 ID；解析结果只在内部用，不打印
    （跳转地址里可能带 share_mid 之类分享者信息）。非短链原样返回。"""
    m = re.search(r"https?://b23\.tv/[0-9A-Za-z]+", s or "")
    if not m:
        return s
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(m.group(0), headers=UA, method="HEAD")
    try:
        with opener.open(req, timeout=20) as r:
            return r.headers.get("Location") or s
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location") if e.headers else None
        if loc:
            return loc
        raise BiliError(f"b23.tv 短链解析失败：HTTP {e.code}")
    except urllib.error.URLError as e:
        raise BiliError(f"b23.tv 短链解析失败：{e.reason}")


def parse_bvid(s):
    m = re.search(r"(BV[0-9A-Za-z]{10})", s or "")
    return m.group(1) if m else None


def parse_aid(s):
    m = re.search(r"(?:av|aid[=/])(\d+)", s or "", re.I)
    return m.group(1) if m else None


def cmd_read(args):
    args.target = resolve_short(args.target)
    if "mall.bilibili.com" in args.target or "itemsId=" in args.target:
        return cmd_mall(args)
    bvid = parse_bvid(args.target)
    aid = parse_aid(args.target)
    if bvid:
        d = api("/x/web-interface/view", bvid=bvid)
    elif aid:
        d = api("/x/web-interface/view", aid=aid)
    else:
        raise BiliError("没识别出 BV 号或 av 号，请给视频链接或 BV 号。")
    st = d.get("stat") or {}
    owner = d.get("owner") or {}
    print(f"【{d.get('title')}】")
    print(f"UP主：{owner.get('name')} (UID {owner.get('mid')})  "
          f"发布：{fmt_time(d.get('pubdate'))}  时长：{d.get('duration')}秒")
    print(f"播放 {fmt_num(st.get('view'))} · 点赞 {fmt_num(st.get('like'))} · "
          f"投币 {fmt_num(st.get('coin'))} · 收藏 {fmt_num(st.get('favorite'))} · "
          f"弹幕 {fmt_num(st.get('danmaku'))} · 评论 {fmt_num(st.get('reply'))} · "
          f"分享 {fmt_num(st.get('share'))}")
    desc = (d.get("desc") or "").strip()
    if desc:
        print(f"简介：{desc[:500]}")
    print(f"链接：https://www.bilibili.com/video/{d.get('bvid')}")
    if args.comments > 0:
        try:
            c = api("/x/v2/reply/main", type=1, oid=d["aid"], mode=3,
                    next=0, ps=args.comments)
            replies = c.get("replies") or []
            total = (c.get("cursor") or {}).get("all_count")
            print(f"\n热门评论（共 {fmt_num(total)} 条）：")
            for r in replies[:args.comments]:
                m = r.get("member") or {}
                content = clean((r.get("content") or {}).get("message"))
                print(f"- {m.get('uname')}（赞 {fmt_num(r.get('like'))}）：{content[:200]}")
        except BiliError as e:
            print(f"\n评论读取失败：{e}")


def _dynamic_text(item):
    mods = item.get("modules") or {}
    author = mods.get("module_author") or {}
    lines = []
    if author.get("name"):
        lines.append(f"作者：{author['name']}  {author.get('pub_time') or ''}")
    dyn = mods.get("module_dynamic") or {}
    desc = dyn.get("desc") or {}
    if desc.get("text"):
        lines.append(desc["text"])
    major = dyn.get("major") or {}
    opus = major.get("opus") or {}
    if opus.get("title"):
        lines.append(f"标题：{opus['title']}")
    summary = (opus.get("summary") or {}).get("text")
    if summary:
        lines.append(summary)
    archive = major.get("archive") or {}
    if archive.get("title"):
        lines.append(f"[视频] {archive['title']} "
                     f"https://www.bilibili.com/video/{archive.get('bvid', '')}")
    article = major.get("article") or {}
    if article.get("title"):
        lines.append(f"[专栏] {article['title']}")
        if article.get("desc"):
            lines.append(article["desc"])
    stat = mods.get("module_stat") or {}
    parts = []
    for k, label in (("like", "点赞"), ("comment", "评论"), ("forward", "转发")):
        v = (stat.get(k) or {}).get("count")
        if v is not None:
            parts.append(f"{label} {fmt_num(v)}")
    if parts:
        lines.append(" · ".join(parts))
    return lines


def cmd_dynamic(args):
    target = resolve_short(args.target)
    m = re.search(r"(?:cv|read/cv)(\d+)", target, re.I)
    if m or ("read/" in target):
        cv = m.group(1) if m else re.search(r"(\d+)", target).group(1)
        d = api("/x/article/viewinfo", id=cv)
        st = d.get("stats") or {}
        print(f"【专栏】{d.get('title')}")
        print(f"作者：{d.get('author_name')} (UID {d.get('mid')})")
        print(f"阅读 {fmt_num(st.get('view'))} · 点赞 {fmt_num(st.get('like'))} · "
              f"投币 {fmt_num(st.get('coin'))} · 收藏 {fmt_num(st.get('favorite'))} · "
              f"评论 {fmt_num(st.get('reply'))}")
        print(f"链接：https://www.bilibili.com/read/cv{cv}")
        print("（专栏正文接口对游客限流 -509，只能拿到标题与数据；"
              "正文请开链接看或用活浏览器读。）")
        return
    m = re.search(r"(?:opus/|dynamic/|t\.bilibili\.com/)(\d+)", target)
    dyn_id = m.group(1) if m else (target if target.isdigit() else None)
    if not dyn_id:
        raise BiliError("没识别出动态 ID 或 cv 号，请给动态/opus/专栏链接。")
    d = api("/x/polymer/web-dynamic/v1/detail", id=dyn_id)
    item = d.get("item") or {}
    if not item or item.get("type") == "DYNAMIC_TYPE_NONE" \
            or not item.get("visible", True):
        raise BiliError("动态不存在或不可见（可能已删除、仅粉丝可见或 ID 有误）。")
    for line in _dynamic_text(item):
        print(line)
    print(f"链接：https://t.bilibili.com/{dyn_id}")


def cmd_search(args):
    d = api("/x/web-interface/search/type", search_type="video",
            keyword=args.keyword, page=1, order=args.order)
    results = d.get("result") or []
    print(f"搜索「{args.keyword}」共 {fmt_num(d.get('numResults'))} 个视频，"
          f"前 {min(args.count, len(results))} 条：")
    for r in results[:args.count]:
        print(f"- {clean(r.get('title'))}")
        print(f"  {r.get('author')} · 播放 {fmt_num(r.get('play'))} · "
              f"弹幕 {fmt_num(r.get('video_review'))} · {fmt_time(r.get('pubdate'))} · "
              f"https://www.bilibili.com/video/{r.get('bvid')}")


def cmd_user(args):
    args.target = resolve_short(args.target)
    m = re.search(r"space\.bilibili\.com/(\d+)", args.target)
    mid = m.group(1) if m else (args.target if args.target.isdigit() else None)
    if not mid:
        raise BiliError("没识别出 UID，请给 UID 数字或空间链接。")
    info = api("/x/space/acc/info", mid=mid)
    print(f"【{info.get('name')}】UID {mid} · Lv{info.get('level')}")
    if info.get("sign"):
        print(f"签名：{info['sign']}")
    try:
        rel = api("/x/relation/stat", vmid=mid)
        print(f"粉丝 {fmt_num(rel.get('follower'))} · 关注 {fmt_num(rel.get('following'))}")
    except BiliError as e:
        print(f"粉丝数据读取失败：{e}")
    print(f"空间：https://space.bilibili.com/{mid}")
    try:
        d = api("/x/web-interface/search/type", search_type="video",
                keyword=info.get("name", ""), page=1, order="pubdate")
        mine = [r for r in (d.get("result") or [])
                if str(r.get("mid")) == str(mid)]
        if mine:
            print("\n最新投稿（搜索接口按发布时间过滤，可能不全）：")
            for r in mine[:args.count]:
                print(f"- {clean(r.get('title'))} · 播放 {fmt_num(r.get('play'))} · "
                      f"{fmt_time(r.get('pubdate'))} · "
                      f"https://www.bilibili.com/video/{r.get('bvid')}")
        else:
            print("\n最新投稿：搜索接口没过滤到该 UP 的视频"
                  "（投稿列表接口对游客风控 412，不绕）。")
    except BiliError as e:
        print(f"\n最新投稿读取失败：{e}")


def cmd_mall(args):
    global _channel
    _channel = "mall.bilibili.com"
    args.target = resolve_short(args.target)
    if parse_bvid(args.target):
        return cmd_read(args)
    m = re.search(r"itemsId=(\d+)", args.target)
    items_id = m.group(1) if m else (args.target if args.target.isdigit() else None)
    if not items_id:
        raise BiliError("没识别出 itemsId，请给会员购商品链接或 itemsId 数字。")
    url = ("https://mall.bilibili.com/mall-search-items/items/merchant/info"
           f"?itemsId={items_id}")
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            data = json.loads(body.decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise BiliError(f"HTTP {e.code} 请求失败：{url}")
    except urllib.error.URLError as e:
        raise BiliError(f"网络错误：{e.reason}（{url}）")
    if not data.get("success"):
        raise BiliError(f"会员购接口报错：{data.get('message') or data}")
    d = data.get("data") or {}
    shop = (d.get("shopInfoVO") or {}).get("shopName")
    print(f"【{d.get('name')}】")
    price, max_price = d.get("price"), d.get("maxPrice")
    price_s = f"¥{price}" + (f"–{max_price}" if max_price and max_price != price else "")
    print(f"价格：{price_s}  店铺：{shop}  限购：{d.get('restriction') or '-'} 件/人")
    skus = ((d.get("itemsSkuListVO") or {}).get("itemsSkuList")) or []
    for s in skus:
        spec = (s.get("specValues") or [""])[0]
        stock = s.get("stock")
        stock_s = "无货" if stock == 0 else "有货"
        print(f"- {spec}：¥{s.get('price')}（{stock_s}）")
    cf = d.get("crowdFundingInfoVO") or {}
    if d.get("crowdFundingItem") and cf:
        print(f"众筹：已筹 ¥{(cf.get('achieveAmount') or 0)/100:,.0f} / "
              f"目标 ¥{(cf.get('targetAmount') or 0)/100:,.0f}，"
              f"达成率 {(cf.get('percentage') or 0)/100:.2f}%，"
              f"{cf.get('supportedNum')} 人支持")
        print(f"众筹期：{fmt_time(cf.get('startTime'))} 至 {fmt_time(cf.get('endTime'))}")
        for lv in cf.get("levelList") or []:
            gap = lv.get("rewardGap")
            state = "已达成" if not gap else f"还差 {gap} 人"
            gifts = "、".join(g.get("giftName") or ""
                               for g in lv.get("crowdFundingLevelGiftList") or [])
            print(f"- 解锁 ¥{(lv.get('targetAmount') or 0)/100:,.0f}："
                  f"{gifts}（{state}）")
    print(f"链接：https://mall.bilibili.com/neul-next/detailuniversal/detail.html"
          f"?isMerchant=1&page=detailuniversal_detail&itemsId={items_id}")


def main():
    p = argparse.ArgumentParser(prog="bilikit", description="免登录读 B站公开接口")
    sub = p.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("read", help="读视频信息+热门评论")
    pr.add_argument("target", help="视频链接 / BV号 / av号")
    pr.add_argument("--comments", type=int, default=5)
    pr.set_defaults(fn=cmd_read)
    pd = sub.add_parser("dynamic", help="读动态/opus/专栏")
    pd.add_argument("target", help="动态链接 / opus链接 / 专栏cv链接 / ID")
    pd.set_defaults(fn=cmd_dynamic)
    ps = sub.add_parser("search", help="搜索视频")
    ps.add_argument("keyword")
    ps.add_argument("--count", type=int, default=10)
    ps.add_argument("--order", default="totalrank",
                    choices=["totalrank", "click", "pubdate", "dm", "stow"])
    ps.set_defaults(fn=cmd_search)
    pu = sub.add_parser("user", help="UP主信息+最新投稿")
    pu.add_argument("target", help="UID 或空间链接")
    pu.add_argument("--count", type=int, default=5)
    pu.set_defaults(fn=cmd_user)
    pm = sub.add_parser("mall", help="读会员购商品/众筹页")
    pm.add_argument("target", help="会员购链接 / itemsId")
    pm.set_defaults(fn=cmd_mall)
    args = p.parse_args()
    try:
        args.fn(args)
    except BiliError as e:
        print(f"[bilikit] 失败：{e}", file=sys.stderr)
        print(f"[bilikit] channel={_channel} elapsed={time.time()-_start:.1f}s",
              file=sys.stderr)
        return 1
    print(f"[bilikit] channel={_channel} elapsed={time.time()-_start:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
