---
name: muse-heikit
description: Read Xiaoheihe （小黑盒） posts without login or account cookies via the web version's static article, falling back to the web hkey-signed API for short image posts. Use when the user shares a xiaoheihe.cn/app/bbs/link link or asks to read a 小黑盒 post. Muse 实测可用（2026-12-20）。
---

# muse-heikit — 小黑盒工具箱（Muse 技能包）

免登录读小黑盒帖子：不用账号 cookie；图文短帖走 Web 端 hkey 签名接口（主人 2026-12-20 批准复现纯前端算法）。

Read Xiaoheihe posts without login or account cookies; short image posts go through the web hkey-signed API (pure front-end algorithm, reproduced with the owner's approval on 2026-12-20). Entry point `scripts/heikit.py` (Python stdlib, zero dependencies); each command prints `[heikit] channel=... elapsed=...` at the end.统一入口 `scripts/heikit.py`（Python 标准库，零依赖），每条命令末尾打印 `[heikit] channel=... elapsed=...`，汇报时带上实际通道。

## 命令

```bash
python3 ~/workspace/custom-skills/muse-heikit/scripts/heikit.py read <链接或link_id> [--max-chars 6000] [--max-images 10]
python3 ~/workspace/custom-skills/muse-heikit/scripts/heikit.py search <关键词>   # 见限制
python3 ~/workspace/custom-skills/muse-heikit/scripts/heikit.py hot              # 见限制
```

- `read`：接受完整链接（`https://www.xiaoheihe.cn/app/bbs/link/<id>`）、分享文本里抠出的链接、或裸 link id。输出标题、作者、时间、post_id、正文（标题层级保留为 `##`）、图片直链。正文默认截断 6000 字，`--max-chars 0` 全文。
- `read` 先试静态正文（长文），无静态正文（图文短帖）自动落签名接口 `/bbs/app/link/tree`，含点赞/收藏/评论数。channel 行标注实际通道（web-ssr-static / api-signed）。
- `hot`：签名接口读推荐 feed，已实测通。`search`：接口路径未定位（旧路径 404），只探活报错+给兜底建议。

## 通道事实（2026-12-20 实测）

- 帖子页服务端直出静态正文 `<article id="post-static" data-post-id="...">`（SEO 用），含标题/作者/时间/全文/图片，普通浏览器 UA 即可取，无登录、无签名。两帖实测通过（link 882072f80981、63a872f82fd8，各约 1.5–2.5 秒）。
- 图文短帖无静态正文，详情走 `api.xiaoheihe.cn/bbs/app/link/tree`，需 Web 端 hkey 签名：字符集映射（时间戳/路径/nonce 三段交错取前20）→MD5→前缀映射+后缀 Rijndael 混淆校验和，纯前端算法、无密钥。主人 2026-12-20 批准复现，实测短帖 145d72f48ef2、af0472fb4330 跑通，含点赞收藏评论数。推荐 feed `/bbs/app/feeds` 同签名实测通。搜索接口路径未定位。Native 签名在 App SO 里，不碰。
- 找帖兜底：网页搜索 `site:xiaoheihe.cn/app/bbs/link <关键词>` 出链接后用 `read` 读全文。
- 静态正文是 SEO 快照，可能比 App 内最新编辑略旧；视频帖正文可能只有简介，视频直链不在静态正文里。

## 路由规则

1. 用户贴小黑盒链接 → `read`，汇报标题/作者/要点，图片按需展示。
2. 用户问「小黑盒上搜 X / 大家怎么说」→ 先网页搜索 site: 找帖，再 `read` 深挖；明说搜索走的是搜索引擎索引、非站内实时。
3. 用户问点赞/收藏/评论数 → read 签名通道自带；评论区正文未接（接口同族可扩），需要时活浏览器看。

## 边界

- 永不登录小黑盒账号、不带账号 cookie、不发帖不互动；Web 端 hkey 签名复现经主人 2026-12-20 批准，只读公开内容。
- 顺序请求、不批量抓取；页面无静态正文时如实报错，不编造帖子内容。
- 删掉本目录即完全移除，不写任何状态文件。
