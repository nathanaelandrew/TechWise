"""Deterministic PC hardware catalog, compatibility checker, and budget optimizer (with optional peripherals)."""

from itertools import product
from urllib.parse import quote_plus
import price_fetcher as pf

CPUS = [
    {"name": "AMD Ryzen 5 5600G", "socket": "AM4", "tdp": 65, "igpu": True, "game": 55, "prod": 62, "price": 6200,
     "why": "6 cores with built-in graphics — ideal for tight budgets without a separate GPU"},
    {"name": "AMD Ryzen 5 5600", "socket": "AM4", "tdp": 65, "igpu": False, "game": 76, "prod": 70, "price": 6500,
     "why": "6 cores — best value for 1080p gaming, coding, and multitasking"},
    {"name": "Intel Core i5-12400F", "socket": "LGA1700", "tdp": 65, "igpu": False, "game": 78, "prod": 74, "price": 6800,
     "why": "6 performance cores — strong single-core speed for gaming and IDEs"},
    {"name": "AMD Ryzen 5 7500F", "socket": "AM5", "tdp": 65, "igpu": False, "game": 88, "prod": 82, "price": 9800,
     "why": "Modern AM5 DDR5 platform with long-term upgrade support"},
    {"name": "AMD Ryzen 5 7600", "socket": "AM5", "tdp": 65, "igpu": True, "game": 89, "prod": 83, "price": 11500,
     "why": "Fast AM5 processor with integrated graphics backup"},
    {"name": "Intel Core i5-14600K", "socket": "LGA1700", "tdp": 125, "igpu": True, "game": 94, "prod": 95, "price": 17500,
     "why": "14 cores — powerhouse for heavy video editing, rendering, and gaming"},
    {"name": "AMD Ryzen 7 7800X3D", "socket": "AM5", "tdp": 120, "igpu": True, "game": 100, "prod": 88, "price": 23500,
     "why": "3D V-Cache gaming king — unmatched frame rates at high refresh"},
]

GPUS = [
    {"name": "Integrated Graphics (iGPU)", "tdp": 0, "length_mm": 0, "game": 25, "edit": 20, "vram": 0, "price": 0,
     "why": "Uses the CPU's built-in graphics — handles schoolwork, coding, and light esports"},
    {"name": "AMD Radeon RX 6600 8GB", "tdp": 132, "length_mm": 200, "game": 68, "edit": 55, "vram": 8, "price": 12500,
     "why": "Best budget dedicated GPU for smooth 1080p gaming"},
    {"name": "NVIDIA RTX 4060 8GB", "tdp": 115, "length_mm": 240, "game": 78, "edit": 75, "vram": 8, "price": 18500,
     "why": "High settings at 1080p with DLSS 3 and very low power draw"},
    {"name": "AMD Radeon RX 7700 XT 12GB", "tdp": 245, "length_mm": 280, "game": 88, "edit": 72, "vram": 12, "price": 26500,
     "why": "12GB VRAM sweet spot for crisp 1440p gaming"},
    {"name": "NVIDIA RTX 4070 Super 12GB", "tdp": 220, "length_mm": 260, "game": 93, "edit": 92, "vram": 12, "price": 37500,
     "why": "Excellent 1440p gaming and CUDA acceleration for 4K video editing"},
    {"name": "NVIDIA RTX 4070 Ti Super 16GB", "tdp": 285, "length_mm": 305, "game": 97, "edit": 97, "vram": 16, "price": 51000,
     "why": "16GB VRAM handles heavy 4K editing, AI workloads, and 4K gaming"},
    {"name": "NVIDIA RTX 4080 Super 16GB", "tdp": 320, "length_mm": 320, "game": 100, "edit": 100, "vram": 16, "price": 64000,
     "why": "Flagship 4K gaming and professional workstation performance"},
]

