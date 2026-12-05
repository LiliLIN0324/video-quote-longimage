# ffmpeg drawtext 滤镜常见坑（Windows）

## 1. Windows 盘符冒号转义
ffmpeg 滤镜中 `fontfile=C:/path/to/font.ttf` 的冒号会被当作滤镜选项分隔符。

**修复方案（推荐）：切换工作目录用相对路径**
```powershell
Set-Location $outdir  # 切换到临时目录
# 滤镜中用相对路径
drawtext=fontfile=simhei.ttf:textfile=sub_01.txt:...
```

**备选方案：转义冒号**
```python
font_fwd = font_path.replace("\\", "/").replace(":", "\\:")
```

## 2. textfile BOM 问题
PowerShell `Out-File` 默认写 UTF-8 BOM，ffmpeg 的 textfile 参数读到 BOM 会导致文字开头出现乱码或解析失败。

**修复：用 .NET API 写无 BOM UTF-8**
```powershell
[System.IO.File]::WriteAllText($txtPath, $text, [System.Text.UTF8Encoding]::new($false))
```

## 3. drawtext 的 y 表达式
`y=ih-80+(80-text_h)/2` 在 pad 滤镜后不工作——`ih` 在 drawtext 中不可用或值不对。

**修复：用字面值**
```powershell
# 视频 1080x1440，pad 加 160px，字幕条在底部
y=1520  # 字面值，不用表达式
```

## 4. 单张图片输出
ffmpeg 输出单张 JPG 时报 "does not contain an image sequence pattern"。

**修复：加 -update 1**
```powershell
& $ff -y -ss 3.5 -i $video -frames:v 1 -update 1 -vf $filter -q:v 2 $outFile
```
或用序列模式 `%03d`：`slide_%03d.jpg`

## 5. ffmpeg.cmd vs ffmpeg.exe
Windows 上 ffmpeg 可能是 .cmd 包装脚本，Python subprocess 无法直接执行。

**修复：找到真实 exe 路径**
```powershell
# 查看 .cmd 内容找到真实路径
Get-Content "D:\dsh-tools\bin\ffmpeg.cmd"
# 输出: "C:\Users\13266\.dsh\tools\ffmpeg\...\ffmpeg.exe" %*
```
Python 中用完整 exe 路径：
```python
FFMPEG = r"C:\Users\13266\.dsh\tools\ffmpeg\btbn\ffmpeg-master-latest-win64-gpl\bin\ffmpeg.exe"
subprocess.run([FFMPEG, ...])
```

## 6. PowerShell 格式化字符串陷阱
`"[$i:v]"` 在 PowerShell 中 `[` 是转义符，导致标签为空 `[]`。

**修复：用字符串拼接**
```powershell
$labels = ""
for ($i = 0; $i -lt $count; $i++) {
    $labels = $labels + "[" + $i.ToString() + ":v]"
}
```

## 7. 中文字体
Windows 系统字体路径：`C:\Windows\Fonts\`
- 黑体：`simhei.ttf`（推荐用于字幕）
- 仿宋：`simfang.ttf`
- 楷体：`simkai.ttf`

复制到临时目录避免路径中的冒号问题。
