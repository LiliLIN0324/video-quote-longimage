#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fetch_platform_video.py —— 从平台网页链接取回原始视频（浏览器通道）

流程：
  1. 用 agent-browser 打开链接（可见窗口，保持登录态）
  2. 需要登录时暂停等待用户自己扫码/输入，脚本轮询登录态
  3. 登录后清空网络日志、重载页面，抓最大的 media 响应
  4. 带 Referer/UA 下载到本地，ffprobe 输出分辨率与时长

设计边界：
  - 不代填账号密码，不破解验证码 / 风控页
  - 只处理用户有权访问、且页面本身可播放的视频
  - 登录态只存在于浏览器 profile 里，脚本不落盘 cookie
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

NPM = shutil.which("agent-browser")
BASE_CMD = [NPM] if NPM else ["cmd", "/c", "npx", "-y", "agent-browser"]
FFBIN = os.environ.get(
    "FFBIN", r"C:\Users\13266\.dsh\tools\ffmpeg\btbn\ffmpeg-master-latest-win64-gpl\bin")
FFPROBE = os.path.join(FFBIN, "ffprobe.exe")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")

LOGIN_JS = ("!!(document.cookie.match(/sessionid|web_session|SESSIONID/) || "
            "localStorage.getItem('HasUserLogin'))")


def ab(session, *args, check=True, timeout=180):
    cmd = BASE_CMD + ["--session", session] + list(args)
    p = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    if check and p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout or "").strip()[:400])
    return (p.stdout or "").strip()


def ab_json(session, *args, timeout=180):
    out = ab(session, *args, timeout=timeout)
    start = out.find("{")
    if start < 0:
        raise RuntimeError("没有拿到 JSON：" + out[:200])
    return json.loads(out[start:])


def logged_in(session):
    try:
        out = ab(session, "eval", "--", LOGIN_JS, check=False, timeout=60)
    except Exception:
        return False
    return out.strip().endswith("true")


def wait_login(session, seconds):
    if seconds <= 0:
        return False
    deadline = time.time() + seconds
    sys.stdout.write("等待登录：请在打开的浏览器窗口里扫码/登录（%ds）…\n" % seconds)
    sys.stdout.flush()
    while time.time() < deadline:
        if logged_in(session):
            print("已检测到登录态，继续。")
            return True
        time.sleep(5)
    print("等待超时，未检测到登录态。")
    return False


def capture(session, url, wait=8):
    ab(session, "network", "requests", "--clear", check=False)
    ab(session, "open", url)
    time.sleep(wait)
    data = ab_json(session, "network", "requests", "--type", "media", "--json")
    requests_ = (data.get("data") or {}).get("requests") or []
    if not requests_:
        return None
    def size(r):
        try:
            return int(str(r["responseHeaders"].get("Content-Length", "0")).strip('"'))
        except Exception:
            return 0
    return max(requests_, key=size)


def download(req, referer, out_dir, stem):
    url = req["url"]
    ext = ".mp4" if ".mp4" in url or "video" in req.get("mimeType", "") else ".bin"
    path = os.path.join(out_dir, stem + ext)
    import urllib.request
    r = urllib.request.Request(url, headers={"Referer": referer, "User-Agent": UA})
    with urllib.request.urlopen(r, timeout=300) as resp, open(path, "wb") as f:
        shutil.copyfileobj(resp, f, 1024 * 256)
    return path


def probe(path):
    try:
        out = subprocess.check_output(
            [FFPROBE, "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height:format=duration",
             "-of", "default=nw=1", path],
            text=True, encoding="utf-8", errors="replace")
        d = dict(line.split("=", 1) for line in out.strip().splitlines())
        return int(d["width"]), int(d["height"]), float(d["duration"])
    except Exception:
        return 0, 0, 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--session", default="capture")
    ap.add_argument("--out-dir", default=".")
    ap.add_argument("--stem", default="video")
    ap.add_argument("--wait", type=int, default=8, help="打开后等待播放的秒数")
    ap.add_argument("--login-wait", type=int, default=0, help="等待用户登录的秒数，0 表示不等")
    ap.add_argument("--referer", default=None)
    a = ap.parse_args()

    os.makedirs(a.out_dir, exist_ok=True)
    referer = a.referer or ("https://" + a.url.split("/")[2] + "/")

    ab(a.session, "open", a.url, check=False)
    if a.login_wait:
        wait_login(a.session, a.login_wait)

    req = capture(a.session, a.url, a.wait)
    if not req:
        print("未捕获到媒体流：页面可能没自动播放、需要登录，或该平台不暴露 mp4。")
        return 2

    path = download(req, referer, a.out_dir, a.stem)
    w, h, dur = probe(path)
    print(json.dumps({
        "path": os.path.abspath(path),
        "bytes": os.path.getsize(path),
        "width": w, "height": h, "duration": round(dur, 2),
        "host": req["url"].split("/")[2],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
