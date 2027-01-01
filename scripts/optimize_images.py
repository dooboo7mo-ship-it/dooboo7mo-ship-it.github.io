#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
moreinfolab.kr 이미지 WebP 최적화 (2027-01-02 LCP 개선)

- assets/images/*.jpg 는 그대로 보존한다(og:image·폴백·기존 링크 안전).
- 같은 이름의 .webp (원본 해상도, 품질 78)와, 폭이 800px을 넘으면
  '{stem}-800w.webp' (폭 800px) 모바일용 변형을 만든다.
- assets/images/image-manifest.json 에 원본 이미지의 실제 width/height를 기록한다.
  (build.py 가 본문 마크다운 이미지의 width/height·picture 태그를 만들 때 사용)

사용법:
  python3 scripts/optimize_images.py            # 없는 것/오래된 것만 생성
  python3 scripts/optimize_images.py --force    # 전부 다시 생성
  python3 scripts/optimize_images.py --report out.json
"""
import argparse
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
IMG_DIR = ROOT / "assets" / "images"
MANIFEST = IMG_DIR / "image-manifest.json"

WEBP_QUALITY = 78
MOBILE_WIDTH = 800
WEBP_METHOD = 6


def newer(target: Path, source: Path) -> bool:
    return target.exists() and target.stat().st_mtime >= source.stat().st_mtime and target.stat().st_size > 0


def convert(src: Path, dst: Path, width=None):
    im = Image.open(src).convert("RGB")
    if width and im.width > width:
        h = round(im.height * width / im.width)
        im = im.resize((width, h), Image.LANCZOS)
    im.save(dst, "WEBP", quality=WEBP_QUALITY, method=WEBP_METHOD)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--report", default="")
    args = ap.parse_args()

    manifest = {}
    rows = []
    for src in sorted(IMG_DIR.iterdir()):
        if src.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            continue
        if src.name == "apple-touch-icon.png":
            continue
        if src.suffix.lower() != ".jpg":
            continue
        with Image.open(src) as im:
            w, h = im.width, im.height
        manifest[src.name] = [w, h]

        webp = src.with_suffix(".webp")
        if args.force or not newer(webp, src):
            convert(src, webp)
        mobile = IMG_DIR / f"{src.stem}-{MOBILE_WIDTH}w.webp"
        if w > MOBILE_WIDTH:
            if args.force or not newer(mobile, src):
                convert(src, mobile, width=MOBILE_WIDTH)
        elif mobile.exists():
            mobile.unlink()

        rows.append({
            "name": src.name,
            "w": w,
            "h": h,
            "jpg_bytes": src.stat().st_size,
            "webp_bytes": webp.stat().st_size,
            "webp800_bytes": mobile.stat().st_size if mobile.exists() else None,
        })

    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")

    tot_jpg = sum(r["jpg_bytes"] for r in rows)
    tot_webp = sum(r["webp_bytes"] for r in rows)
    tot_800 = sum(r["webp800_bytes"] for r in rows if r["webp800_bytes"])
    print(f"images: {len(rows)}")
    print(f"jpg total   : {tot_jpg/1024/1024:.2f} MB")
    print(f"webp total  : {tot_webp/1024/1024:.2f} MB ({tot_webp/tot_jpg*100:.1f}% of jpg)")
    print(f"800w total  : {tot_800/1024/1024:.2f} MB (for {sum(1 for r in rows if r['webp800_bytes'])} images wider than {MOBILE_WIDTH}px)")
    if args.report:
        Path(args.report).write_text(json.dumps({
            "count": len(rows),
            "jpg_total": tot_jpg,
            "webp_total": tot_webp,
            "webp800_total": tot_800,
            "quality": WEBP_QUALITY,
            "images": rows,
        }, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
