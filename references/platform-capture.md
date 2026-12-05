# 平台链接取片（浏览器通道）

适用：源视频只在平台网页里能看，拿不到 mp4 直链，或者直链需要登录态。
典型：抖音、小红书、知乎、视频号。

## 前置

- Chrome 或 Edge 已安装（agent-browser 复用系统 Chrome）
- `npx -y agent-browser` 可用（首次会拉包；国内可设 `npm_config_registry=https://registry.npmmirror.com`）
- ffmpeg / ffprobe（脚本用 `FFBIN` 环境变量指定目录）

## 标准流程

1. **打开链接**：`agent-browser --session <名> open <url>`，窗口保持可见。
   抖音/V 站这类短链会 302 到 `https://www.douyin.com/video/<id>`，直接用跳转后的地址更稳。
2. **登录交接**：页面弹扫码框时，把窗口留给用户，脚本轮询登录态：
   - 抖音：`sessionid` cookie 或 `localStorage.HasUserLogin`
   - 小红书：`web_session` cookie
   - **不代填密码、不代点验证码、不处理风控页**；用户自己完成。
3. **抓流**：登录后先 `network requests --clear`，再 `open`（或 `reload`），等 8–10 秒让播放器起播。
   `network requests --type media --json` 取 `Content-Length` 最大的一条。
   ⚠️ 不清空日志会抓到上一条视频的残留流（表现为时长/分辨率对不上）。
4. **下载**：带 `Referer: https://www.douyin.com/` 和桌面 UA 用 curl 取回，不加这两项常见 403。
5. **校验**：ffprobe 看 `width/height/duration`，和页面标题里的时长对一下。

一条命令跑完 2–5 步：

```powershell
python scripts/fetch_platform_video.py "https://www.douyin.com/video/<id>" `
  --session dy --out-dir .\src --stem dy-1 --login-wait 180
```

输出 JSON：`path / bytes / width / height / duration / host`。

## 登录等待怎么写

`--login-wait N` 会每 5 秒执行一次 `eval` 判断登录态，最多等 N 秒；
检测不到就继续走抓流（有些页面未登录也能播）。要点：

- 窗口必须可见（`--headed` 或默认可见），否则用户扫不了码；
- 不要在等待期间关 session，登录态存在浏览器 profile 里；
- 用户登录后不必重开浏览器，直接重载页面即可。

## 各平台实测（2026-12-06）

| 平台 | 打开链接 | 抓流 | 说明 |
|---|---|---|---|
| 抖音 | ✅ `www.douyin.com/video/<id>`、`jingxuan.douyin.com/m/video/<id>` | ✅ 576×1024 / 1080×1920 / 1440×2560 | 搜索页、首页会跳"验证码中间页"；直链不受影响 |
| 小红书 | ⚠️ | — | 站点直接返回 `安全限制`（error_code 300012，"当前网络存在风险"），换网络/登录后再试 |
| 知乎 | ⚠️ | — | 跳 `安全验证` 验证码页 |
| 视频号 | ❌ | — | 没有网页版，只能在微信内播放，需手动导出 mp4 |
| YouTube | ✅ | ✅ 1080p（`player_client=tv_embedded`） | 官方字幕不烧在画面上，卡拉OK式大字幕不适合裁细条 |
| B站 | ✅ | ✅ 720p/1080p（yt-dlp 直链） | 无需登录，优先走 yt-dlp |

## 字幕形态判断（取片后第一件事）

取 3 个时间点（10%、50%、90%）各截一帧，看字幕在哪：

```powershell
& $ff -v error -y -ss 8 -i in.mp4 -frames:v 1 -vf "crop=iw:ih*0.3:0:ih*0.65,scale=620:-1" peek.jpg
```

- **固定细字幕条**（B 站科普、新闻）→ 直接按 `--top/--height` 裁；
- **逐镜换位置**（抖音科普混剪）→ 一套参数必裁偏，要按镜头分段定位，或者放弃这条；
- **关键词大标题/卡拉OK**（部分抖音、YouTube 演讲号）→ 不是连续字幕，不适合本流程。

## 合规边界

- 只取用户有权访问、页面本身可公开播放的内容；
- 不破解验证码、不伪造签名、不绕过付费墙；
- 成品仅用于演示时，页脚保留"样例素材来自公开视频，仅作演示"。
