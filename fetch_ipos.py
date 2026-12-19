import json
import os
from datetime import datetime, timezone, timedelta
import requests

IST = timezone(timedelta(hours=5, minutes=30))
OUTPUT_FILE = "ipos.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/market-data/all-upcoming-issues-ipo",
}

def load_existing():
    if os.path.exists(OUTPUT_FILE):
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"updated_at": "", "ipos": []}

def fetch_nse_mainboard():
    session = requests.Session()
    session.headers.update(HEADERS)
    # Warm-up request to establish NSE session cookies
    session.get("https://www.nseindia.com", timeout=15)
    resp = session.get("https://www.nseindia.com/api/ipo-current-issue", timeout=20)
    resp.raise_for_status()
    raw = resp.json()

    # Keep only Mainboard IPOs (exclude SME series)
    mainboard = []
    for item in raw:
        series = str(item.get("series", "")).upper()
        if series in ("EQ", "MAINBOARD", ""):
            mainboard.append({
                "symbol": item.get("symbol", ""),
                "name": item.get("companyName", ""),
                "status": item.get("status", "Open"),
                "openDate": item.get("issueStartDate", ""),
                "closeDate": item.get("issueEndDate", ""),
                "priceBand": item.get("issuePrice", ""),
                "issueSize": item.get("issueSize", ""),
                "totalSubscription": item.get("noOfTime", "0"),
                "source": "NSE Official"
            })
    return mainboard

def merge_records(existing_list, fresh_list):
    # Preserve existing manual/API GMP & Pros/Cons while updating live dates/subscription
    by_name = {ipo.get("name", "").lower(): ipo for ipo in existing_list}
    for fresh in fresh_list:
        key = fresh["name"].lower()
        if key in by_name:
            by_name[key].update({k: v for k, v in fresh.items() if v})
        else:
            fresh.setdefault("gmp", 0)
            fresh.setdefault("pros", [])
            fresh.setdefault("cons", [])
            by_name[key] = fresh
    return list(by_name.values())

def main():
    existing = load_existing()
    now_ist = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")

    try:
        fresh = fetch_nse_mainboard()
        if not fresh:
            print("No active Mainboard IPOs returned; keeping existing snapshot.")
            return
        merged = merge_records(existing.get("ipos", []), fresh)
        payload = {"updated_at": now_ist, "count": len(merged), "ipos": merged}
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        print(f"Updated {len(merged)} Mainboard IPOs at {now_ist}")
    except Exception as e:
        # Crash-safe: never overwrite working data if NSE temporarily blocks cloud IP
        print(f"Fetch skipped due to error (existing ipos.json preserved): {e}")

if __name__ == "__main__":
    main()
