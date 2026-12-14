"""
24/7 Auto Deal Collector & Telegram + Storefront Publisher
(Viral_Find_Store/scripts/collect_and_post.py)

1. Scans high-commission, high-need Indian Amazon deals from live public feeds.
2. Filters out low-commission electronics (mobiles/TVs) and low-discount junk.
3. Injects your clean Amazon Associates tag (?tag=smartdealh0b9-21).
4. Deduplicates against data/posted_deals.json (14-day cooldown).
5. Posts formatted deal cards with photo + inline CTA buttons to @hotdealalert2026.
6. Updates docs/deals.json for the live GitHub Pages Bio Storefront.
"""

import argparse
import html
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, urlparse, urlunparse, parse_qs

import requests
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DOCS_DIR = ROOT_DIR / "docs"
POSTED_JSON = DATA_DIR / "posted_deals.json"
EARNKARO_QUEUE_JSON = DATA_DIR / "earnkaro_queue.json"
DEALS_JSON = DOCS_DIR / "deals.json"

load_dotenv(ROOT_DIR / ".env")

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL", "@hotdealalert2026").strip()
AMAZON_TAG = os.getenv("AMAZON_TAG", "smartdealh0b9-21").strip()
WHAPI_TOKEN = os.getenv("WHAPI_TOKEN", "").strip()
WHATSAPP_CHANNEL_ID = os.getenv("WHATSAPP_CHANNEL_ID", "").strip()

IST = timezone(timedelta(hours=5, minutes=30))

# High-commission + needful categories (Amazon India ~5% to 9% slabs)
CATEGORY_ROUTES = [
    ("/deals/kitchen", "Kitchen & Home", 9.0, 25),
    ("/deals/home", "Home Essentials", 9.0, 25),
    ("/deals/bags-accessories", "Bags & Travel", 9.0, 20),
    ("/deals/footwear", "Footwear", 9.0, 18),
    ("/deals/clothing", "Fashion", 9.0, 18),
    ("/deals/beauty-cosmetics", "Beauty & Grooming", 7.5, 16),
    ("/deals/books-stationery", "Books & Study", 8.0, 16),
    ("/deals/office-supplies", "Office & Desk", 7.0, 14),
    ("/deals/store/amazon-in", "Top Amazon Deals", 5.0, 10),
]

