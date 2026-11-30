"""Hybrid RAG engine: ChromaDB vector store + parallel cached PH Store / Tavily / DuckDuckGo search."""

from urllib.parse import quote_plus, urlparse
from concurrent.futures import ThreadPoolExecutor
import os
import time
import re

KNOWLEDGE_DOCS = [
    {
        "id": "ram_programming_vs_gaming",
        "text": ("For programming and CS coursework (IDEs like VS Code, IntelliJ, Docker, browser tabs), "
                 "RAM capacity (at least 16GB, ideally 32GB for Docker/VMs) and multi-core CPU speed matter far more "
                 "than a dedicated GPU. An integrated GPU is enough for coding unless doing 3D game dev or local AI training.")
    },
    {
        "id": "vram_explained",
        "text": ("VRAM (Video RAM) is dedicated memory on the graphics card used for textures, shadows, and frame buffers. "
                 "8GB VRAM is fine for 1080p gaming. 12GB VRAM is recommended for 1440p gaming and light 4K editing. "
                 "16GB+ VRAM is ideal for 4K gaming, heavy 4K timeline editing, and running local AI models.")
    },
    {
        "id": "ddr4_vs_ddr5",
        "text": ("DDR4 and DDR5 are NOT physically interchangeable—their slot notches differ. "
                 "AM4 motherboards only use DDR4. AM5 motherboards only use DDR5. Intel LGA1700 boards come in either "
                 "DDR4 or DDR5 versions depending on the specific motherboard model. Dual-channel (2 sticks, e.g., 2x8GB) "
                 "is noticeably faster than 1 single stick.")
    },
    {
        "id": "psu_headroom",
        "text": ("Power Supply Unit (PSU) wattage should exceed total system TDP (CPU + GPU + ~100W for drives/fans) "
                 "by at least 25% to 35% headroom. This keeps the PSU cool, quiet, efficient (peak efficiency at ~50-60% load), "
                 "and safe for sudden GPU power spikes. Never open a PSU casing—capacitors hold lethal high voltage.")
    },
    {
        "id": "bottleneck_basics",
        "text": ("A hardware bottleneck happens when one component limits the full potential of another. "
                 "Pairing a modern high-end GPU (like RTX 4070) with an old 4-core CPU (like Core i3-9100) causes a CPU bottleneck: "
                 "stuttering and low GPU utilization, especially at 1080p. Raising resolution to 1440p shifts load back to the GPU.")
    },
    {
        "id": "ips_vs_oled",
        "text": ("IPS monitors offer great color accuracy, wide viewing angles, and zero burn-in risk at budget prices. "
                 "OLED panels deliver true infinite blacks, instant pixel response, and vivid HDR, but cost more and carry "
                 "minor burn-in risk on static elements over years.")
    },
    {
        "id": "video_editing_workstation",
        "text": ("For 4K video editing: Apple MacBook Pro (M-series) excels in battery efficiency, ProRes hardware encoders, "
                 "and color-accurate displays on the go. Windows RTX workstations excel in CUDA-accelerated effects in Premiere Pro/"
                 "DaVinci Resolve, upgradable RAM/SSD, and gaming capability.")
    },
    {
        "id": "laptop_buying_ph",
        "text": ("When recommending budget laptops for students in the Philippines (₱25,000–₱45,000): look for at least "
                 "Ryzen 5 / Core i5 (12th gen+ or Ryzen 5000/7000+), 16GB RAM (or 8GB with an empty upgradable SO-DIMM slot), "
                 "512GB NVMe SSD, and an IPS FHD display. Avoid 4GB RAM or eMMC storage laptops.")
    },
    {
        "id": "gaming_phones_ultra",
        "text": ("For demanding mobile games at Ultra/Max graphics (Genshin Impact, CODM, Mobile Legends): "
                 "prioritize a flagship-grade chipset (Snapdragon 8 Gen 2 / 8 Gen 3 / 8s Gen 3 or MediaTek Dimensity 8300-Ultra / 9300), "
                 "12GB+ RAM, UFS 3.1 or UFS 4.0 storage, a 120Hz AMOLED display, and strong vapor chamber cooling. "
                 "Value gaming phones in the Philippines include POCO X6 Pro, POCO F6 / F6 Pro, iQOO Neo series, and ROG Phone.")
    },
    {
        "id": "gaming_peripherals_ph",
        "text": ("When choosing budget wireless gaming mice and mechanical keyboards in the Philippines (e.g. Attack Shark, "
                 "VXE/ATK, Aula, Royal Kludge, Logitech): look for PAW3395 or PAW3311 optical sensors, lightweight shells (~50–65g), "
                 "tri-mode connectivity (2.4GHz dongle + Bluetooth + wired), and hot-swappable mechanical switches.")
    },
]

_collection = None
_SEARCH_CACHE: dict[str, tuple[float, str]] = {}
_SEARCH_TTL = 1800  # 30 minutes