MOBOS = [
    {"name": "MSI A520M-A PRO", "socket": "AM4", "chipset": "A520", "ram_type": "DDR4", "form_factor": "mATX", "price": 3300,
     "why": "Reliable entry-level AM4 board for budget builds"},
    {"name": "MSI B550M PRO-VDH WIFI", "socket": "AM4", "chipset": "B550", "ram_type": "DDR4", "form_factor": "mATX", "price": 5400,
     "why": "AM4 board with built-in Wi-Fi, PCIe 4.0, and 4 RAM slots"},
    {"name": "Gigabyte B760M DS3H DDR4", "socket": "LGA1700", "chipset": "B760", "ram_type": "DDR4", "form_factor": "mATX", "price": 6200,
     "why": "Solid LGA1700 board with 4 DDR4 slots and dual M.2"},
    {"name": "MSI B650M GAMING WIFI", "socket": "AM5", "chipset": "B650", "ram_type": "DDR5", "form_factor": "mATX", "price": 7800,
     "why": "AM5 DDR5 motherboard with Wi-Fi and future Ryzen support"},
    {"name": "ASUS TUF GAMING B650-PLUS WIFI", "socket": "AM5", "chipset": "B650", "ram_type": "DDR5", "form_factor": "ATX", "price": 12500,
     "why": "Full-size ATX AM5 board with heavy VRMs for high-end CPUs"},
]

RAMS = [
    {"name": "16GB (2x8GB) DDR4-3200", "ram_type": "DDR4", "gb": 16, "price": 2200,
     "why": "Dual-channel memory; plenty for gaming and programming"},
    {"name": "32GB (2x16GB) DDR4-3200", "ram_type": "DDR4", "gb": 32, "price": 4000,
     "why": "Ideal for heavy multitasking, Docker, and video editing"},
    {"name": "16GB (2x8GB) DDR5-5200", "ram_type": "DDR5", "gb": 16, "price": 3500,
     "why": "High-bandwidth DDR5 memory for AM5 platforms"},
    {"name": "32GB (2x16GB) DDR5-6000", "ram_type": "DDR5", "gb": 32, "price": 6500,
     "why": "Sweet spot DDR5 speed and capacity for modern gaming & creative work"},
]

SSDS = [
    {"name": "500GB NVMe PCIe Gen 3", "gb": 500, "price": 2100,
     "why": "Fast OS boot and essential app storage on a tight budget"},
    {"name": "1TB NVMe PCIe Gen 4", "gb": 1000, "price": 3500,
     "why": "Fast boot and load times with ample space for games and projects"},
    {"name": "2TB NVMe PCIe Gen 4", "gb": 2000, "price": 7200,
     "why": "Large high-speed storage for 4K video footage and big game libraries"},
]

PSUS = [
    {"name": "550W 80+ Bronze", "wattage": 550, "price": 2400,
     "why": "Reliable power for entry-level and mid-range builds"},
    {"name": "650W 80+ Bronze", "wattage": 650, "price": 3000,
     "why": "Safe wattage headroom now and for future mid-range upgrades"},
    {"name": "750W 80+ Gold", "wattage": 750, "price": 5200,
     "why": "High-efficiency power supply for upper mid-range GPUs"},
    {"name": "850W 80+ Gold", "wattage": 850, "price": 6800,
     "why": "Heavy-duty wattage headroom for flagship GPUs and workstations"},
]

CASES = [
    {"name": "Tecware Nexus Air M2", "forms": ["mATX"], "max_gpu_mm": 300, "price": 1600,
     "why": "Compact mesh-front case for good airflow on a budget"},
    {"name": "Montech Air 100 Lite", "forms": ["mATX"], "max_gpu_mm": 330, "price": 2300,
     "why": "Spacious mATX mesh case with room for longer GPUs"},
    {"name": "Montech Air 903 Base", "forms": ["ATX", "mATX"], "max_gpu_mm": 400, "price": 3800,
     "why": "High-airflow ATX tower that fits even massive flagship GPUs"},
]

MONITORS = [
    {"name": '24" 1080p 100Hz IPS Monitor', "res": "1080p", "score": 55, "price": 4500,
     "why": "Crisp budget IPS display for schoolwork, coding, and casual gaming"},
    {"name": '24" 1080p 180Hz IPS Gaming Monitor', "res": "1080p", "score": 78, "price": 7200,
     "why": "Fast high-refresh IPS panel for smooth esports and gaming"},
    {"name": '27" 1440p 165Hz IPS Monitor', "res": "1440p", "score": 90, "price": 13500,
     "why": "Sharp QHD workspace great for 1440p gaming, coding, and editing"},
    {"name": '27" 4K IPS Monitor', "res": "4K", "score": 100, "price": 21000,
     "why": "Ultra-sharp 4K display for creative work and high-res gaming"},
]

