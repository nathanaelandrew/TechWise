"""Live Philippine PC hardware price fetcher (Bermor Techzone, DynaQuest PC, DataBlitz)."""

from concurrent.futures import ThreadPoolExecutor
from html import unescape
import re
import time
from urllib.parse import quote_plus
import requests

_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
_CACHE: dict[str, tuple[float, dict | None]] = {}
_TTL_SECONDS = 6 * 3600  # Cache live prices for 6 hours

_BAD_WORDS = (
    "cable", "adapter", "bracket", "stand", "mount", "riser", "thermal paste",
    "mousepad", "bag", "sleeve", "laptop", "notebook", "desktop package",
    "system unit", "pre-built", "prebuilt", "voucher", "shipping", "pc build",
)


def _query_spec(key: str, name: str) -> tuple[str, list[str]]:
    """Returns (search_query, required_tokens) tailored for accurate store matching."""
    low = name.lower()
    if key == "CPU":
        q = name
        tokens = [w for w in low.split() if w not in ("amd", "intel", "core")]
        return q, tokens[:3]
    if key == "GPU":
        q = name.replace("NVIDIA ", "").replace("AMD Radeon ", "")
        tokens = [w for w in q.lower().split() if w not in ("8gb", "12gb", "16gb", "super", "ti") or w in low]
        # Keep core model tokens like ["rtx", "4060"] or ["rx", "7700", "xt"]
        core = [w for w in q.lower().split() if w in ("rtx", "rx", "4060", "4070", "4080", "6600", "7700", "super", "ti", "xt")]
        return q, core or q.lower().split()[:2]
    if key == "MOBO":
        q = name
        tokens = [w for w in low.split() if w not in ("wifi", "gaming", "ddr4")][:2]
        return q, tokens
    if key == "RAM":
        ddr = "ddr5" if "ddr5" in low else "ddr4"
        gb = "32gb" if "32gb" in low else "16gb"
        return f"{gb} {ddr}", [gb, ddr]
    if key == "SSD":
        cap = "2tb" if "2tb" in low else ("1tb" if "1tb" in low else "500gb")
        return f"{cap} nvme ssd", [cap, "nvme"]
    if key == "PSU":
        watt = next((w for w in low.split() if w.endswith("w")), "650w")
        return f"{watt} 80+ power supply", [watt]
    if key == "CASE":
        return name, low.split()[:2]
    if key == "MON":
        if "4k" in low:
            return '27" 4K IPS monitor', ["4k", "monitor"]
        if "1440p" in low:
            return '27" 1440p 165Hz IPS monitor', ["1440p"]
        if "180hz" in low or "165hz" in low:
            return '24" 1080p 180Hz IPS monitor', ["1080p"]
        return '24" 1080p 100Hz IPS monitor', ["100hz"]
    if key == "GEAR":
        if "wireless" in low:
            return "wireless mechanical keyboard", ["wireless", "keyboard"]
        if "mechanical" in low:
            return "mechanical gaming keyboard", ["mechanical", "keyboard"]
        return "keyboard mouse combo", ["keyboard", "mouse"]
    return name, low.split()[:2]


def _is_valid(title: str, price: float, key: str, tokens: list[str], baseline: int) -> bool:
    if price <= 0 or baseline <= 0:
        return False
    if not (baseline * 0.50 <= price <= baseline * 1.85):
        return False
    low = title.lower()
    if any(b in low for b in _BAD_WORDS):
        return False
    if key == "GPU" and any(x in low for x in ("motherboard", "ryzen", "core i", "power supply", "psu", "monitor")):
        return False
    if key == "CPU" and any(x in low for x in ("motherboard", "b550", "b650", "b760", "a520", "rtx ")):
        return False
    if key == "MOBO" and any(x in low for x in ("ryzen ", "core i", "rtx ")):
        return False
    return all(t in low for t in tokens)


def _check_bermor(q: str, key: str, tokens: list[str], baseline: int) -> dict | None:
    try:
        r = requests.get(
            f"https://bermorzone.com.ph/wp-json/wc/store/v1/products?search={quote_plus(q)}&per_page=6",
            headers=_HEADERS,
            timeout=2.5,
        )
        if not r.ok:
            return None
        matches = []
        for p in r.json():
            if not p.get("is_in_stock", True):
                continue
            title = unescape(p.get("name", ""))
            prices = p.get("prices", {})
            minor = int(prices.get("currency_minor_unit", 2))
            raw_price = float(prices.get("price", 0)) / (10 ** minor)
            if _is_valid(title, raw_price, key, tokens, baseline):
                matches.append({"store": "Bermor", "price": round(raw_price), "title": title, "url": p.get("permalink", "")})
        return min(matches, key=lambda m: m["price"]) if matches else None
    except Exception:
        return None


