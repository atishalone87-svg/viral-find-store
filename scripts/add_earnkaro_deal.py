"""
Quick CLI Helper to Queue EarnKaro Deals (Myntra / Ajio / Flipkart)
Usage:
  python scripts/add_earnkaro_deal.py --title "Snitch Navy Shirt" --store Myntra --price 659 --mrp 2638 --url "https://ekaro.in/..." --image "https://..."
"""

import argparse
import hashlib
import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
QUEUE_JSON = ROOT_DIR / "data" / "earnkaro_queue.json"


def main():
    p = argparse.ArgumentParser(description="Add a PENDING EarnKaro deal to data/earnkaro_queue.json")
    p.add_argument("--title", required=True)
    p.add_argument("--store", default="Myntra", choices=["Myntra", "Ajio", "Flipkart", "Meesho", "Amazon"])
    p.add_argument("--category", default="Fashion")
    p.add_argument("--price", type=int, required=True)
    p.add_argument("--mrp", type=int, default=0)
    p.add_argument("--url", required=True, help="Your EarnKaro ekaro.in link")
    p.add_argument("--image", default="", help="Product image URL (optional)")
    args = p.parse_args()

    QUEUE_JSON.parent.mkdir(parents=True, exist_ok=True)
    payload = {"deals": []}
    if QUEUE_JSON.exists():
        try:
            payload = json.loads(QUEUE_JSON.read_text(encoding="utf-8"))
        except Exception:
            pass

    disc = round((1 - args.price / args.mrp) * 100) if args.mrp > args.price > 0 else 50
    deal_id = "EK_" + hashlib.md5(args.url.encode()).hexdigest()[:10].upper()

    payload.setdefault("deals", []).append({
        "asin": deal_id,
        "title": args.title.strip(),
        "store": args.store,
        "category": args.category,
        "est_commission_pct": 8.0,
        "price": args.price,
        "price_str": f"₹{args.price:,}",
        "original_str": f"₹{args.mrp:,}" if args.mrp > 0 else "",
        "discount": disc,
        "is_all_time_low": disc >= 70,
        "image": args.image.strip(),
        "affiliate_url": args.url.strip(),
        "score": 150 + disc,
        "status": "PENDING",
    })
    QUEUE_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Queued EarnKaro deal [{deal_id}]: {args.title} ({args.store}, {disc}% OFF)")


if __name__ == "__main__":
    main()