PERIPHS = [
    {"name": "Wired Keyboard & Mouse Combo", "score": 45, "price": 1000,
     "why": "Simple, reliable peripherals for everyday schoolwork and coding"},
    {"name": "Mechanical Keyboard + Gaming Mouse + Headset", "score": 78, "price": 3200,
     "why": "Tactile mechanical feel, accurate gaming sensor, and clear mic"},
    {"name": "Wireless Mechanical KB + Pro Mouse + Headset", "score": 95, "price": 6500,
     "why": "Clean wireless desk setup with low-latency peripherals"},
]


def is_compatible(cpu, gpu, mobo, ram, psu, case) -> tuple[bool, list[str]]:
    """Deterministic compatibility rule engine."""
    reasons = []
    if cpu["socket"] != mobo["socket"]:
        return False, [f"CPU socket ({cpu['socket']}) does not match motherboard ({mobo['socket']})."]
    if ram["ram_type"] != mobo["ram_type"]:
        return False, [f"RAM type ({ram['ram_type']}) does not match motherboard ({mobo['ram_type']})."]
    if mobo["form_factor"] not in case["forms"]:
        return False, [f"Motherboard ({mobo['form_factor']}) does not fit in {case['name']}."]
    if gpu["length_mm"] > case["max_gpu_mm"]:
        return False, [f"GPU length ({gpu['length_mm']}mm) exceeds case clearance ({case['max_gpu_mm']}mm)."]
    if gpu["price"] == 0 and not cpu["igpu"]:
        return False, [f"{cpu['name']} has no integrated graphics; a dedicated GPU is required."]

    est_draw = cpu["tdp"] + gpu["tdp"] + 100
    if psu["wattage"] < est_draw * 1.25:
        return False, [f"{psu['wattage']}W PSU is too small for ~{est_draw}W system load (needs 25% headroom)."]

    reasons.append(f"{cpu['socket']} socket ↔ {mobo['chipset']} chipset")
    reasons.append(f"{ram['ram_type']} RAM ↔ {mobo['ram_type']} motherboard")
    reasons.append(f"{mobo['form_factor']} board & {gpu['length_mm']}mm GPU fit case")
    reasons.append(f"{psu['wattage']}W covers est. ~{est_draw}W draw")
    return True, reasons

def _part_sources(key: str, name: str, live: dict | None = None) -> dict:
    """Generates verified PH retailer lookup links (plus exact live store match if found)."""
    clean = name.replace('"', "").replace("(2x8GB)", "").replace("(2x16GB)", "").replace("(iGPU)", "").strip()
    if key == "PSU":
        clean = f"{clean} PSU"
    elif key == "SSD":
        clean = f"{clean} SSD"
    q = quote_plus(clean)
    src = {
        "key": key,
        "name": name,
        "bermor": f"https://bermorzone.com.ph/?s={q}&post_type=product",
        "dynaquest": f"https://dynaquestpc.com/search?type=product&q={q}",
        "datablitz": f"https://ecommerce.datablitz.com.ph/search?type=product&q={q}",
    }
    if live:
        src["live_store"] = live["store"]
        src["live_price"] = live["price"]
        src["live_url"] = live["url"]
        src["live_title"] = live["title"]
        src["stores"] = live.get("stores", {})
    return src


def _apply_live_prices_to_catalog(live_map: dict[str, dict]) -> None:
    """Updates in-memory catalog prices so rebalancing respects real store prices."""
    buckets = {"CPU": CPUS, "GPU": GPUS, "MOBO": MOBOS, "RAM": RAMS, "SSD": SSDS,
               "PSU": PSUS, "CASE": CASES, "MON": MONITORS, "GEAR": PERIPHS}
    for key, items in buckets.items():
        for item in items:
            if hit := live_map.get(f"{key}:{item['name']}"):
                item["price"] = hit["price"]


