---
name: muse-heikit
description: Read and search Xiaoheihe （小黑盒） posts without login or account cookies via the web version's static article, falling back to the web hkey-signed API for short image posts, in-site search and trending feed. Use when the user shares a xiaoheihe.cn/app/bbs/link link, asks to read a 小黑盒 post, or asks what 小黑盒 users say about a topic. Muse 实测可用（2026-12-20）。
---

# muse-heikit — 小黑盒工具箱（Muse 技能包）

免登录读/搜小黑盒帖子：不用账号 cookie；图文短帖、站内搜索、推荐 feed 走 Web 端 hkey 签名接口（主人 2026-12-20 批准复现纯前端算法）。

Read and search Xiaoheihe posts without login or account cookies; short image posts, in-site search and the trending feed go through the web hkey-signed API (pure front-end algorithm, reproduced with the owner's approval on 2026-12-20). Entry point `scripts/heikit.py` (Python stdlib, zero dependencies); each command prints `[heikit] channel=... elapsed=...` at the end.统一入口 `scripts/heikit.py`（Python 标准库，零依赖），每条命令末尾打印 `[heikit] channel=... elapsed=...`，汇报时带上实际通道。

## 命令

```bash
python3 ~/workspace/custom-skills/muse-heikit/scripts/heikit.py read <链接或link_id> [--max-chars 6000] [--max-images 10]
python3 ~/workspace/custom-skills/muse-heikit/scripts/heikit.py search <关键词> [--limit 10]
python3 ~/workspace/custom-skills/muse-heikit/scripts/heikit.py hot
```

- `read`：接受完整链接（`https://www.xiaoheihe.cn/app/bbs/link/<id>`）、分享文本里抠出的链接、或裸 link id。输出标题、作者、时间、post_id、正文（标题层级保留为 `##`）、图片直链。正文默认截断 6000 字，`--max-chars 0` 全文。
- `read` 先试静态正文（长文），无静态正文（图文短帖）自动落签名接口 `/bbs/app/link/tree`，含点赞/收藏/评论数。channel 行标注实际通道（web-ssr-static / api-signed）。
- `search`：签名接口 `/bbs/app/api/general/search/v1`（search_type=link 只看内容）站内搜帖，输出标题/作者/时间/点赞/评论/link_id（第一页约 10 条，`--limit` 控制显示数），拿到 link_id 后用 `read` 深挖。
- `hot`：签名接口 `/bbs/app/feeds` 读推荐 feed。

## 通道事实（2026-12-20 实测）

- 帖子页服务端直出静态正文 `<article id="post-static" data-post-id="...">`（SEO 用），含标题/作者/时间/全文/图片，普通浏览器 UA 即可取，无登录、无签名。两帖实测通过（link 882072f80981、63a872f82fd8，各约 1.5–2.5 秒）。
- 图文短帖无静态正文，详情走 `api.xiaoheihe.cn/bbs/app/link/tree`，需 Web 端 hkey 签名：字符集映射（时间戳/路径/nonce 三段交错取前20）→MD5→前缀映射+后缀 Rijndael 混淆校验和，纯前端算法、无密钥。主人 2026-12-20 批准复现，实测短帖 145d72f48ef2、af0472fb4330 跑通，含点赞收藏评论数。推荐 feed `/bbs/app/feeds`、站内搜索 `/bbs/app/api/general/search/v1`（参数 q/search_type=link/is_pull_down=0/offset=0/limit=30/dw=628，Web 搜索页同款，从页面 bundle 定位）同签名实测通。搜索接口在前端腾讯验证码名单内，正常签名请求实测直通；若被风控要求验证码，脚本如实报错+给网页搜索兜底，不绕验证码。Native 签名在 App SO 里，不碰。
- 找帖兜底（search 被风控/失败时）：网页搜索 `site:xiaoheihe.cn/app/bbs/link <关键词>` 出链接后用 `read` 读全文，并明说走的是搜索引擎索引、非站内实时。
- 静态正文是 SEO 快照，可能比 App 内最新编辑略旧；视频帖正文可能只有简介，视频直链不在静态正文里。

## 路由规则

1. 用户贴小黑盒链接 → `read`，汇报标题/作者/要点，图片按需展示。
2. 用户问「小黑盒上搜 X / 大家怎么说」→ 先 `search` 站内搜，再挑帖 `read` 深挖；search 失败才网页搜索 site: 兜底并明说非站内实时。
3. 用户问点赞/收藏/评论数 → read 签名通道自带；评论区正文未接（接口同族可扩），需要时活浏览器看。

## 边界

- 永不登录小黑盒账号、不带账号 cookie、不发帖不互动；Web 端 hkey 签名复现经主人 2026-12-20 批准，只读公开内容。
- 顺序请求、不批量抓取；页面无静态正文时如实报错，不编造帖子内容。
- 删掉本目录即完全移除，不写任何状态文件。