def _check_shopify(store: str, base_url: str, q: str, key: str, tokens: list[str], baseline: int) -> dict | None:
    try:
        r = requests.get(
            f"{base_url}/search/suggest.json?q={quote_plus(q)}&resources[type]=product&resources[limit]=6",
            headers=_HEADERS,
            timeout=2.5,
        )
        if not r.ok:
            return None
        products = r.json().get("resources", {}).get("results", {}).get("products", [])
        matches = []
        for p in products:
            if not p.get("available", True):
                continue
            title = unescape(p.get("title", ""))
            price = float(re.sub(r"[^\d.]", "", str(p.get("price", "0"))) or 0)
            url = p.get("url", "")
            full_url = f"{base_url}{url}" if url.startswith("/") else url
            if _is_valid(title, price, key, tokens, baseline):
                matches.append({"store": store, "price": round(price), "title": title, "url": full_url})
        return min(matches, key=lambda m: m["price"]) if matches else None
    except Exception:
        return None


def fetch_live_price(key: str, name: str, baseline: int) -> dict | None:
    """Queries Bermor, DynaQuest, and DataBlitz in parallel for the lowest verified in-stock price."""
    if baseline <= 0:
        return None
    cache_key = f"{key}:{name}"
    now = time.time()
    if cache_key in _CACHE:
        ts, cached = _CACHE[cache_key]
        if now - ts < _TTL_SECONDS:
            return cached

    q, tokens = _query_spec(key, name)
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [
            pool.submit(_check_bermor, q, key, tokens, baseline),
            pool.submit(_check_shopify, "DynaQuest", "https://dynaquestpc.com", q, key, tokens, baseline),
            pool.submit(_check_shopify, "DataBlitz", "https://ecommerce.datablitz.com.ph", q, key, tokens, baseline),
        ]
        hits = [res for f in futures if (res := f.result()) is not None]

    best = min(hits, key=lambda h: h["price"]) if hits else None
    _CACHE[cache_key] = (now, best)
    return best


def fetch_prices_for_parts(parts: list[tuple[str, str, str, int]]) -> dict[str, dict]:
    """Concurrently fetches live prices for a list of (key, name, why, baseline_price) parts."""
    results: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=9) as pool:
        future_map = {pool.submit(fetch_live_price, k, name, price): (k, name) for k, name, _, price in parts if price > 0}
        for fut, (k, name) in future_map.items():
            if hit := fut.result():
                results[f"{k}:{name}"] = hit
    return results

def search_any_products(query: str, limit: int = 5) -> list[dict]:
    """Searches Bermor, DynaQuest, and DataBlitz for any general product or brand query."""
    q = quote_plus(query)

    def _bermor() -> list[dict]:
        try:
            r = requests.get(
                f"https://bermorzone.com.ph/wp-json/wc/store/v1/products?search={q}&per_page={limit}",
                headers=_HEADERS,
                timeout=2.5,
            )
            if not r.ok:
                return []
            out = []
            for p in r.json():
                prices = p.get("prices", {})
                minor = int(prices.get("currency_minor_unit", 2))
                raw = float(prices.get("price", 0)) / (10 ** minor)
                if raw > 0:
                    out.append({"store": "Bermor", "title": unescape(p.get("name", "")),
                                "price": round(raw), "url": p.get("permalink", "")})
            return out
        except Exception:
            return []

    def _shopify(store: str, base: str) -> list[dict]:
        try:
            r = requests.get(
                f"{base}/search/suggest.json?q={q}&resources[type]=product&resources[limit]={limit}",
                headers=_HEADERS,
                timeout=2.5,
            )
            if not r.ok:
                return []
            prods = r.json().get("resources", {}).get("results", {}).get("products", [])
            out = []
            for p in prods:
                price = float(re.sub(r"[^\d.]", "", str(p.get("price", "0"))) or 0)
                url = p.get("url", "")
                if price > 0:
                    out.append({"store": store, "title": unescape(p.get("title", "")),
                                "price": round(price), "url": f"{base}{url}" if url.startswith("/") else url})
            return out
        except Exception:
            return []

    with ThreadPoolExecutor(max_workers=3) as pool:
        f1 = pool.submit(_bermor)
        f2 = pool.submit(_shopify, "DynaQuest", "https://dynaquestpc.com")
        f3 = pool.submit(_shopify, "DataBlitz", "https://ecommerce.datablitz.com.ph")
        combined = f1.result() + f2.result() + f3.result()

    return combined[: limit * 2]