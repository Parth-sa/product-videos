# product-videos

Compressed product videos extracted from `products_export_1.csv` and organized by Shopify handle.

## What is in this repo

- One folder per handle that owns at least one unique video.
- Files named `<variant_id>_01.mp4`, `<variant_id>_02.mp4`, etc.
- `manifest.csv` — one row per stored video, with status and original/compressed sizes.
- `url_map.csv` — every URL from the CSV mapped to the stored file, including duplicates.
- `video_links_with_product_names.xlsx` — Excel sheet of all video links with product names.
- `scripts/` — the downloader/compressor used to build this dataset.

## Source data

Source CSV: `C:\Users\SAMP\Downloads\products_export_1 (1)\products_export_1.csv`

Column used: `Variant videos (product.metafields.custom.variant_videos)`

The CSV contains:

- 1,798 handles with video data
- 4,319 unique video URLs
- 66,998 handle/variant/URL entries

Only one copy of each unique URL is stored. Handles whose videos were duplicates are listed in `url_map.csv` pointing to the stored file.

## Compression settings

- Frame rate: 15 fps
- Resolution: 1280x720, aspect preserved with padding if needed
- Codec: H.264 (`libx264`), CRF 23, `yuv420p`
- Audio: removed
- Fast-start enabled for web playback

Original videos were roughly 16–19 MB each. Compressed videos are roughly 0.6–2.0 MB each.

## Storage

MP4 files are stored as regular Git blobs. No Git LFS is required. The repository is about 4.85 GB, close to GitHub's 5 GB hard limit.

## Regenerating

See `scripts/download_compress_all.py`. It streams each original to a temporary file, transcodes it, then deletes the original, so disk usage stays low.

Requirements:

```bash
pip install -r scripts/requirements.txt
```

Then run the script with the CSV path and output folder adjusted if needed.

## Notes

- The source CSV and original uncompressed videos are not stored in this repo.
- The `.tmp` folder is ignored by Git.
- 6 source URLs return HTTP 404 and could not be downloaded. They are recorded with `status=error` in `manifest.csv`; they belong to the `ring-jana-platinum`, `ring-jana-rose-gold`, and `ring-jana-yellow-gold` handles.
