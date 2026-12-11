"""
Affiliate Reel Bridge (Viral_Find_Store/scripts/render_deal_reel.py)
Downloads top deals' product images from docs/deals.json and renders a styled
1080x1920 vertical Affiliate Reel using ../affiliate_pipeline.py.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
PROMPT_SKILL_DIR = ROOT_DIR.parent
DEALS_JSON = ROOT_DIR / "docs" / "deals.json"
REEL_RAW_DIR = ROOT_DIR / "temp_work" / "reel_raw"
EXPORT_DIR = ROOT_DIR / "Export"


def main():
    if not DEALS_JSON.exists():
        raise FileNotFoundError(f"Missing {DEALS_JSON}. Run collect_and_post.py first.")

    data = json.loads(DEALS_JSON.read_text(encoding="utf-8"))
    deals = data.get("deals", [])[:3]
    if not deals:
        print("No deals in docs/deals.json yet.")
        return

    if REEL_RAW_DIR.exists():
        shutil.rmtree(REEL_RAW_DIR, ignore_errors=True)
    REEL_RAW_DIR.mkdir(parents=True, exist_ok=True)
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    for idx, d in enumerate(deals, 1):
        img_url = d.get("image")
        if not img_url:
            continue
        r = requests.get(img_url, timeout=20)
        if r.status_code == 200:
            out_img = REEL_RAW_DIR / f"{idx:02d}_{d['asin']}.jpg"
            out_img.write_bytes(r.content)
            print(f"Downloaded deal image #{idx}: {out_img.name}")

    aff_script = PROMPT_SKILL_DIR / "affiliate_pipeline.py"
    if not aff_script.exists():
        print(f"affiliate_pipeline.py not found at {aff_script}")
        return

    out_mp4 = EXPORT_DIR / "viral_find_store_reel.mp4"
    cmd = [sys.executable, str(aff_script), "--raw", str(REEL_RAW_DIR), "--out", str(out_mp4)]
    print("Running affiliate_pipeline.py...")
    subprocess.run(cmd, check=True)
    print(f"Reel ready for @viral.find.store & Shopping Deal Alert: {out_mp4}")


if __name__ == "__main__":
    main()
