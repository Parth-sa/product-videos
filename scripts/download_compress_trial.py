r"""Trial: download videos for the first 20 handles and compress them immediately.

Output: products_export_1 (1)\videos_by_handle_trial\<handle>\<variantID>_01.mp4
Each original is downloaded to a temp file, transcoded to 720p CRF 28, then deleted.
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
OUT = BASE / "videos_by_handle_trial"
TMP = OUT / ".tmp"
MANIFEST = OUT / "manifest.csv"
LOG = Path(r"C:\Users\SAMP\Downloads\requirements\download_compress_trial.log")
COL = "Variant videos (product.metafields.custom.variant_videos)"
TRIAL_HANDLES = 20
WORKERS = 4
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
    seen = {}
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            raw = (row.get(COL) or "").strip()
            if not raw:
                continue
            handle = row["Handle"]
            if handle not in [h for h, _ in seen.values()] and len({v[0] for v in seen.values()}) >= TRIAL_HANDLES:
                continue
            data = json.loads(raw)
            for variant_id, val in data.items():
                urls = val if isinstance(val, list) else [val]
                for idx, url in enumerate(urls, 1):
                    if not isinstance(url, str) or not url.startswith("http"):
                        continue
                    if url in seen:
                        continue
                    rel = Path(handle) / f"{variant_id}_{idx:02d}.mp4"
                    seen[url] = (handle, str(rel))
                    entries.append({"handle": handle, "variant": variant_id,
                                    "url": url, "rel": str(rel)})
            if len({h for h, _ in seen.values()}) >= TRIAL_HANDLES:
                break
    return entries


def download(url, dst):
    last = None
    for attempt in range(1, 4):
        try:
            safe_url = urllib.parse.quote(url, safe=":/?&=%")
            req = urllib.request.Request(safe_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=120) as r, dst.open("wb") as f:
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
    entries = collect()
    handles = sorted({e["handle"] for e in entries})
    log(f"trial handles={len(handles)} videos={len(entries)} ffmpeg={FFMPEG}")
    results = []
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futures = {ex.submit(process, e): e for e in entries}
        for n, fut in enumerate(as_completed(futures), 1):
            try:
                entry, status, raw, out = fut.result()
                results.append((entry, status, raw, out))
                log(f"[{n}/{len(entries)}] {status} {entry['rel']} "
                    f"{raw/1048576:.1f}MB -> {out/1048576:.1f}MB")
            except Exception as e:
                e0 = futures[fut]
                results.append((e0, "error", 0, 0))
                log(f"[{n}/{len(entries)}] ERROR {e0['rel']}: {e}")
    with MANIFEST.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["handle", "variant_id", "url", "output_file", "status",
                    "original_bytes", "compressed_bytes"])
        for entry, status, raw, out in results:
            w.writerow([entry["handle"], entry["variant"], entry["url"],
                        entry["rel"], status, raw, out])
    ok = sum(1 for _, s, _, _ in results if s in ("ok", "skip"))
    log(f"done: {ok}/{len(entries)} -> {OUT}")


if __name__ == "__main__":
    main()
