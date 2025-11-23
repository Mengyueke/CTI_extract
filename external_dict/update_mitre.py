#!/usr/bin/env python3
# download_mitre_latest_xlsx.py
# 标准库脚本：自动检测 MITRE ATT&CK 的最新 Excel 版本并下载三份 xlsx（enterprise/mobile/ics）
# 保存到 event_graph/external_dict/mitre/
#
# 运行：
#   python download_mitre_latest_xlsx.py

import re
import sys
import time
import urllib.request
from pathlib import Path
from html import unescape

# 保存位置（写死）
DEST_DIR = Path("event_graph/external_dict/mitre")
DEST_DIR.mkdir(parents=True, exist_ok=True)

# MITRE 页面，用来检测最新版本 & 拼接下载 URL
ATTACK_RESOURCES_URL = "https://attack.mitre.org/resources/attack-data-and-tools/"
# 下载 URL 模板（MITRE 网站存放 Excel 文件的路径模式）
URL_TEMPLATE = "https://attack.mitre.org/docs/attack-excel-files/{version}/{domain}/{filename}"

# 下载设置
TIMEOUT = 60         # socket 超时（秒）
RETRIES = 3          # 失败后重试次数
CHUNK = 1024 * 64    # 64KB per read for streaming
BAR_WIDTH = 40

def fetch_text(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "mitre-xlsx-detector/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        # 尝试按 utf-8 解码，否则回退 latin1
        for enc in ("utf-8", "latin-1"):
            try:
                return raw.decode(enc, errors="ignore")
            except Exception:
                continue
        return raw.decode("utf-8", errors="ignore")

def detect_latest_version():
    """从 MITRE 的 resources 页面抓取第一个匹配的 vX.Y 版本号（例如 v18.0）。"""
    print("Fetching MITRE resources page to detect latest ATT&CK Excel version...", end=" ", flush=True)
    try:
        txt = fetch_text(ATTACK_RESOURCES_URL, timeout=20)
    except Exception as e:
        print("FAILED")
        raise RuntimeError(f"Failed to fetch resources page: {e}")
    # 页面中通常会按版本列出 v18.0, v17.1 等，取第一个出现的 v\d+(\.\d+)+
    m = re.search(r"\bv\d+(?:\.\d+)+\b", txt)
    if not m:
        raise RuntimeError("Could not detect version on MITRE resources page.")
    version = m.group(0)
    print(f"detected {version}")
    return version

def make_file_urls(version):
    """构造要下载的三个文件的 URL 与本地目标路径（domain 分别 enterprise-attack, mobile-attack, ics-attack）。"""
    files = []
    pairs = [
        ("enterprise-attack", f"enterprise-attack-{version}.xlsx"),
        ("mobile-attack",     f"mobile-attack-{version}.xlsx"),
        ("ics-attack",        f"ics-attack-{version}.xlsx"),
    ]
    for domain, fname in pairs:
        url = URL_TEMPLATE.format(version=version, domain=domain, filename=fname)
        dest = DEST_DIR / fname
        files.append((url, dest))
    return files

def human(n):
    for unit in ("B","KB","MB","GB"):
        if n < 1024.0:
            return f"{n:3.1f}{unit}"
        n /= 1024.0
    return f"{n:.1f}TB"

def download_stream(url, dest_path, timeout=TIMEOUT):
    """按块下载并显示进度（如果服务器提供 Content-Length 则显示百分比）。"""
    tmp = dest_path.with_suffix(dest_path.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "mitre-xlsx-downloader/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp, tmp.open("wb") as out:
        total = resp.getheader("Content-Length")
        total = int(total) if total and total.isdigit() else None
        downloaded = 0
        start = time.time()
        while True:
            chunk = resp.read(CHUNK)
            if not chunk:
                break
            out.write(chunk)
            downloaded += len(chunk)
            # render
            if total:
                frac = downloaded / total
                filled = int(frac * BAR_WIDTH)
                bar = "=" * filled + " " * (BAR_WIDTH - filled)
                speed = downloaded / (time.time() - start + 1e-9)
                print(f"\r[{bar}] {frac*100:5.1f}% {human(downloaded)}/{human(total)} {human(speed)}/s", end="", flush=True)
            else:
                elapsed = max(1e-6, time.time() - start)
                speed = downloaded / elapsed
                print(f"\rDownloaded {human(downloaded)} ({human(speed)}/s)", end="", flush=True)
        print()  # newline
    tmp.replace(dest_path)

def download_with_retry(url, dest, retries=RETRIES):
    last_err = None
    for attempt in range(1, retries+1):
        try:
            print(f"Downloading {dest.name} -> {dest} ...")
            download_stream(url, dest)
            size = dest.stat().st_size if dest.exists() else 0
            print(f"Saved {dest} ({human(size)})\n")
            return True, None
        except Exception as e:
            last_err = e
            print(f"\nAttempt {attempt} failed: {e}", file=sys.stderr)
            # 移除可能的残留临时文件
            tmp = dest.with_suffix(dest.suffix + ".part")
            try:
                if tmp.exists():
                    tmp.unlink()
            except Exception:
                pass
            if attempt < retries:
                wait = 3
                print(f"Retrying in {wait}s...", file=sys.stderr)
                time.sleep(wait)
    return False, str(last_err)

def main():
    try:
        version = detect_latest_version()
    except Exception as e:
        print("Could not detect latest version:", e, file=sys.stderr)
        sys.exit(1)

    tasks = make_file_urls(version)

    # 下载每个文件
    for url, dest in tasks:
        ok, err = download_with_retry(url, dest)
        if not ok:
            print(f"FAILED to download {dest.name}: {err}", file=sys.stderr)
        # 不在此处退出，尝试下载三个文件全部完成/失败

if __name__ == "__main__":
    main()
