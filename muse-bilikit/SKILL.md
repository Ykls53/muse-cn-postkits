---
name: muse-bilikit
description: Read Bilibili (哔哩哔哩/B站) without login — read video info and hot comments by BV/av link, read dynamics/opus/columns, search videos, and look up UP主 info with recent uploads, all via public APIs. Use when the user shares a bilibili.com / b23.tv link, a BV number, asks to search B站, or wants an UP主's recent posts. Muse 实测可用（2026-12-20）。
---

# muse-bilikit — B站工具箱（Muse 技能包）

免登录读 B站：不用账号、不带账号 cookie，只用公开接口。

Read Bilibili without login: no account, no account cookies, public APIs only. Entry point `scripts/bilikit.py` with five commands (read / search / user / dynamic / mall); each prints `[bilikit] channel=... elapsed=...` at the end.统一入口 `scripts/bilikit.py`，五条命令；每条命令末尾打印 `[bilikit] channel=... elapsed=...`，汇报结果时带上实际通道。仿 muse-xkit 结构。

## 安装

要求 Python 3.8+，无第三方依赖（标准库 urllib）。

```bash
python3 ~/workspace/custom-skills/muse-bilikit/scripts/bilikit.py read BV1xx411c7mD
```

## 五条命令

```bash
python3 scripts/bilikit.py read <视频链接|BV号|av号> [--comments 5]   # 视频信息+热门评论
python3 scripts/bilikit.py dynamic <动态/opus/专栏链接或ID>          # 动态/专栏帖子
python3 scripts/bilikit.py search "<关键词>" [--count 10] [--order totalrank|click|pubdate|dm|stow]
python3 scripts/bilikit.py user <UID|空间链接> [--count 5]           # UP主信息+最新投稿
python3 scripts/bilikit.py mall <会员购链接|itemsId>                # 会员购商品/众筹
```

| 能力 | 接口 |
|---|---|
| read 视频 | `/x/web-interface/view`（标题/UP主/播放点赞投币收藏/简介/发布时间）+ `/x/v2/reply/main` 热门评论 |
| dynamic 动态 | `/x/polymer/web-dynamic/v1/detail`（正文/转发视频/数据）；专栏 cv 走 `/x/article/viewinfo`（只有标题与数据） |
| search 搜索 | `/x/web-interface/search/type?search_type=video` |
| user UP主 | `/x/space/acc/info` + `/x/relation/stat`（粉丝/关注）+ 搜索接口按 UP 名过滤 mid 取最新投稿 |
| mall 会员购 | `mall.bilibili.com/mall-search-items/items/merchant/info?itemsId=`（商品名/档位/已筹/支持人数/截止，裸请求直通、连 buvid3 都不用；金额单位分、达成率除100；商家商品接口，非商家自营未验证） |

## 路由规则（按输入判断，不许猜）

1. 用户贴 bilibili.com/video 链接或 BV 号 → `read`；要评论区就调大 `--comments`。
2. 用户贴 t.bilibili.com / opus / read/cv 链接 → `dynamic`。
3. 用户问「B站上搜一下 X / 有没有 X 的视频」→ `search`，出 BV 号后再 `read` 深挖。
4. 用户给 UID 或空间链接、问某 UP 最近发了什么 → `user`。
5. mall.bilibili.com 会员购/众筹链接 → `mall`。
6. b23.tv 短链脚本自动解析（read/dynamic/user/mall 都行，解析结果不打印、避免带出 share_mid）；read 收到会员购链接、mall 收到视频链接会自动转到对应命令。

## 通道事实（2026-12-20 实测）

- 不带任何 cookie 直接调 api.bilibili.com 回 **HTTP 412**。解法是先访一次首页，服务端下发匿名 `buvid3` 游客标识 cookie，带上后接口正常。这是游客标识、不是账号凭据，不涉及登录。
- 出口 IP 在海外（实测 ip_region=US）也能读，暂未遇地区限制。
- 投稿列表接口 `/x/space/arc/search` 对游客回 412，动态流 `/x/polymer/web-dynamic/v1/feed/space` 回 -352 风控，卡片接口 `/x/web-interface/card` 回 -352——这些都不绕，`user` 的最新投稿改用搜索接口按 UP 名过滤 mid，可能不全，输出里已标注。
- 专栏正文接口 `/x/article/view` 对游客回 -509 限流，只能拿到 viewinfo 的标题与数据；正文需要活浏览器读。
- 动态 detail 接口对不存在/不可见的 ID 回 `DYNAMIC_TYPE_NONE` 或 visible=false，脚本如实报错。
- 请求别太密：顺序请求、命令间留间隔；连打会触发 -509。

## 边界

- 永不登录任何 B站账号、不发帖不评论不点赞、不导出 cookie；只用公开接口，只读。
- 不做 WBI 签名、不逆向风控参数、不换 IP 池绕 412/-352；被风控就如实报错并说明，建议稍后再试或换网络出口。
- 通道全灭时明确报错，不编造视频/评论内容。

## 回滚

单文件脚本：删掉 `~/workspace/custom-skills/muse-bilikit/` 目录即完全移除，不改系统任何配置，不写状态文件。
