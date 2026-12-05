---
name: video-quote-longimage
description: 从视频中提取字幕条/画面帧制作"电影台词拼接长图"（上图下文竖版长图），用于演讲金句、短视频切片传播。当用户要求"台词拼接图"、"字幕长图"、"截图卡片"、"把视频变成图片"时使用。包含视频帧提取、字幕条裁剪、纵向拼接、ffmpeg drawtext 字幕叠加的完整工作流。
name_cn: 视频台词长图
description_cn: 从视频提取字幕条制作电影台词拼接长图，用于演讲金句和短视频切片传播。
---

# 视频台词长图

## 适用场景
- 用户要求把演讲/短视频变成"电影台词拼接图"或"字幕长图"
- 需要将视频内容转化为竖版长图用于社交传播
- 需要从视频中提取内嵌字幕条并纵向拼接
- 只有平台网页链接（抖音/小红书/知乎/视频号），需要先取回 mp4

## 核心格式定义
**"电影台词拼接长图"** = 第一张保留完整视频画面（含顶部横幅），后面每段只截取底部字幕条，纵向紧密拼接成一张竖版长图。

## 工作流程

### 第零步：取片（只有链接时）

有本地文件直接跳到第一步。只有平台链接时走浏览器通道，详见 `references/platform-capture.md`：

```powershell
python scripts/fetch_platform_video.py "https://www.douyin.com/video/<id>" `
  --session dy --out-dir .\src --stem dy-1 --login-wait 180
```

- 脚本用 `agent-browser` 打开可见窗口，用户自己扫码登录，脚本轮询登录态后继续；
- 登录后清空网络日志再重载，取最大的 media 响应，带 Referer/UA 下载；
- 不代填账号密码、不破解验证码或风控页；
- 取回后先核对 width/height/duration 与页面一致，再进下一步。

各平台能不能取、字幕是什么形态，见 `references/platform-capture.md` 的实测表。

### 第一步：确定字幕条位置
用 image_understanding 工具检查视频帧，精确定位字幕条的 y 坐标范围：
- 字幕条通常在画面底部 20%-35% 区域
- 白色主字幕文字在字幕条内的具体 y 坐标需要逐帧确认
- **关键坑**：不同时间点的帧可能字幕条位置不同（视频后半段可能切换布局），必须逐帧确认

### 第二步：提取帧
用 ffmpeg 按字幕变化时间点提取帧：
```powershell
$ff = "C:\Users\13266\.dsh\tools\ffmpeg\btbn\ffmpeg-master-latest-win64-gpl\bin\ffmpeg.exe"
& $ff -y -ss $timestamp -i $video -frames:v 1 -q:v 2 "$outdir\frame_$num.jpg"
```
- 每 2 秒提取一帧覆盖全视频，用 image_understanding 逐帧确认字幕文字
- 记录每个时间点对应的字幕文字，去重后得到字幕段列表
- 补一个接近视频结尾的时间点确保最后一句完整

### 第三步：裁剪字幕条
用 ffmpeg crop 滤镜裁剪字幕条：
```powershell
& $ff -y -i $inFile -vf "crop=iw:120:0:1050" -q:v 2 $outFile
```
- `crop=iw:H:0:Y` — H 为字幕条高度，Y 为字幕条顶部 y 坐标
- 高度要刚好包住文字行，上下留白最小化（用户反复要求"紧密一些"）
- **关键坑**：裁剪范围太紧会导致文字被截断，太松会留白过多；先用 image_understanding 确认文字精确 y 坐标再裁

### 第四步：纵向拼接
用 ffmpeg vstack 滤镜拼接：
```powershell
# 构建 filter_complex: [0:v][1:v]...[N:v]vstack=inputs=N+1[v]
$labels = ""
for ($i = 0; $i -lt $inputFiles.Count; $i++) {
    $labels = $labels + "[" + $i.ToString() + ":v]"
}
$filterStr = $labels + "vstack=inputs=" + $inputFiles.Count.ToString() + "[v]"
& $ff -y -i $full_01 -i $bar_01 ... -filter_complex $filterStr -map "[v]" -q:v 2 $finalOut
```
- 第一张是完整帧（含顶部横幅+动画画面），后面是裁剪的字幕条
- **关键坑**：PowerShell 中 `"[$i:v]"` 格式化字符串会把 `[` 当转义符，必须用字符串拼接 `$labels + "[" + $i.ToString() + ":v]"` 而非格式化运算符



## 一条命令出图（可选）

固定字幕条：

```powershell
python scripts/make_longimage.py in.mp4 --top 0.855 --height 0.13 --out out.jpg
```

字幕逐镜移动（竖屏科普混剪）：

```powershell
python scripts/make_longimage.py in.mp4 --auto --out out.jpg
```

`--auto` 每帧在画面下半部找纯白文字行带，按行的白像素密度切出字幕行，再用中位高度对齐条带。

**适用边界（实测）**：
- 适合：白字黑边、位置上下小幅漂移的字幕；
- 不适合：卡拉OK式变色字幕（黄字不进掩码，会重复）、关键词大标题、字幕与画面文字混在一起的手术/显微类素材；
- `--auto` 出来的条带高度参差时，先降 `--fps` 或改回固定字幕带。

## 常见坑与修复

### ffmpeg drawtext 滤镜（Windows）
详见 `references/ffmpeg-drawtext-pitfalls.md`，核心要点：
- Windows 盘符冒号 `C:` 在滤镜内需转义或用相对路径（切换工作目录）
- textfile 参数需无 BOM 的 UTF-8（用 `[System.IO.File]::WriteAllText` + `UTF8Encoding($false)`）
- drawtext 的 `y` 表达式不能用 `ih`（pad 后不可用），用字面值
- 单张图片输出需 `-update 1` 或用 `%03d` 序列模式
- ffmpeg.cmd 是包装脚本，Python subprocess 需用完整路径指向 ffmpeg.exe

### faster-whisper 语音转写
详见 `references/faster-whisper-transcription.md`，核心要点：
- PyAV 版本不兼容时，用 wave 模块读 WAV + numpy 数组传给 transcribe() 绕过
- CPU int8 量化，small 模型 50 秒音频约 16 秒完成
- 首次运行需下载模型（约 480MB），后续缓存


