#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make_longimage.py —— 视频 → 1080 宽竖版台词长图

支持两种字幕带定位：
  --top/--height   固定字幕条（横屏访谈、新闻）
  --auto           每帧自动找字幕行（竖屏科普混剪，字幕位置逐镜变化）

用法：
  python make_longimage.py in.mp4 --auto --fps 1 --out out.jpg
  python make_longimage.py in.mp4 --top 0.855 --height 0.13 --out out.jpg
"""
import argparse
import os
import shutil
import subprocess

from PIL import Image, ImageChops

FFBIN = os.environ.get(
    "FFBIN", r"C:\Users\13266\.dsh\tools\ffmpeg\btbn\ffmpeg-master-latest-win64-gpl\bin")
FFMPEG = os.path.join(FFBIN, "ffmpeg.exe")
FFPROBE = os.path.join(FFBIN, "ffprobe.exe")


def probe(path):
    out = subprocess.check_output([
        FFPROBE, "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height:format=duration",
        "-of", "default=nw=1", path], text=True, encoding="utf-8", errors="replace")
    d = dict(line.split("=", 1) for line in out.strip().splitlines())
    return int(d["width"]), int(d["height"]), float(d["duration"])


def extract(path, fps, workdir):
    if os.path.isdir(workdir):
        shutil.rmtree(workdir)
    os.makedirs(workdir)
    subprocess.check_call([
        FFMPEG, "-v", "error", "-threads", "1", "-i", path,
        "-vf", f"fps={fps}", "-q:v", "3", os.path.join(workdir, "f_%05d.jpg")])
    return sorted(os.path.join(workdir, n) for n in os.listdir(workdir))


def white_mask(im, box):
    """纯白字幕掩码：RGB 三通道都 >200（向量化，处理整帧也很快）。"""
    crop = im.crop(box).convert("RGB")
    r, g, b = crop.split()
    th = lambda v: 255 if v > 200 else 0
    m = ImageChops.darker(r.point(th), ImageChops.darker(g.point(th), b.point(th)))
    return m


def auto_band(im, w, h):
    """在画面下半部找白色文字行带。"""
    y0, y1 = int(h * 0.42), h
    x0, x1 = int(w * 0.06), int(w * 0.94)
    m = white_mask(im, (x0, y0, x1, y1))
    mw, mh = m.size
    dens = m.resize((1, mh), Image.BOX)
    rows = [dens.getpixel((0, y)) for y in range(mh)]
    need = 8
    best, cur = None, None
    for y, c in enumerate(rows):
        if c >= need:
            cur = (y, y) if cur is None else (cur[0], y)
        elif cur and (y - cur[1]) > 8:
            if best is None or (cur[1] - cur[0]) > (best[1] - best[0]):
                best = cur
            cur = None
    if cur and (best is None or (cur[1] - cur[0]) > (best[1] - best[0])):
        best = cur
    if not best or (best[1] - best[0]) < 8:
        return None
    pad = 10
    return (0, max(0, y0 + best[0] - pad), w, min(h, y0 + best[1] + pad))


def fixed_band(w, h, top, height):
    y0 = int(h * top)
    return (0, y0, w, min(h, y0 + int(h * height)))


def differs(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a) > 18


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--top", type=float, default=0.855)
    ap.add_argument("--height", type=float, default=0.13)
    ap.add_argument("--fps", type=float, default=1.0)
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    w, h, dur = probe(a.video)
    work = os.path.join(os.path.dirname(os.path.abspath(a.out)),
                        "frames_" + os.path.splitext(os.path.basename(a.out))[0])
    frames = extract(a.video, a.fps, work)

    picked, last = [], None
    for p in frames:
        im = Image.open(p)
        band = auto_band(im, w, h) if a.auto else fixed_band(w, h, a.top, a.height)
        if not band:
            continue
        sig = white_mask(im, band).resize((96, 12), Image.BOX)
        data = list(sig.getdata())
        if sum(1 for v in data if v > 40) / len(data) < 0.01:
            continue
        sig = Image.open(p).crop(band).convert("L").resize((96, 12), Image.BOX)
        cur = list(sig.getdata())
        if last is not None and not differs(last, cur):
            continue
        picked.append((p, band))
        last = cur

    if not picked:
        print("没有可用字幕帧")
        return 2

    first = Image.open(picked[0][0]).convert("RGB")
    first = first.resize((a.width, round(first.height * a.width / first.width)), Image.LANCZOS)

    # 条带高度统一：取中位数，以每条文字中心对齐
    heights = sorted(b[3] - b[1] for _, b in picked[1:]) or [0]
    med_h = heights[len(heights) // 2]
    strips = []
    for p, band in picked[1:]:
        center = (band[1] + band[3]) // 2
        top = max(0, center - med_h // 2)
        bottom = min(h, top + med_h)
        im = Image.open(p).convert("RGB").crop((0, top, w, bottom))
        strips.append(im.resize((a.width, round(im.height * a.width / im.width)), Image.LANCZOS))

    total = first.height + sum(s.height for s in strips)
    canvas = Image.new("RGB", (a.width, total), (255, 255, 255))
    canvas.paste(first, (0, 0))
    y = first.height
    for s in strips:
        canvas.paste(s, (0, y))
        y += s.height
    canvas.save(a.out, quality=88, optimize=True)
    print(f"video={w}x{h} {dur:.1f}s frames={len(frames)} kept={len(picked)} "
          f"out={a.out} size={a.width}x{total} bytes={os.path.getsize(a.out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