# Skip low-commission (0.2%-1%) or adult/irrelevant items
SKIP_KEYWORDS = (
    "smartphone", "iphone", "5g mobile", "android phone", "redmi note",
    "smart tv", "qled tv", "oled tv", "refrigerator", "washing machine",
    "air conditioner", "gold coin", "silver coin", "diaper", "sanitary",
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def build_amazon_affiliate_url(raw_url: str) -> str:
    """Normalizes any Amazon India URL to clean /dp/ASIN?tag=AMAZON_TAG."""
    m = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", raw_url)
    if m:
        asin = m.group(1)
        return f"https://amazon.in/dp/{asin}?tag={AMAZON_TAG}"

    parsed = urlparse(raw_url)
    netloc = re.sub(r"^www\.", "", parsed.netloc, flags=re.I)
    qs = parse_qs(parsed.query)
    qs["tag"] = [AMAZON_TAG]
    clean_q = urlencode({k: v[0] for k, v in qs.items()})
    return urlunparse((parsed.scheme or "https", netloc, parsed.path, "", clean_q, ""))


def extract_asin(url: str) -> str:
    m = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", url)
    return m.group(1) if m else url


def fetch_deals_from_route(route: str, cat_label: str, est_comm: float, cat_bonus: int) -> list:
    url = f"https://pricehistoryapp.com{route}"
    for attempt in range(2):
        try:
            r = requests.get(url, headers=HEADERS, timeout=22)
            if r.status_code != 200:
                continue
            chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', r.text, re.S)
            rsc = ""
            for c in chunks:
                try:
                    rsc += json.loads(f'"{c}"')
                except Exception:
                    rsc += c

            raw_deals = re.findall(r'"deal":(\{.*?"featured":(?:true|false)\})', rsc)
            out = []
            for raw in raw_deals:
                try:
                    d = json.loads(raw)
                except Exception:
                    continue
                if d.get("storeId") != "amazon-in":
                    continue
                title = (d.get("title") or "").strip()
                raw_url = (d.get("url") or "").strip()
                img = (d.get("image") or "").strip()
                price = int(d.get("rawPrice") or 0)
                disc = int(d.get("rawDiscount") or 0)
                if not title or not raw_url or not img or price <= 0:
                    continue

                # Quality & Commission filters
                t_low = title.lower()
                if any(k in t_low for k in SKIP_KEYWORDS):
                    continue
                if price < 149 or price > 5500:
                    continue
                if disc < 40 and not d.get("isAllTimeLow"):
                    continue

                asin = extract_asin(raw_url)
                aff_url = build_amazon_affiliate_url(raw_url)

                # Rank by commission potential + discount + all-time-low + impulse price sweet spot
                score = disc + cat_bonus
                if 199 <= price <= 1999:
                    score += 18
                if d.get("isAllTimeLow"):
                    score += 15
                if (d.get("rating") or 0) >= 3.8:
                    score += 8

                out.append({
                    "asin": asin,
                    "title": title,
                    "store": "Amazon",
                    "category": cat_label,
                    "est_commission_pct": est_comm,
                    "price": price,
                    "price_str": d.get("price") or f"₹{price:,}",
                    "original_str": d.get("original") or "",
                    "discount": disc,
                    "is_all_time_low": bool(d.get("isAllTimeLow")),
                    "image": img,
                    "affiliate_url": aff_url,
                    "score": score,
                    "checked_at": d.get("priceCheckedAt") or "",
                })
            return out
        except Exception as e:
            if attempt == 1:
                print(f"[Feed] Notice on {route}: {e}")
            time.sleep(1.5)
    return []


def collect_ranked_deals() -> list:
    by_asin = {}
    for route, cat_label, est_comm, cat_bonus in CATEGORY_ROUTES:
        items = fetch_deals_from_route(route, cat_label, est_comm, cat_bonus)
        print(f"Scanned {route:<25} -> {len(items)} qualified Amazon deals")
        for it in items:
            asin = it["asin"]
            if asin not in by_asin or it["score"] > by_asin[asin]["score"]:
                by_asin[asin] = it
        time.sleep(0.6)

    ranked = sorted(by_asin.values(), key=lambda x: -x["score"])
    return ranked


def load_posted_history() -> dict:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if POSTED_JSON.exists():
        try:
            return json.loads(POSTED_JSON.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"posted": {}}


def save_posted_history(hist: dict):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    POSTED_JSON.write_text(json.dumps(hist, indent=2, ensure_ascii=False), encoding="utf-8")


def update_storefront_json(new_deals: list):
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    existing = []
    if DEALS_JSON.exists():
        try:
            payload = json.loads(DEALS_JSON.read_text(encoding="utf-8"))
            existing = payload.get("deals", [])
        except Exception:
            existing = []

    seen = {d["asin"]: d for d in existing if d.get("asin")}
    now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    for d in new_deals:
        d_copy = dict(d)
        d_copy["posted_at"] = now_ist
        seen[d["asin"]] = d_copy

    # Keep latest 48 deals on storefront
    merged = sorted(seen.values(), key=lambda x: x.get("posted_at", ""), reverse=True)[:48]
    DEALS_JSON.write_text(
        json.dumps({"updated_at": now_ist, "store_name": "Viral Find Store", "deals": merged}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Updated storefront catalog: {DEALS_JSON} ({len(merged)} deals)")


def load_earnkaro_queue() -> list:
    if not EARNKARO_QUEUE_JSON.exists():
        return []
    try:
        data = json.loads(EARNKARO_QUEUE_JSON.read_text(encoding="utf-8"))
        return data.get("deals", [])
    except Exception:
        return []


def save_earnkaro_queue(deals: list):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    EARNKARO_QUEUE_JSON.write_text(json.dumps({"deals": deals}, indent=2, ensure_ascii=False), encoding="utf-8")


def poll_telegram_inbox_into_queue(hist: dict):
    """Optional Telegram inbox poller: safely skips if a webhook (e.g. Make.com) is active."""
    if not BOT_TOKEN:
        return
    offset = int(hist.get("last_update_id", 0)) + 1
    try:
        r = requests.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates", params={"offset": offset, "timeout": 3}, timeout=10)
        if r.status_code == 409 or not r.json().get("ok"):
            return
        updates = r.json().get("result", [])
        if not updates:
            return
        queue = load_earnkaro_queue()
        existing_urls = {x.get("affiliate_url") for x in queue}
        for up in updates:
            hist["last_update_id"] = max(int(hist.get("last_update_id", 0)), int(up["update_id"]))
            msg = up.get("message") or {}
            txt = (msg.get("text") or msg.get("caption") or "").strip()
            urls = re.findall(r"https?://\S+", txt)
            ek_urls = [u for u in urls if any(d in u.lower() for d in ("ekaro.in", "earnkaro", "fktr.in", "myntr.it", "ajiio.in", "amzn.to", "amazon.in"))]
            if not ek_urls:
                continue
            url = ek_urls[0]
            if "amazon.in" in url.lower():
                url = build_amazon_affiliate_url(url)
            if url in existing_urls:
                continue
            store = "Myntra" if "mynt" in txt.lower() else ("Ajio" if "ajio" in txt.lower() else ("Flipkart" if "flip" in txt.lower() or "fktr" in url.lower() else "Amazon"))
            price_m = re.search(r"₹\s*([\d,]+)", txt)
            price = int(price_m.group(1).replace(",", "")) if price_m else 499
            disc_m = re.search(r"(\d{2})%", txt)
            disc = int(disc_m.group(1)) if disc_m else 50
            title_line = next((ln.strip() for ln in txt.splitlines() if ln.strip() and "http" not in ln), f"{store} Hot Deal")
            queue.append({
                "asin": f"EK_{up['update_id']}",
                "title": title_line[:140],
                "store": store,
                "category": "Fashion" if store in ("Myntra", "Ajio") else "Top Deals",
                "est_commission_pct": 8.0,
                "price": price,
                "price_str": f"₹{price:,}",
                "original_str": "",
                "discount": disc,
                "is_all_time_low": False,
                "image": "",
                "affiliate_url": url,
                "score": 160,
                "status": "PENDING",
            })
            existing_urls.add(url)
        save_earnkaro_queue(queue)
    except Exception:
        return


def post_deal_to_telegram(deal: dict) -> dict:
    if not BOT_TOKEN or not CHANNEL_ID:
        return {"ok": False, "error": "Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHANNEL"}

    store = deal.get("store") or "Amazon"
    badge = f"🔥 {deal['discount']}% OFF" if deal.get("discount") else "✨ SPECIAL OFFER"
    title_esc = html.escape(deal["title"][:140])
    cat_esc = html.escape(deal["category"])
    orig = f"<s>{html.escape(deal['original_str'])}</s>" if deal.get("original_str") else ""
    time_stamp = datetime.now(IST).strftime("%d/%m/%Y %H:%M IST")

    caption = (
        f"<b>{badge}</b>\n"
        f"<i>{html.escape(store)} • {cat_esc}</i>\n\n"
        f"🛍️ <b>{title_esc}</b>\n\n"
        f"💰 <b>Deal Price: {html.escape(deal['price_str'])}</b> {orig}\n\n"
        f"👉 <a href=\"{deal['affiliate_url']}\">Check Product on {html.escape(store)}</a>\n"
        f"🕒 <i>Price as of {time_stamp}. May vary or expire.</i>\n\n"
        f"📢 <i>#Ad #AmazonAssociate • As an Amazon Associate I earn from qualifying purchases.</i>\n"
        f'🔔 Join <a href="https://t.me/hotdealalert2026">Shopping Deal Alert</a>'
    )

    reply_markup = {
        "inline_keyboard": [
            [{"text": f"🛒 Buy on {store} ({deal['price_str']})", "url": deal["affiliate_url"]}],
        ]
    }

    if deal.get("image"):
        r = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto",
            json={
                "chat_id": CHANNEL_ID,
                "photo": deal["image"],
                "caption": caption,
                "parse_mode": "HTML",
                "reply_markup": reply_markup,
            },
            timeout=25,
        )
        data = r.json()
        if data.get("ok"):
            return data

    r2 = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        json={
            "chat_id": CHANNEL_ID,
            "text": caption,
            "parse_mode": "HTML",
            "reply_markup": reply_markup,
            "disable_web_page_preview": False,
        },
        timeout=25,
    )
    return r2.json()


def post_deal_to_whatsapp(deal: dict) -> dict:
    """Posts the same deal cleanly to the configured WhatsApp Channel via Whapi."""
    if not WHAPI_TOKEN or not WHATSAPP_CHANNEL_ID:
        return {"skipped": True, "reason": "WHAPI_TOKEN or WHATSAPP_CHANNEL_ID not set"}

    store = deal.get("store") or "Amazon"
    badge = f"🔥 {deal['discount']}% OFF" if deal.get("discount") else "✨ SPECIAL OFFER"
    orig = f"  ~{deal['original_str']}~" if deal.get("original_str") else ""
    time_stamp = datetime.now(IST).strftime("%d/%m/%Y %H:%M IST")

    caption = (
        f"*{badge}*\n"
        f"_{store} • {deal['category']}_\n\n"
        f"🛍️ *{deal['title'][:140]}*\n\n"
        f"💰 *Deal Price: {deal['price_str']}*{orig}\n\n"
        f"👉 Check Product on {store}: {deal['affiliate_url']}\n"
        f"🕒 _Price as of {time_stamp}. May vary or expire._\n\n"
        f"📢 _#Ad #AmazonAssociate • As an Amazon Associate I earn from qualifying purchases._\n"
        f"🔔 *Shopping Deal Alert*"
    )
    headers = {
        "Authorization": f"Bearer {WHAPI_TOKEN}",
        "Content-Type": "application/json",
    }

    try:
        if deal.get("image"):
            r = requests.post(
                "https://gate.whapi.cloud/messages/image",
                json={"to": WHATSAPP_CHANNEL_ID, "media": deal["image"], "caption": caption},
                headers=headers,
                timeout=25,
            )
            if r.ok:
                return {"ok": True, "status": r.status_code}
            if r.status_code == 401:
                return {"ok": False, "status": 401, "error": r.text[:200]}

        r2 = requests.post(
            "https://gate.whapi.cloud/messages/text",
            json={"to": WHATSAPP_CHANNEL_ID, "body": caption},
            headers=headers,
            timeout=25,
        )
        return {"ok": r2.ok, "status": r2.status_code, "error": "" if r2.ok else r2.text[:200]}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def main():
    parser = argparse.ArgumentParser(description="Auto-collect high-commission deals & post to Telegram + Storefront")
    parser.add_argument("--max-posts", type=int, default=2, help="Max new deals to post per run (default 2)")
    parser.add_argument("--cooldown-days", type=int, default=14, help="Days before an ASIN can repeat")
    parser.add_argument("--dry-run", action="store_true", help="Collect and rank without posting to Telegram")
    args = parser.parse_args()

    hist = load_posted_history()
    poll_telegram_inbox_into_queue(hist)
    ek_all = load_earnkaro_queue()
    ek_pending = [d for d in ek_all if d.get("status") == "PENDING"]

    ranked = collect_ranked_deals()
    posted_map = hist.get("posted", {})
    cutoff = (datetime.now(timezone.utc) - timedelta(days=args.cooldown_days)).isoformat()

    fresh_amz = [
        d for d in ranked
        if d["asin"] not in posted_map or posted_map[d["asin"]].get("ts", "") < cutoff
    ]
    print(f"EarnKaro pending: {len(ek_pending)} | Amazon qualified: {len(ranked)} | Fresh Amazon: {len(fresh_amz)}")

    # Mix: up to 1 EarnKaro (Myntra/Ajio/Flipkart) + remaining slots Amazon
    selected = []
    if ek_pending and args.max_posts >= 1:
        selected.append(ek_pending[0])
    for d in fresh_amz:
        if len(selected) >= args.max_posts:
            break
        selected.append(d)
    if len(selected) < args.max_posts and len(ek_pending) > 1:
        for d in ek_pending[1:]:
            if len(selected) >= args.max_posts:
                break
            selected.append(d)
    if not selected:
        print("No fresh deals to post in this cycle.")
        return

    if args.dry_run:
        for d in selected:
            print(f"[DRY-RUN] {d['category']} | {d['discount']}% OFF | {d['price_str']} | {d['title'][:60]} -> {d['affiliate_url']}")
        return

    posted_now = []
    for d in selected:
        res = post_deal_to_telegram(d)
        if res.get("ok"):
            msg_id = res["result"]["message_id"]
            posted_map[d["asin"]] = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "title": d["title"],
                "price": d["price_str"],
                "discount": d["discount"],
                "message_id": msg_id,
            }
            posted_now.append(d)
            print(f"✅ Posted to {CHANNEL_ID} (msg {msg_id}): {d['title'][:55]} [{d['discount']}% OFF]")
            wa_res = post_deal_to_whatsapp(d)
            if wa_res.get("ok"):
                print(f"✅ Posted to WhatsApp Channel ({WHATSAPP_CHANNEL_ID})")
            elif not wa_res.get("skipped"):
                print(f"⚠️ WhatsApp post failed: {wa_res}")
            time.sleep(2.0)
        else:
            print(f"❌ Failed posting {d['asin']}: {res}")

    if posted_now:
        posted_ids = {x["asin"] for x in posted_now}
        for item in ek_all:
            if item.get("asin") in posted_ids:
                item["status"] = "POSTED"
        if ek_all:
            save_earnkaro_queue(ek_all)
        hist["posted"] = posted_map
        save_posted_history(hist)
        update_storefront_json(posted_now)


if __name__ == "__main__":
    main()
