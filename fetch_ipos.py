import json
import os
import re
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
    if not os.path.exists(OUTPUT_FILE):
        return []
    with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("ipos"), list):
        return data["ipos"]
    return []

def parse_float(val, default=0.0):
    try:
        nums = re.findall(r"\d+\.?\d*", str(val).replace(",", ""))
        return float(nums[0]) if nums else default
    except Exception:
        return default

def fetch_nse_mainboard():
    session = requests.Session()
    session.headers.update(HEADERS)
    session.get("https://www.nseindia.com", timeout=15)
    resp = session.get("https://www.nseindia.com/api/ipo-current-issue", timeout=20)
    resp.raise_for_status()
    raw = resp.json()

    mainboard = []
    for item in raw:
        series = str(item.get("series", "")).upper()
        if series in ("EQ", "MAINBOARD", ""):
            name = (item.get("companyName") or "").strip()
            if not name:
                continue
            mainboard.append({
                "name": name,
                "openDate": item.get("issueStartDate", ""),
                "closeDate": item.get("issueEndDate", ""),
                "totalSub": parse_float(item.get("noOfTime", 0)),
            })
    return mainboard

def merge_records(existing_list, fresh_list, now_ist):
    by_name = {
        str(ipo.get("name", "")).strip().lower(): ipo
        for ipo in existing_list
        if isinstance(ipo, dict) and ipo.get("name")
    }

    for fresh in fresh_list:
        key = fresh["name"].lower()
        if key in by_name:
            rec = by_name[key]
            if fresh["openDate"] and "openDate" in rec:
                rec["openDate"] = fresh["openDate"]
            if fresh["closeDate"] and "closeDate" in rec:
                rec["closeDate"] = fresh["closeDate"]
            if fresh["totalSub"] > 0:
                if isinstance(rec.get("sub"), dict):
                    rec["sub"]["total"] = fresh["totalSub"]
                elif isinstance(rec.get("subscription"), dict):
                    rec["subscription"]["total"] = fresh["totalSub"]
                else:
                    rec["totalSubscription"] = fresh["totalSub"]
            rec["lastSynced"] = now_ist

    return list(by_name.values())

def main():
    existing = load_existing()
    now_ist = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")

    try:
        fresh = fetch_nse_mainboard()
        if not fresh:
            print("No active Mainboard IPOs returned; keeping existing array.")
            return
        merged = merge_records(existing, fresh, now_ist)
        if not merged:
            print("Merged list empty; refusing to overwrite ipos.json.")
            return
        # Direct JSON array [...] format required by the portal
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2, ensure_ascii=False)
        print(f"Updated {len(merged)} Mainboard IPOs at {now_ist}")
    except Exception as e:
        print(f"Fetch skipped due to error (existing ipos.json preserved): {e}")

if __name__ == "__main__":
    main()
