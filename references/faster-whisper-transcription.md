# faster-whisper 语音转写工作流

## 安装
```powershell
python -m pip install faster-whisper --quiet
```
- faster-whisper 1.2.1 不需要 torch，比 openai-whisper 轻量
- 首次运行自动下载模型（small 约 480MB），后续缓存

## PyAV 不兼容问题
faster-whisper 1.2.1 依赖 PyAV 解码音频，但某些 PyAV 版本缺少 `metadata_errors` 参数导致报错：
```
TypeError: got an unexpected keyword argument 'metadata_errors'
```

**修复：绕过 PyAV，用 wave 模块读 WAV + numpy 数组**
```python
import wave, numpy as np
from faster_whisper import WhisperModel

# 1. 用 ffmpeg 提取 16kHz 单声道 WAV
# ffmpeg -y -i video.mp4 -vn -ac 1 -ar 16000 -c:a pcm_s16le audio.wav

# 2. 用 wave 模块读 WAV（不依赖 PyAV）
with wave.open(wav_path, "rb") as wf:
    raw = wf.readframes(wf.getnframes())
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0

# 3. 传 numpy 数组给 transcribe
model = WhisperModel("small", device="cpu", compute_type="int8")
segments, info = model.transcribe(samples, language="zh", beam_size=5, vad_filter=True)
```

## 模型选择
| 模型 | 大小 | CPU 速度 | 中文准确率 |
|------|------|---------|-----------|
| small | ~480MB | 50s 音频约 16s | 良好 |
| medium | ~1.5GB | 50s 音频约 40s | 较好 |
| large-v3 | ~3GB | 50s 音频约 90s | 最佳 |

- CPU 环境推荐 small 模型，int8 量化
- 专有名词可能有误识别（如 "Hallys" 可能是其他英文词），需人工校对

## 输出格式
```python
for seg in segments:
    text = seg.text.strip()
    if not text:
        continue
    # seg.start, seg.end 为时间戳（秒）
    # 可输出带时间戳的 JSON 或纯文本
```

## 环境变量
```powershell
$env:HF_HUB_DISABLE_TELEMETRY="1"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING="1"
```
- 禁用 HuggingFace 遥测和符号链接警告（Windows 不支持符号链接）
