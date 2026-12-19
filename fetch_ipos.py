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
    """Load existing ipos.json safely whether it is a direct array or { ipos: [...] }."""
    if not os.path.exists(OUTPUT_FILE):
        return []
    try:
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and isinstance(data.get("ipos"), list):
            return data["ipos"]
    except Exception:
        pass
    return []


def parse_float(val, default=0.0):
    try:
        nums = re.findall(r"\d+\.?\d*", str(val).replace(",", ""))
        return float(nums[0]) if nums else default
    except Exception:
        return default


def parse_price_band(price_str):
    """Extract (priceLow, priceHigh) from strings like '₹512 - ₹539' or '539'."""
    nums = re.findall(r"\d+\.?\d*", str(price_str or "").replace(",", ""))
    if len(nums) >= 2:
        return float(nums[0]), float(nums[1])
    if len(nums) == 1:
        val = float(nums[0])
        return val, val
    return 0.0, 0.0


def normalize_status(raw_status):
    s = str(raw_status or "").lower()
    if "upcom" in s or "forthcom" in s:
        return "Upcoming"
    if "clos" in s or "list" in s:
        return "Closed"
    return "Open"


def fetch_nse_mainboard():
    """Fetch active/upcoming Mainboard IPOs from NSE, excluding SME series."""
    session = requests.Session()
    session.headers.update(HEADERS)
    # Warm-up request to establish NSE cookies
    session.get("https://www.nseindia.com", timeout=15)
    resp = session.get("https://www.nseindia.com/api/ipo-current-issue", timeout=20)
    resp.raise_for_status()
    raw = resp.json()

    mainboard = []
    for item in raw:
        series = str(item.get("series", "")).upper()
        if series not in ("EQ", "MAINBOARD", ""):
            continue
        name = str(item.get("companyName") or "").strip()
        if not name:
            continue

        symbol = str(item.get("symbol") or re.sub(r"[^A-Za-z0-9]", "", name)[:10]).upper()
        price_low, price_high = parse_price_band(item.get("issuePrice", ""))
        lot_size = int(parse_float(item.get("lotSize", 1), 1)) or 1
        total_sub = parse_float(item.get("noOfTime", 0), 0.0)
        issue_size_cr = parse_float(item.get("issueSize", 0), 0.0)

        mainboard.append({
            "id": f"{symbol.lower()}-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')[:24]}",
            "symbol": symbol,
            "name": name,
            "sector": "Mainboard Equity",
            "status": normalize_status(item.get("status", "Open")),
            "openDate": str(item.get("issueStartDate") or "TBA"),
            "closeDate": str(item.get("issueEndDate") or "TBA"),
            "allotmentDate": "TBA",
            "listingDate": "TBA",
            "priceLow": price_low,
            "priceHigh": price_high,
            "lotSize": lot_size,
            "issueSizeCr": issue_size_cr,
            "freshPct": 0,
            "ofsPct": 0,
            "gmp": 0,
            "gmpUpdated": "",
            "sub": {
                "qib": 0,
                "nii": 0,
                "sNii": 0,
                "bNii": 0,
                "retail": 0,
                "total": total_sub,
            },
            "financials": {
                "revGrowthPct": None,
                "patGrowthPct": None,
                "roePct": None,
                "debtToEquity": None,
                "peRatio": None,
            },
            "pros": [],
            "cons": [],
            "summary": "",
            "source": "NSE Official",
        })
    return mainboard


def merge_records(existing_list, fresh_list, now_ist):
    """Preserve existing GMP, Pros/Cons, and Financials while updating live NSE data & adding new IPOs."""
    by_key = {}
    for rec in existing_list:
        if isinstance(rec, dict) and rec.get("name"):
            by_key[str(rec["name"]).strip().lower()] = rec

    for fresh in fresh_list:
        key = fresh["name"].strip().lower()
        if key in by_key:
            rec = by_key[key]
            rec["status"] = fresh["status"]
            if fresh["openDate"] != "TBA":
                rec["openDate"] = fresh["openDate"]
            if fresh["closeDate"] != "TBA":
                rec["closeDate"] = fresh["closeDate"]
            if fresh["priceHigh"] > 0:
                rec["priceLow"] = fresh["priceLow"]
                rec["priceHigh"] = fresh["priceHigh"]
            if fresh["sub"]["total"] > 0:
                rec.setdefault("sub", {"qib": 0, "nii": 0, "sNii": 0, "bNii": 0, "retail": 0, "total": 0})
                rec["sub"]["total"] = fresh["sub"]["total"]
            rec["lastSynced"] = now_ist
        else:
            # Auto-add brand-new Mainboard IPO with crash-proof schema
            fresh["lastSynced"] = now_ist
            by_key[key] = fresh

    return list(by_key.values())


def main():
    existing = load_existing()
    now_ist = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")

    try:
        fresh = fetch_nse_mainboard()
        if not fresh:
            print("No active Mainboard IPOs returned; keeping existing ipos.json.")
            return
        merged = merge_records(existing, fresh, now_ist)
        if not merged:
            print("Merged list empty; refusing to overwrite ipos.json.")
            return
        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2, ensure_ascii=False)
        print(f"Synced {len(merged)} Mainboard IPOs at {now_ist}")
    except Exception as e:
        print(f"Fetch skipped due to error (existing ipos.json preserved): {e}")


if __name__ == "__main__":
    main()import json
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
