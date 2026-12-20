# muse-cn-postkits

[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](https://github.com/the-shop/mitnc/blob/main/LICENSE)

给 Meta Muse 用的中文平台看帖技能包：免登录读 B站（哔哩哔哩）、小黑盒和小红书帖子。纯 Python 标准库，零依赖，只读公开内容，不登录、不带账号 cookie、不绕风控；小黑盒 Web 端 hkey 为纯前端签名算法复现（无密钥）。

Skills for Meta Muse to read Bilibili, Xiaoheihe and Xiaohongshu (rednote) posts without login. Pure Python standard library, zero dependencies, public read-only content only — no account cookies, no anti-bot bypass; Xiaoheihe's web hkey is a reproduced pure front-end signing algorithm (no secret key).

## 三个技能 / The three skills

### muse-bilikit — B站 / Bilibili

```bash
python3 muse-bilikit/scripts/bilikit.py read BV1xx411c7mD      # 视频信息 + 热门评论 / video info + top comments
python3 muse-bilikit/scripts/bilikit.py search "关键词"         # 搜索视频 / search videos
python3 muse-bilikit/scripts/bilikit.py user 2                  # UP主信息 + 最新投稿 / uploader info + latest uploads
python3 muse-bilikit/scripts/bilikit.py dynamic cv1             # 专栏/动态 / article or dynamic post
python3 muse-bilikit/scripts/bilikit.py mall 42905198           # 会员购商品/众筹 / mall item or crowdfunding
# b23.tv 短链可直接喂给 read/dynamic/user/mall，脚本自动解析 / b23.tv short links are resolved automatically
```

要点：直调 api.bilibili.com 会回 HTTP 412，先访一次首页拿到服务端下发的匿名 `buvid3` 游客标识后接口正常。游客标识不是账号凭据。

Note: calling api.bilibili.com directly returns HTTP 412. Visiting the homepage once first yields an anonymous `buvid3` guest identifier issued by the server, after which the API works. A guest identifier is not an account credential.

限制：专栏正文、动态流接口对游客风控（-352/-509），拿不到正文时如实报错，不重试循环。

Limits: article bodies and the dynamic feed are risk-controlled for guests (-352/-509). The script reports that honestly instead of retry-looping.

### muse-heikit — 小黑盒 / Xiaoheihe

```bash
python3 muse-heikit/scripts/heikit.py read 'https://www.xiaoheihe.cn/app/bbs/link/<id>'   # 帖子全文 + 图片 / full post + images
python3 muse-heikit/scripts/heikit.py search "关键词"                                    # 站内搜帖 / in-site search
python3 muse-heikit/scripts/heikit.py hot                                                # 推荐 feed / trending feed
```

要点：长文帖服务端直出 SEO 静态正文；图文短帖、站内搜索、推荐 feed 走 Web 端 hkey 签名接口（纯前端算法复现），含点赞/收藏/评论数。免登录、不带账号 cookie。

Note: long posts ship a server-rendered static article; short image posts, in-site search and the trending feed use the web hkey-signed API (pure front-end algorithm reproduced), including like/favourite/comment counts. No login, no account cookies.

限制：搜索接口在前端验证码名单内，正常签名请求实测直通；若被风控要求验证码，脚本如实报错，不绕验证码。

Limits: the search endpoint sits on the front-end captcha list; signed requests pass in testing, and if risk control demands a captcha the script reports it honestly instead of bypassing it.

### muse-hongkit — 小红书 / Xiaohongshu (rednote)

```bash
python3 muse-hongkit/scripts/hongkit.py read 'https://xhslink.com/o/<code>'   # 分享链接读帖 + 首屏评论 / note + first-screen comments from a share link
# 整段分享文本可直接喂给 read，脚本自动抠链接 / paste the whole share text; the link is extracted automatically
```

要点：分享短链跳转带 xsec_token，用手机 UA 请求，帖子正文在 SSR 数据里，免登录、免签名。裸帖子 ID 无 token 会 404，必须用 App 分享出来的完整链接。

Note: the share short link redirects with an xsec_token; requesting with a mobile UA returns the note in the SSR payload. No login, no signing. Bare note IDs without a token return 404 — use the full share link from the app.

限制：只有 read。评论翻页和站内搜索需要登录 cookie + 签名，不做；首屏约 5 条评论可读。

Limits: read only. Comment pagination and in-site search need login cookies plus signing and are not implemented; roughly the first 5 comments are readable.

## 安装 / Install

把 `muse-bilikit/`、`muse-heikit/` 和 `muse-hongkit/` 三个目录放进 Muse 的 `~/workspace/custom-skills/` 即可，SKILL.md 里写了触发词和用法。

Copy the `muse-bilikit/`, `muse-heikit/` and `muse-hongkit/` folders into Muse's `~/workspace/custom-skills/`. Each SKILL.md documents its triggers and usage.

## 说明 / Notes

- 2026-12-20 实测可用，平台接口随时可能变化。/ Verified working on 2026-12-20; platform endpoints may change at any time.
- 只读公开内容，请遵守各平台服务条款，控制请求频率。/ Public content only; respect each platform's terms and keep request rates modest.
- MITNC-1.0 License (MIT + No Claude). See `LICENSE`.
