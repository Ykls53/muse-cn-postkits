---
name: muse-hongkit
description: Read Xiaohongshu (rednote/小红书) notes from share links without login or cookies via the mobile-UA SSR page. Use when the user shares an xhslink.com short link or a xiaohongshu.com discovery/item link with xsec_token, or asks to read a 小红书 post. Muse 实测可用（2026-12-21）。
---

# muse-hongkit — 小红书工具箱（Muse 技能包）

免登录读小红书帖子：不用账号 cookie、不用签名。统一入口 `scripts/hongkit.py`（Python 标准库，零依赖），命令末尾打印 `[hongkit] channel=... elapsed=...`，汇报时带上实际通道。

## 命令

```bash
python3 ~/workspace/custom-skills/muse-hongkit/scripts/hongkit.py read <分享链接或整段分享文本> [--max-chars 6000] [--max-images 10]
```

- `read`：接受 xhslink.com 短链、带 xsec_token 的完整帖子链接、或整段分享文本（自动抠链接）。输出标题、作者、时间、类型、点赞/收藏/评论/分享数、正文、图片直链、首屏约 5 条评论（含部分楼中楼）。
- 只有 `read` 一条命令：评论翻页和站内搜索要登录 cookie + x-s 签名，不做。

## 通道事实（2026-12-21 实测）

- 分享短链 GET（手机 UA）→ 302 到 `xiaohongshu.com/discovery/item/<id>?...xsec_token=...`；带完整分享参数 + iPhone UA 请求 → 200，正文在 `window.__INITIAL_STATE__` 的 `noteData.data.noteData` 里，首屏评论在 `commentData`。
- 裸帖子 ID 无 token → 302 到 404（error_code=300031）；桌面 UA 带 token 也跳登录页。必须用 App 分享出来的完整链接 + 手机 UA。
- xsec_token 有有效期/次数上限（外部实测连续十几次请求后曾落 404，隔一会恢复）；脚本顺序单请求，不批量。
- 视频帖 imageList 只有封面图，口播/视频直链不在 SSR 里；图文帖结构同族（未实测样本，字段缺失时如实说）。

## 路由规则

1. 用户贴小红书分享链接/文本 → `read`，汇报标题/作者/要点，图片按需展示。
2. 用户问评论区更多/搜索小红书 → 说明免登录只能首屏评论、搜索需登录；需要时活浏览器看，或网页搜索兜底并明说非站内实时。

## 边界

- 永不登录小红书账号、不带账号 cookie、不发帖不互动；只读公开分享内容。
- 顺序请求、不批量抓取；token 失效/被风控时如实报错，不编造帖子内容。
- 删掉本目录即完全移除，不写任何状态文件。