def optimize_build(
    budget_php: int,
    use_case: str = "Gaming",
    resolution: str = "1080p",
    include_peripherals: bool = False,
    _rebalance: bool = True,
) -> dict:
    """Finds the highest-performing, 100% compatible PC build synced with live PH store prices."""
    budget_php = max(int(budget_php or 40000), 18000)
    use = use_case.lower()
    is_gaming = any(k in use for k in ("gam", "esport", "fps"))
    is_editing = any(k in use for k in ("edit", "render", "creative", "3d"))
    is_coding = any(k in use for k in ("program", "cod", "dev", "android", "studio", "school", "office", "student"))

    pc_budget_cap = budget_php - 5500 if include_peripherals else budget_php
    valid_pcs = []

    for cpu, gpu, mobo, ram, ssd, psu, case in product(CPUS, GPUS, MOBOS, RAMS, SSDS, PSUS, CASES):
        pc_total = cpu["price"] + gpu["price"] + mobo["price"] + ram["price"] + ssd["price"] + psu["price"] + case["price"]
        if pc_total > pc_budget_cap:
            continue

        if pc_budget_cap >= 32000 and gpu["price"] == 0 and (is_gaming or not is_coding):
            continue

        if gpu["price"] > 0 and abs(cpu["game"] - gpu["game"]) > 30:
            continue

        ok, compat_list = is_compatible(cpu, gpu, mobo, ram, psu, case)
        if not ok:
            continue

        if is_gaming and is_coding:
            pc_score = gpu["game"] * 0.45 + cpu["prod"] * 0.35 + (ram["gb"] / 32 * 100) * 0.20
        elif is_editing:
            pc_score = gpu["edit"] * 0.45 + cpu["prod"] * 0.40 + (ram["gb"] / 32 * 100) * 0.15
            if "NVIDIA" in gpu["name"]:
                pc_score += 6
        elif is_coding:
            pc_score = cpu["prod"] * 0.45 + (ram["gb"] / 32 * 100) * 0.25 + gpu["game"] * 0.20 + (ssd["gb"] / 2000 * 100) * 0.10
        else:
            pc_score = gpu["game"] * 0.55 + cpu["game"] * 0.30 + (ram["gb"] / 32 * 100) * 0.10 + (ssd["gb"] / 2000 * 100) * 0.05
            if resolution == "1440p" and gpu["vram"] < 12 and pc_budget_cap >= 55000:
                pc_score -= 10
            if resolution == "4K" and gpu["vram"] < 16 and pc_budget_cap >= 85000:
                pc_score -= 12

        valid_pcs.append((pc_score, pc_total, cpu, gpu, mobo, ram, ssd, psu, case, compat_list))

    if not valid_pcs:
        min_budget = 24000 if include_peripherals else 22000
        return optimize_build(min_budget, use_case, resolution, include_peripherals=include_peripherals, _rebalance=False)

    chosen_mon = None
    chosen_periph = None

    if include_peripherals:
        best_score = -1.0
        best_pick = None
        for pc_score, pc_total, cpu, gpu, mobo, ram, ssd, psu, case, compat_list in valid_pcs:
            for mon, periph in product(MONITORS, PERIPHS):
                total = pc_total + mon["price"] + periph["price"]
                if total > budget_php:
                    continue
                res_bonus = 6.0 if mon["res"] == resolution else -4.0
                comb_score = pc_score * 0.75 + mon["score"] * 0.15 + periph["score"] * 0.10 + res_bonus + (total / budget_php) * 3.0
                if comb_score > best_score:
                    best_score = comb_score
                    best_pick = (cpu, gpu, mobo, ram, ssd, psu, case, total, compat_list, mon, periph)

        if best_pick is None:
            return optimize_build(24000, use_case, resolution, include_peripherals=True, _rebalance=False)
        cpu, gpu, mobo, ram, ssd, psu, case, total, best_compat, chosen_mon, chosen_periph = best_pick
    else:
        best_pc = max(valid_pcs, key=lambda x: x[0] + (x[1] / budget_php) * 3.0)
        _, total, cpu, gpu, mobo, ram, ssd, psu, case, best_compat = best_pc

    parts = [
        ("CPU", cpu["name"], cpu["why"], cpu["price"]),
        ("GPU", gpu["name"], gpu["why"], gpu["price"]),
        ("MOBO", mobo["name"], mobo["why"], mobo["price"]),
        ("RAM", ram["name"], ram["why"], ram["price"]),
        ("SSD", ssd["name"], ssd["why"], ssd["price"]),
        ("PSU", psu["name"], psu["why"], psu["price"]),
        ("CASE", case["name"], case["why"], case["price"]),
    ]
    if chosen_mon and chosen_periph:
        parts.append(("MON", chosen_mon["name"], chosen_mon["why"], chosen_mon["price"]))
        parts.append(("GEAR", chosen_periph["name"], chosen_periph["why"], chosen_periph["price"]))

    # Fetch live PH prices for selected parts & rebalance once if live prices push over budget
    live_map = pf.fetch_prices_for_parts(parts)
    if live_map:
        _apply_live_prices_to_catalog(live_map)
        parts = [
            (k, p, w, live_map[f"{k}:{p}"]["price"] if f"{k}:{p}" in live_map else c)
            for k, p, w, c in parts
        ]
        total = sum(p[3] for p in parts)
        if _rebalance and total > budget_php * 1.02:
            return optimize_build(budget_php, use_case, resolution, include_peripherals=include_peripherals, _rebalance=False)

    est_draw = cpu["tdp"] + gpu["tdp"] + 100
    headroom = round((1 - est_draw / psu["wattage"]) * 100)
    pct_used = round(total / budget_php * 100)

    upgrades = []
    if ram["gb"] < 32:
        upgrades.append(f"Upgrade {ram['ram_type']} RAM to 32GB later")
    if gpu["price"] == 0:
        upgrades.append("Add a dedicated GPU like RX 6600 or RTX 4060 later")
    elif headroom >= 30:
        upgrades.append(f"{psu['wattage']}W PSU gives headroom for a stronger GPU later")
    if cpu["socket"] == "AM5":
        upgrades.append("AM5 socket supports next-gen Ryzen CPUs")
    elif cpu["socket"] == "AM4" and "5600" in cpu["name"]:
        upgrades.append("Drop-in upgrade to Ryzen 7 5700X3D later")
    if ssd["gb"] < 1000:
        upgrades.append("Add a 1TB NVMe SSD as your library grows")

    set_label = "full setup (with monitor & peripherals)" if include_peripherals else "PC build"
    live_count = len(live_map)
    price_note = f" ({live_count} parts synced with live store prices)" if live_count else ""

    return {
        "title": f"₱{budget_php // 1000}K {use_case.lower()} {'full set' if include_peripherals else 'PC'}",
        "intro": (f"Here is a verified, 100% compatible **₱{total:,}** {set_label} tailored for **{use_case}** "
                  f"at **{resolution}**{price_note}."),
        "parts": parts,
        "stats": [
            ("Target", f"{resolution} · {use_case.split()[0]}"),
            ("Est. power draw", f"~{est_draw}W"),
            ("PSU headroom", f"~{headroom}%"),
            ("Budget used", f"{pct_used}% of ₱{budget_php // 1000}K"),
        ],
        "compat": best_compat,
        "upgrades": upgrades[:3],
        "sources": [_part_sources(k, p, live_map.get(f"{k}:{p}")) for k, p, _, _ in parts],
    }


