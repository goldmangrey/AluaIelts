"""Bounded source-image gate. Reads originals; never regenerates or edits product images.

Reading: compare every retained raster to its explicit PDF crop/scale.
Listening: verify hash-pinned provenance for every displayed source image; record
unverified secondary material separately. Semantic proofreading remains a separate claim.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fitz  # noqa: E402
from PIL import Image, ImageChops, ImageDraw  # noqa: E402

from app.modules.reading.catalog import ReadingCatalog  # noqa: E402


def validate(source_root, output):
    catalog = ReadingCatalog()
    documents = {}
    records = []
    thumbs = []
    try:
        for asset in catalog.assets.values():
            path = source_root / asset["pdf_file"]
            if path not in documents:
                documents[path] = fitz.open(path)
            page = documents[path][asset["pdf_page"] - 1]
            box = fitz.Rect(asset["crop_box"])
            assert page.rect.contains(box), asset["id"]
            scale = asset["render_scale"]
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), clip=box, alpha=False)
            source = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            with Image.open(catalog.path(asset["path"])) as actual:
                actual = actual.convert("RGB")
                identical = (
                    source.size == actual.size
                    and ImageChops.difference(source, actual).getbbox() is None
                )
                thumb = actual.copy()
                thumb.thumbnail((175, 220))
                tile = Image.new("RGB", (195, 255), "white")
                tile.paste(thumb, ((195 - thumb.width) // 2, 20))
                ImageDraw.Draw(tile).text(
                    (4, 240), f"C{asset['id'].split('-')[1]} p{asset['pdf_page']}", fill="black"
                )
                thumbs.append(tile)
            records.append(
                {
                    "id": asset["id"],
                    "pdf": str(path),
                    "page": asset["pdf_page"],
                    "crop_in_page": True,
                    "pixel_identical": identical,
                }
            )
        for batch in range(0, len(thumbs), 30):
            sheet = Image.new("RGB", (195 * 6, 255 * 5), "#dddddd")
            for i, tile in enumerate(thumbs[batch : batch + 30]):
                sheet.paste(tile, ((i % 6) * 195, (i // 6) * 255))
            sheet.save(output.parent / f"reading-contact-{batch // 30 + 1}.png")
        registry = json.loads(
            (ROOT.parent / "web/src/features/listening/visual-materials.json").read_text()
        )
        verified = []
        unverified = []
        sources = {}
        for part, row in registry["parts"].items():
            fidelity = row.get("source_fidelity", {})
            for aid, image in fidelity.get("images", {}).items():
                if not image.get("verified"):
                    unverified.append({"part": part, "asset": aid})
                    continue
                book = int(part.split("-")[1])
                path = source_root / f"ieltsbooks/Cambridge-IELTS-{book:02}.pdf"
                if path not in sources:
                    sources[path] = hashlib.sha256(path.read_bytes()).hexdigest()
                assert sources[path] == image["pdf_sha256"], part
                verified.append({"part": part, "asset": aid})
        report = {
            "reading": records,
            "reading_pixel_identical": sum(r["pixel_identical"] for r in records),
            "listening_existing_source_provenance_hashes_revalidated": len(verified),
            "listening_unverified_material": unverified,
            "note": (
                "Pixel/provenance checks do not certify all task/key semantics "
                "or complete source text."
            ),
        }
        output.write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps({k: v for k, v in report.items() if k != "reading"}))
        return report
    finally:
        for doc in documents.values():
            doc.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-root", type=Path, required=True)
    p.add_argument("--output", type=Path, default=ROOT.parent / "work/stage1/source-assets.json")
    args = p.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result = validate(args.source_root, args.output)
    raise SystemExit(result["reading_pixel_identical"] != len(result["reading"]))