def _get_collection():
    global _collection
    if _collection is None:
        import chromadb
        client = chromadb.PersistentClient(path="./chroma_db")
        _collection = client.get_or_create_collection(name="techwise_guides")
        if _collection.count() != len(KNOWLEDGE_DOCS):
            _collection.upsert(
                ids=[d["id"] for d in KNOWLEDGE_DOCS],
                documents=[d["text"] for d in KNOWLEDGE_DOCS],
            )
    return _collection


def query_rag(query: str, n_results: int = 3) -> str:
    """Retrieves relevant hardware knowledge chunks from ChromaDB."""
    try:
        col = _get_collection()
        res = col.query(query_texts=[query], n_results=n_results)
        docs = res.get("documents", [[]])[0]
        return "\n\n".join(f"- {d}" for d in docs) if docs else "No relevant guide found."
    except Exception as e:
        return f"RAG lookup unavailable: {e}"


def live_web_search_with_sources(query: str, tavily_api_key: str | None = None) -> tuple[str, list[dict]]:
    """Runs PH store lookup and Tavily/DuckDuckGo in parallel, filtering out unrelated web links."""
    api_key = tavily_api_key or os.getenv("TAVILY_API_KEY")
    q_words = [
        w for w in re.findall(r"[a-z0-9]{3,}", query.lower())
        if w not in ("the", "and", "for", "with", "best", "price", "philippines", "specs", "what", "which", "buy")
    ]

    def _ph_stores() -> tuple[str | None, list[dict]]:
        try:
            import price_fetcher as pf
            hits = pf.search_any_products(query, limit=4)
            if hits:
                lines = [f"- {h['title']} — ₱{h['price']:,} ({h['store']})" for h in hits]
                srcs = []
                for h in hits[:5]:
                    q = quote_plus(h["title"][:60])
                    srcs.append({
                        "key": "SHOP",
                        "name": h["title"][:50] + ("…" if len(h["title"]) > 50 else ""),
                        "live_store": h["store"],
                        "stores": {h["store"]: h},
                        "bermor": f"https://bermorzone.com.ph/?s={q}&post_type=product",
                        "dynaquest": f"https://dynaquestpc.com/search?type=product&q={q}",
                        "datablitz": f"https://ecommerce.datablitz.com.ph/search?type=product&q={q}",
                    })
                return "**Live PH Store Listings:**\n" + "\n".join(lines), srcs
        except Exception:
            pass
        return None, []

    def _is_relevant(title: str, body: str, url: str) -> bool:
        low_url = url.lower()
        if any(bad in low_url for bad in ("support.microsoft.com", "microsoft.com/en", "login", "signin")):
            return False
        if not q_words:
            return True
        hay = f"{title} {body}".lower()
        return any(w in hay for w in q_words)

    def _web_search() -> tuple[str | None, list[dict]]:
        raw_results = []
        if api_key:
            try:
                from tavily import TavilyClient
                client = TavilyClient(api_key=api_key)
                resp = client.search(query=query, max_results=5, search_depth="basic")
                raw_results = [
                    {"title": r.get("title", "Source"), "url": r.get("url", ""), "body": r.get("content", "")}
                    for r in resp.get("results", [])
                    if r.get("url") and _is_relevant(r.get("title", ""), r.get("content", ""), r.get("url", ""))
                ]
            except Exception:
                pass
        if not raw_results:
            try:
                from duckduckgo_search import DDGS
                with DDGS(timeout=4) as ddgs:
                    raw_results = [
                        {"title": r.get("title", "Source"), "url": r.get("href", ""), "body": r.get("body", "")}
                        for r in ddgs.text(query, max_results=5)
                        if r.get("href") and _is_relevant(r.get("title", ""), r.get("body", ""), r.get("href", ""))
                    ]
            except Exception:
                pass
        if raw_results:
            lines = [f"- {r['title']} ({urlparse(r['url']).netloc}): {r['body'][:240]}" for r in raw_results]
            srcs = [
                {
                    "key": "WEB",
                    "name": r["title"][:50] + ("…" if len(r["title"]) > 50 else ""),
                    "direct_url": r["url"],
                    "direct_label": urlparse(r["url"]).netloc.removeprefix("www."),
                }
                for r in raw_results[:4]
            ]
            return "**Web Results:**\n" + "\n".join(lines), srcs
        return None, []

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_store = pool.submit(_ph_stores)
        f_web = pool.submit(_web_search)
        store_txt, store_srcs = f_store.result()
        web_txt, web_srcs = f_web.result()

    sections = [s for s in (store_txt, web_txt) if s]
    combined_srcs = store_srcs if len(store_srcs) >= 2 else (store_srcs + web_srcs)
    out = "\n\n".join(sections) if sections else "No live search results found. Clarify that prices are estimates and may vary by store."
    return out, combined_srcs


def live_web_search(query: str, tavily_api_key: str | None = None) -> str:
    txt, _ = live_web_search_with_sources(query, tavily_api_key=tavily_api_key)
    return txt