def check_custom_parts(cpu_query: str = "", gpu_query: str = "", ram_type: str = "", psu_wattage: int = 0) -> str:
    """Checks compatibility & bottlenecks for user-provided existing or planned hardware."""
    notes = []
    cpu_match = next((c for c in CPUS if cpu_query and cpu_query.lower() in c["name"].lower()), None)
    gpu_match = next((g for g in GPUS if gpu_query and gpu_query.lower() in g["name"].lower()), None)

    if cpu_match:
        notes.append(f"- Matched CPU: **{cpu_match['name']}** (Socket: `{cpu_match['socket']}`, TDP: {cpu_match['tdp']}W)")
    if gpu_match:
        notes.append(f"- Matched GPU: **{gpu_match['name']}** (TDP: {gpu_match['tdp']}W, Length: {gpu_match['length_mm']}mm)")

    if cpu_match and gpu_match and gpu_match["price"] > 0:
        diff = gpu_match["game"] - cpu_match["game"]
        if diff > 25:
            notes.append(f"- **CPU Bottleneck Warning:** {gpu_match['name']} is much stronger than {cpu_match['name']}. At 1080p, the CPU will limit FPS.")
        elif diff < -25:
            notes.append(f"- **GPU Bottleneck Note:** {cpu_match['name']} can handle a much faster GPU than {gpu_match['name']}.")
        else:
            notes.append("- **Balance:** Good CPU-to-GPU pairing with minimal bottleneck.")

    if psu_wattage > 0 and (cpu_match or gpu_match):
        tdp_sum = (cpu_match["tdp"] if cpu_match else 65) + (gpu_match["tdp"] if gpu_match else 150) + 100
        req = int(tdp_sum * 1.25)
        if psu_wattage < req:
            notes.append(f"- **PSU Warning:** {psu_wattage}W is below the safe recommended **{req}W** (includes 25% headroom).")
        else:
            notes.append(f"- **PSU Check:** {psu_wattage}W is sufficient (recommended minimum: {req}W).")

    if not notes:
        return "Specific part was not found in the local quick-check catalog; analyze carefully using general hardware rules."
    return "\n".join(notes)