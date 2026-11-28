r"""Download all unique variant videos and compress them immediately.

Output: products_export_1 (1)\videos_by_handle\<handle>\<variantID>_01.mp4
Settings: 15 fps, 720p, H.264 CRF 23, no audio.
Originals are streamed to a temp file, transcoded, then deleted.
"""
import csv
import hashlib
import json
import subprocess
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import imageio_ffmpeg

BASE = Path(r"C:\Users\SAMP\Downloads\products_export_1 (1)")
CSV = BASE / "products_export_1.csv"
OUT = BASE / "videos_by_handle"
TMP = OUT / ".tmp"
MANIFEST = OUT / "manifest.csv"
URL_MAP = OUT / "url_map.csv"
LOG = Path(r"C:\Users\SAMP\Downloads\requirements\download_compress_all.log")
COL = "Variant videos (product.metafields.custom.variant_videos)"
WORKERS = 6
FPS = 15
CRF = 23
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def log(msg):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def collect():
    entries = []
    mapping = []
    seen = {}
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            raw = (row.get(COL) or "").strip()
            if not raw:
                continue
            handle = row["Handle"]
            for variant_id, val in json.loads(raw).items():
                urls = val if isinstance(val, list) else [val]
                for idx, url in enumerate(urls, 1):
                    if not isinstance(url, str) or not url.startswith("http"):
                        continue
                    if url in seen:
                        rel = seen[url]
                    else:
                        rel = str(Path(handle) / f"{variant_id}_{idx:02d}.mp4")
                        seen[url] = rel
                        entries.append({"handle": handle, "variant": variant_id,
                                        "url": url, "rel": rel})
                    mapping.append((handle, variant_id, url, rel))
    return entries, mapping


def download(url, dst):
    last = None
    for attempt in range(1, 4):
        try:
            safe_url = urllib.parse.quote(url, safe=":/?&=%")
            req = urllib.request.Request(safe_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=180) as r, dst.open("wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
            return dst.stat().st_size
        except Exception as e:
            last = e
            if dst.exists():
                dst.unlink()
            time.sleep(2 * attempt)
    raise RuntimeError(f"download failed: {last}")


def compress(src, dst):
    vf = (f"fps={FPS},"
          "scale=1280:720:force_original_aspect_ratio=decrease,"
          "pad=1280:720:(ow-iw)/2:(oh-ih)/2")
    cmd = [FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
           "-i", str(src), "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
           "-crf", str(CRF), "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           "-an", str(dst)]
    subprocess.run(cmd, check=True, capture_output=True)


def process(entry):
    final = OUT / entry["rel"]
    final.parent.mkdir(parents=True, exist_ok=True)
    if final.exists() and final.stat().st_size > 10000:
        return entry, "skip", 0, final.stat().st_size
    key = hashlib.sha1(entry["url"].encode()).hexdigest()[:16]
    tmp = TMP / f"{key}.mp4"
    size = download(entry["url"], tmp)
    compress(tmp, final)
    out_size = final.stat().st_size
    tmp.unlink(missing_ok=True)
    return entry, "ok", size, out_size


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    entries, mapping = collect()
    with URL_MAP.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["handle", "variant_id", "url", "output_file"])
        w.writerows(mapping)
    log(f"full run: handles={len({e['handle'] for e in entries})} "
        f"unique_videos={len(entries)} workers={WORKERS} fps={FPS} crf={CRF}")

    with MANIFEST.open("w", encoding="utf-8", newline="") as mf:
        mw = csv.writer(mf)
        mw.writerow(["handle", "variant_id", "url", "output_file", "status",
                     "original_bytes", "compressed_bytes"])
        mf.flush()
        ok = 0
        started = time.time()
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futures = {ex.submit(process, e): e for e in entries}
            for n, fut in enumerate(as_completed(futures), 1):
                try:
                    entry, status, raw, out = fut.result()
                    ok += status in ("ok", "skip")
                except Exception as e:
                    entry = futures[fut]
                    status, raw, out = "error", 0, 0
                    log(f"ERROR {entry['rel']}: {e}")
                mw.writerow([entry["handle"], entry["variant"], entry["url"],
                             entry["rel"], status, raw, out])
                mf.flush()
                if n % 25 == 0 or n == len(entries):
                    elapsed = time.time() - started
                    rate = n / elapsed if elapsed else 0
                    eta = (len(entries) - n) / rate if rate else 0
                    log(f"[{n}/{len(entries)}] ok={ok} "
                        f"rate={rate*60:.1f}/min eta={eta/60:.0f}min")
    log(f"done: {ok}/{len(entries)} -> {OUT}")


if __name__ == "__main__":
    main()
