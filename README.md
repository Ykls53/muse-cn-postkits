# muse-cn-postkits

给 Meta Muse 用的中文平台看帖技能包：免登录读 B站（哔哩哔哩）和小黑盒帖子。纯 Python 标准库，零依赖，只读公开接口，不登录、不带账号 cookie、不逆向签名、不绕风控。

Skills for Meta Muse to read Bilibili and Xiaoheihe posts without login. Pure Python standard library, zero dependencies, public read-only endpoints only — no account cookies, no signature reverse-engineering, no anti-bot bypass.

## 两个技能 / The two skills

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
```

要点：帖子页服务端直出 SEO 静态正文，免登录免签名可取。

Note: the post page ships a server-rendered static article for SEO, readable without login or request signing.

限制：评论区、点赞/评论数、搜索、热门走签名接口，免登录通道拿不到；`search`/`hot` 会如实报错并给兜底建议。

Limits: comments, like/comment counts, search and trending go through signed APIs and are unavailable without login. `search`/`hot` report that and suggest fallbacks.

## 安装 / Install

把 `muse-bilikit/` 和 `muse-heikit/` 两个目录放进 Muse 的 `~/workspace/custom-skills/` 即可，SKILL.md 里写了触发词和用法。

Copy the `muse-bilikit/` and `muse-heikit/` folders into Muse's `~/workspace/custom-skills/`. Each SKILL.md documents its triggers and usage.

## 说明 / Notes

- 2026-12-20 实测可用，平台接口随时可能变化。/ Verified working on 2026-12-20; platform endpoints may change at any time.
- 只读公开内容，请遵守各平台服务条款，控制请求频率。/ Public content only; respect each platform's terms and keep request rates modest.
- MIT License.
