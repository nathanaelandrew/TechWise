import html as html_lib
import re
import uuid
import streamlit as st
import techwise_ui as ui
import chat_db as db
from techwise_backend import get_techwise_reply

st.set_page_config(page_title="TechWise", page_icon="🖥️", layout="wide",
                   initial_sidebar_state="expanded")
st.markdown(ui.CSS, unsafe_allow_html=True)


def html(s: str) -> None:
    """Render raw HTML. Lines are left-stripped so Markdown never turns them into code blocks."""
    st.markdown("\n".join(line.strip() for line in s.strip().splitlines()), unsafe_allow_html=True)


# data (used for the landing page preview card)
SAMPLE_BUILD = {
    "title": "₱40K student gaming PC",
    "intro": ("₱40,000 is a great sweet spot for a student rig. This build handles schoolwork, "
              "programming and 1080p gaming without a major bottleneck between the CPU and GPU."),
    "parts": [
        ("CPU", "AMD Ryzen 5 5600", "6 cores — smooth for games, coding and multitasking", 6500),
        ("GPU", "NVIDIA RTX 4060 8GB", "High settings at 1080p, efficient on power", 18500),
        ("MOBO", "MSI B550M PRO-VDH WIFI", "AM4 board with built-in Wi-Fi, room to upgrade", 5200),
        ("RAM", "16GB (2×8GB) DDR4-3200", "Dual-channel; plenty for IDEs plus a game", 2300),
        ("SSD", "1TB NVMe PCIe Gen 4", "Fast boot and load times, space for games", 3400),
        ("PSU", "650W 80+ Bronze", "Safe headroom now and for a future GPU", 2900),
        ("CASE", "Tecware Nexus Air M", "Mesh front for good airflow on a budget", 1200),
    ],
    "stats": [("Target", "1080p · High"), ("Est. power draw", "~350W"),
              ("PSU headroom", "~46%"), ("Budget used", "100% of ₱40K")],
    "compat": ["AM4 socket ↔ B550 chipset", "DDR4 RAM ↔ B550 board",
               "Micro-ATX board fits the case", "650W covers est. ~350W draw"],
    "upgrades": ["Add 2×8GB later for 32GB", "Drop-in AM4 CPU upgrade", "PSU has room for a bigger GPU"],
}

DECODER = {
    "CPU": ("Processor", "The “brain” of your computer. It follows instructions and runs your apps — more cores means it can juggle more tasks at once."),
    "GPU": ("Graphics card", "The artist that draws every frame you see. It matters most for games and video editing."),
    "RAM": ("Memory", "Your desk space. More RAM lets you keep more programs open without things slowing down."),
    "SSD": ("Storage", "A very fast filing cabinet. It decides how quickly the PC boots and games load."),
    "PSU": ("Power supply", "Feeds power to every part. Extra wattage “headroom” keeps it cool, quiet and upgrade-ready."),
    "MOBO": ("Motherboard", "The city streets connecting every part. It decides which CPU and RAM types fit."),
    "VRAM": ("Video memory", "The graphics card’s own workspace — like a painter’s palette. More of it holds sharper textures."),
    "TDP": ("Thermal design power", "Roughly how much heat a chip makes under load — a hint for how big a cooler and PSU you need."),
}

CATEGORIES = [("Gaming", ":material/sports_esports:"), ("Programming", ":material/code:"),
              ("Video editing", ":material/movie:"), ("Office work", ":material/work:"),
              ("Phones & tablets", ":material/smartphone:")]

CATEGORY_PROMPTS = {
    "Gaming": "I'm looking for a Gaming PC or laptop setup. What are the best sweet-spot budgets right now in the Philippines?",
    "Programming": "I need a laptop or PC for programming and schoolwork. What specs should I prioritize, and what do you recommend?",
    "Video editing": "I need a setup for video editing and creative work. What specs matter most, and what are good options by budget?",
    "Office work": "I'm looking for a reliable, affordable computer for office work and productivity. What are my best choices?",
    "Phones & tablets": "I want to buy a smartphone or tablet. What are the best value picks in the Philippines across different budgets?",
}

QUICK_STARTS = ["Gaming PC under ₱40K", "Laptop for coding", "Best GPU for my budget", "Upgrade my PC"]


# state
ss = st.session_state
if "user_id" not in ss:
    uid = st.query_params.get("uid") or st.context.cookies.get("tw_uid")
    if not uid or not re.match(r"^[a-f0-9]{12}$", str(uid)):
        uid = uuid.uuid4().hex[:12]
    st.query_params["uid"] = uid
    ss.user_id = uid

if "page" not in ss:
    cid = st.query_params.get("chat")
    if cid and (saved_msgs := db.get_messages(str(cid), ss.user_id)):
        ss.page = "chat"
        ss.chat_id = str(cid)
        ss.messages = saved_msgs
    else:
        st.query_params.pop("chat", None)
        ss.page = "landing"
        ss.chat_id = None
        ss.messages = []

ss.setdefault("decoder_term", "GPU")
ss.setdefault("category", None)
ss.setdefault("slot_idx", 0)


def _flip_slot() -> None:
    ss.slot_idx = 1 - ss.get("slot_idx", 0)


def go_chat(first_prompt: str | None = None) -> None:
    ss.page = "chat"
    if first_prompt:
        ss.chat_id = None
        ss.messages = []
        ss.category = None
        st.query_params.pop("chat", None)
        _flip_slot()
        ss.pending_prompt = first_prompt


def new_chat() -> None:
    ss.chat_id = None
    ss.messages = []
    ss.category = None
    st.query_params.pop("chat", None)
    _flip_slot()
    ss.page = "chat"


def _retry_last() -> None:
    if len(ss.messages) >= 2:
        ss.messages.pop()
        last_user = ss.messages.pop()
        if ss.chat_id:
            db.pop_last_two_messages(ss.chat_id)
        _flip_slot()
        ss.pending_prompt = last_user["content"]
        ss.retrying = True


# render: sources & build card
def render_sources(sources: list[dict]) -> None:
    if not sources:
        return
    src_rows = []
    for s in sources:
        if s.get("direct_url"):
            pills = (
                f'<a href="{s["direct_url"]}" target="_blank" rel="noopener noreferrer" '
                f'style="font-size:11px;color:#EDEDEF;text-decoration:none;background:#1E1E23;'
                f'border:1px solid rgba(255,255,255,.18);padding:3px 8px;border-radius:6px">'
                f'{html_lib.escape(s.get("direct_label", "Open source"))} ↗</a>'
            )
        else:
            stores_map = s.get("stores", {})
            store_pills = []
            for store_name, fallback_key in (("Bermor", "bermor"), ("DynaQuest", "dynaquest"), ("DataBlitz", "datablitz")):
                hit = stores_map.get(store_name)
                if hit:
                    is_best = store_name == s.get("live_store")
                    pill_style = (
                        f"font-size:11px;color:#09090B;font-weight:600;text-decoration:none;"
                        f"background:{ui.ACCENT};padding:3px 8px;border-radius:6px"
                        if is_best else
                        "font-size:11px;color:#EDEDEF;text-decoration:none;background:#1E1E23;"
                        "border:1px solid rgba(255,255,255,.18);padding:3px 8px;border-radius:6px"
                    )
                    store_pills.append(
                        f'<a href="{hit["url"]}" target="_blank" rel="noopener noreferrer" '
                        f'title="{html_lib.escape(hit.get("title", ""), quote=True)}" '
                        f'style="{pill_style}">{store_name} ₱{hit["price"]:,} ↗</a>'
                    )
                else:
                    store_pills.append(
                        f'<a href="{s[fallback_key]}" target="_blank" rel="noopener noreferrer" '
                        f'style="font-size:11px;color:#8B8B94;text-decoration:none;background:#1E1E23;'
                        f'border:1px solid rgba(255,255,255,.08);padding:3px 8px;border-radius:6px">{store_name} ↗</a>'
                    )
            pills = "".join(store_pills)

        src_rows.append(
            f'<div class="tw-row" style="justify-content:space-between;flex-wrap:wrap;gap:8px">'
            f'<div><span class="tw-k" style="margin-right:8px">{html_lib.escape(s["key"])}</span>'
            f'<span style="color:#EDEDEF">{html_lib.escape(s["name"])}</span></div>'
            f'<div style="display:flex;gap:6px;flex-wrap:wrap">{pills}</div></div>'
        )
    html(f"""
<div class="tw-surf" style="padding:16px;margin-top:12px">
<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:6px">
<b style="font-size:13px">Sources &amp; live price check</b>
<span style="font-size:11px;color:#8B8B94">Green = live in-stock PH price · direct product &amp; web links</span>
</div>{"".join(src_rows)}</div>""")


def render_build(build: dict) -> None:
    accent_rgb = ui.RGB
    total = sum(p[3] for p in build["parts"])

    stats = "".join(f'<div class="tw-surf tw-stat"><span>{l}</span><span>{v}</span></div>' for l, v in build["stats"])
    html(f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:4px 0 14px">{stats}</div>')

    rows = "".join(
        f'<tr><td><span class="tw-mono" style="font-size:11px;background:#1E1E23;border:1px solid rgba(255,255,255,.1);'
        f'padding:4px 8px;border-radius:8px">{k}</span></td><td style="color:#EDEDEF;font-weight:500">{p}</td>'
        f'<td>{w}</td><td class="tw-mono tw-num" style="text-align:right;white-space:nowrap">₱{c:,}</td></tr>'
        for k, p, w, c in build["parts"])
    html(f"""
<table>
<thead><tr><th>Part</th><th>Recommended</th><th>Why it’s here</th><th style="text-align:right">Est. price</th></tr></thead>
<tbody>{rows}
<tr><td colspan="3" style="color:#EDEDEF;font-weight:500">Estimated total</td>
<td class="tw-num" style="text-align:right;font-size:20px;font-weight:600;color:{ui.ACCENT}">₱{total:,}</td></tr>
</tbody></table>""")

    shares = sorted(build["parts"], key=lambda p: -p[3])
    alphas = [1, .82, .68, .55, .44, .34, .26, .19, .13]
    bar = "".join(f'<span style="width:{p[3] / total * 100:.1f}%;background:rgba({accent_rgb},{alphas[min(i, 8)]})"></span>'
                  for i, p in enumerate(shares))
    legend = "".join(f'<span><i style="background:rgba({accent_rgb},{alphas[min(i, 8)]})"></i>{p[0]} '
                     f'<b class="tw-num" style="color:#EDEDEF">{round(p[3] / total * 100)}%</b></span>'
                     for i, p in enumerate(shares))
    html(f"""
<div class="tw-surf" style="padding:16px;margin:14px 0">
<div style="display:flex;justify-content:space-between;font-size:13px;flex-wrap:wrap;gap:8px">
<b>Where your money goes</b><span style="color:#8B8B94">Cost breakdown across components</span></div>
<div class="tw-bar">{bar}</div><div class="tw-legend">{legend}</div></div>""")

    checks = "".join(f'<div class="tw-check">{ui.check_icon()}{c}</div>' for c in build["compat"])
    ups = "".join(f'<div class="tw-check"><span class="tw-mono" style="font-size:11px;color:#8B8B94">0{i + 1}</span>{u}</div>'
                  for i, u in enumerate(build["upgrades"]))
    html(f"""
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px">
<div class="tw-surf" style="padding:16px"><b style="font-size:13px">Compatibility check</b><div style="margin-top:8px">{checks}</div></div>
<div class="tw-surf" style="padding:16px"><b style="font-size:13px">Upgrade path</b><div style="margin-top:8px">{ups}</div></div>
</div>""")

    render_sources(build.get("sources", []))

    has_periph = any(p[0] in ("MON", "GEAR") for p in build["parts"])
    st.write("Want me to adjust any component or tweak the budget?" if has_periph
             else "Want me to add a monitor and peripherals, or tweak the budget?")


# page: landing
def landing() -> None:
    nav_l, nav_r = st.columns([4, 1])
    with nav_l:
        html(ui.logo())
    with nav_r:
        st.button("Open app →", type="primary", use_container_width=True, on_click=go_chat)

    html("""
<div class="tw-hero">
<span class="tw-pill"><b>NEW</b>Budget builds in Philippine pesos</span>
<h1>Smarter tech choices.<br><span class="tw-dots">Built around you.</span></h1>
<p class="tw-sub">Cut through the specs and endless reviews. Tell TechWise your needs and budget — get a clear, compatible recommendation in seconds.</p>
</div>""")

    _, mid, _ = st.columns([1, 3, 1])
    with mid:
        with st.form("hero_ask", border=False):
            c1, c2 = st.columns([6, 1])
            q = c1.text_input("Ask", placeholder="What technology are you looking for today?", label_visibility="collapsed")
            if c2.form_submit_button("Ask →", type="primary", use_container_width=True) and q.strip():
                go_chat(q.strip())
                st.rerun()
        cols = st.columns(len(QUICK_STARTS))
        for col, label in zip(cols, QUICK_STARTS):
            col.button(label, use_container_width=True, on_click=go_chat, args=(label,), key=f"qs_{label}")

    # product preview
    parts = "".join(f'<div class="tw-row"><span class="tw-k">{k}</span><span style="flex:1">{p}</span>'
                    f'<span class="tw-mono tw-num" style="color:#C9C9CF">₱{c:,}</span></div>'
                    for k, p, _, c in SAMPLE_BUILD["parts"])
    dots = "".join(f'<span style="aspect-ratio:1;border-radius:2px;background:{ui.ACCENT};opacity:{0.3 + i / 13 * 0.7:.2f}"></span>'
                   for i in range(14))
    html(f"""
<div style="position:relative;margin-top:36px">
<div style="position:absolute;left:10%;right:10%;top:40px;height:280px;background:{ui.ACCENT};opacity:.12;filter:blur(90px)"></div>
<div style="position:relative;background:#0F0F12;border:1px solid rgba(255,255,255,.1);border-radius:22px;box-shadow:0 40px 120px rgba(0,0,0,.8);overflow:hidden">
<div style="display:flex;align-items:center;gap:8px;padding:12px 16px;border-bottom:1px solid rgba(255,255,255,.06)">
<span style="width:10px;height:10px;border-radius:50%;background:#2A2A30"></span><span style="width:10px;height:10px;border-radius:50%;background:#2A2A30"></span><span style="width:10px;height:10px;border-radius:50%;background:#2A2A30"></span>
<span style="margin:0 auto;font-size:12px;color:#8B8B94;background:#18181C;padding:4px 40px;border-radius:8px">techwise.ai</span></div>
<div style="padding:24px 28px;display:flex;flex-direction:column;gap:16px">
<div style="align-self:flex-end;background:#1E1E23;padding:10px 14px;border-radius:16px 16px 4px 16px;font-size:14px">Gaming PC for school, ₱40K</div>
<div style="display:flex;flex-wrap:wrap;gap:16px">
<div class="tw-surf" style="flex:1 1 360px;padding:6px 16px">{parts}</div>
<div style="flex:1 1 220px;display:flex;flex-direction:column;gap:12px">
<div class="tw-surf" style="padding:16px"><div style="font-size:12px;color:#8B8B94">Estimated total</div>
<div class="tw-num" style="font-size:36px;font-weight:600;letter-spacing:-0.03em;color:{ui.ACCENT}">₱40,000</div></div>
<div class="tw-surf" style="padding:16px;display:flex;flex-direction:column;gap:10px">
<div style="display:flex;justify-content:space-between;font-size:12px"><span style="color:#8B8B94">Compatibility</span><span style="color:{ui.ACCENT}">7/7</span></div>
<div style="display:grid;grid-template-columns:repeat(14,1fr);gap:3px">{dots}</div>
<div style="display:flex;justify-content:space-between;font-size:12px"><span style="color:#8B8B94">PSU headroom</span><span>~46%</span></div>
</div></div></div></div></div></div>""")

    # how it works
    html('<div style="height:56px"></div><div class="tw-eyebrow">HOW IT WORKS</div><h2 style="font-size:40px;margin:6px 0 18px">From budget to build in three steps</h2>')
    steps = [("01", "Tell us your budget & needs", "Gaming, coding, editing or school — plus how much you want to spend. Plain words are fine."),
             ("02", "Get a build that fits", "A complete, compatible list with estimated prices, power headroom and a future upgrade path."),
             ("03", "Understand every part", "Tap any term and the Tech Decoder explains it simply — so you buy with confidence.")]
    for col, (n, t, d) in zip(st.columns(3), steps):
        with col:
            html(f'<div class="tw-surf tw-card"><span class="tw-mono" style="align-self:flex-start;font-size:13px;color:{ui.ACCENT};'
                 f'background:#1E1E23;padding:6px 10px;border-radius:8px">{n}</span><h3>{t}</h3><p>{d}</p></div>')

    # features
    html('<div style="height:56px"></div><div class="tw-eyebrow">FEATURES</div><h2 style="font-size:40px;margin:6px 0 18px">Six tools. One honest advisor.</h2>')
    feats = [("01 · CONFIGURATOR", "Complete builds for any budget", "Balanced part lists — CPU to case — tuned to your budget and target resolution (1080p, 1440p or 4K)."),
             ("02 · COMPATIBILITY", "Nothing that won’t fit", "Checks sockets, chipsets, DDR4 vs DDR5, form factors and PSU wattage before you buy."),
             ("03 · TECH DECODER", "Jargon, translated", "TDP, VRAM, PCIe Gen 4, IPS vs OLED — explained with plain, everyday analogies."),
             ("04 · COMPARE", "Head-to-head, side by side", "Specs, pros, cons and performance per peso for two or more products."),
             ("05 · BOTTLENECK", "Find what holds you back", "Spots what limits your setup and plans the most cost-effective upgrade order."),
             ("06 · ALTERNATIVES", "Over budget? Keep the performance.", "High-value and previous-gen picks whenever a part blows past your ceiling.")]
    for row in (feats[:3], feats[3:]):
        for col, (tag, t, d) in zip(st.columns(3), row):
            with col:
                html(f'<div class="tw-surf tw-card" style="margin-bottom:16px"><span class="tw-tag">{tag}</span><h3>{t}</h3><p>{d}</p></div>')

    with st.container(key="tw_cta"):
        html("""
<div style="text-align:center">
<h2 style="font-size:48px;line-height:1.05;margin:0;padding:0">Stop guessing.<br><span class="tw-dots">Start building.</span></h2>
<p style="color:#A1A1AA;margin:14px 0 8px">Free to use. No sign-up needed to ask your first question.</p></div>""")
        _, c, _ = st.columns([2, 1, 2])
        c.button("Ask TechWise →", type="primary", use_container_width=True, on_click=go_chat, key="cta")
    html('<p class="tw-fine" style="margin-top:32px">TechWise — a CS365 project by Group Veveco · Estimates only. Verify prices &amp; availability with official sources.</p>')


# page: chat
def sidebar() -> None:
    with st.sidebar:
        html(ui.logo())
        st.write("")
        st.button("New chat", icon=":material/add:", type="primary", use_container_width=True, on_click=new_chat)
        html('<div class="tw-side-label">Categories</div>')
        for name, icon in CATEGORIES:
            is_active = ss.category == name
            if st.button(name, icon=icon, type="primary" if is_active else "secondary",
                         use_container_width=True, key=f"cat_{name}"):
                ss.category = name
                ss.chat_id = None
                ss.messages = []
                st.query_params.pop("chat", None)
                _flip_slot()
                ss.pending_prompt = CATEGORY_PROMPTS[name]
                st.rerun()

        history = db.list_conversations(ss.user_id, limit=10)
        if history:
            html('<div class="tw-side-label">Recent chats</div>')
            for conv in history:
                label = conv["title"] if len(conv["title"]) <= 22 else conv["title"][:21] + "…"
                is_current = ss.chat_id == conv["id"]
                c_btn, c_del = st.columns([5, 1], vertical_alignment="center")
                if c_btn.button(label, icon=":material/chat_bubble_outline:",
                                type="primary" if is_current else "secondary",
                                use_container_width=True, key=f"hist_{conv['id']}"):
                    ss.chat_id = conv["id"]
                    ss.messages = db.get_messages(conv["id"], ss.user_id)
                    ss.category = conv["category"]
                    ss.page = "chat"
                    st.query_params["chat"] = conv["id"]
                    _flip_slot()
                    st.rerun()
                if c_del.button("", icon=":material/delete:", help="Delete chat",
                                use_container_width=True, key=f"del_{conv['id']}"):
                    db.delete_conversation(conv["id"], ss.user_id)
                    if is_current:
                        new_chat()
                    st.rerun()

        html('<div class="tw-side-label">Navigate</div>')
        st.button("Home", icon=":material/home:", use_container_width=True,
                  on_click=lambda: (ss.update(page="landing"), st.query_params.pop("chat", None)))
        st.write("")
        html("""<div class="tw-surf tw-note"><b>ⓘ Good to know</b><br>
Prices are estimates, not guaranteed<br>No purchases are made in chat<br>Recommendations are unsponsored</div>""")


def empty_state() -> None:
    html(f"""<div class="tw-empty"><span class="tw-logo-mark">{ui.LOGO_SVG.replace('width="16" height="16"', 'width="28" height="28"')}</span>
<h2>Hi, I’m TechWise.<br><span style="color:#A1A1AA">Let’s find tech that fits your budget.</span></h2></div>""")
    _, mid, _ = st.columns([1, 4, 1])
    with mid, st.container(border=True):
        top_l, top_r = st.columns([1, 1])
        top_l.markdown("**Quick setup**")
        budget = ss.get("qs_budget", 40000)
        top_r.markdown(f'<div style="text-align:right" class="tw-budget">₱{budget:,}</div>', unsafe_allow_html=True)
        st.slider("Budget", 20000, 150000, 40000, 5000, key="qs_budget", format="₱%d")
        use = st.pills(
            "Mostly for (pick one or more)",
            ["Gaming", "Programming", "Video editing", "School & office"],
            default=["Gaming"],
            selection_mode="multi",
            key="qs_uses",
        )
        res = st.segmented_control("Target resolution", ["1080p", "1440p", "4K"], default="1080p", key="qs_res")
        inc_periph = st.toggle("Include monitor & peripherals in budget", value=False, key="qs_periph")
        if st.button("Generate my build →", type="primary", use_container_width=True):
            ss.chat_id = None
            ss.messages = []
            st.query_params.pop("chat", None)
            _flip_slot()
            use_txt = " & ".join(use) if use else "general use"
            periph_txt = " including a monitor and peripherals" if inc_periph else ""
            ss.pending_prompt = (f"Build me a PC for {use_txt} at {res or '1080p'} "
                                 f"with a budget of ₱{ss.qs_budget:,}{periph_txt}.")
            st.rerun()


def decoder_panel() -> None:
    html('<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">'
         f'<b style="font-size:14px">Tech Decoder</b><span style="font-size:12px;color:#8B8B94">{len(DECODER)} terms</span></div>')
    term = st.pills("Term", list(DECODER), key="decoder_term", label_visibility="collapsed")
    if term:
        full, desc = DECODER[term]
        html(f'<div class="tw-surf tw-decoder"><div class="head"><b>{term}</b><span style="color:#8B8B94">{full}</span></div><p>{desc}</p></div>')
    else:
        html('<div class="tw-surf tw-note" style="border-style:dashed;text-align:center">Pick a term to see it explained in plain language.</div>')


def chat() -> None:
    sidebar()
    title = next((m["build"]["title"] for m in ss.messages if m.get("build") and "title" in m["build"]), ss.category or "New chat")
    h_l, h_r = st.columns([3, 1])
    h_l.markdown(f'<div style="font-size:15px;color:#C9C9CF;font-weight:500">{title}</div>', unsafe_allow_html=True)
    h_r.toggle("Beginner mode", value=True, key="beginner")
    st.divider()

    main, side = st.columns([3, 1], gap="large")
    with side:
        decoder_panel()
    with main:
        slots = (st.empty(), st.empty())
        active_slot = slots[ss.slot_idx]
        other_slot = slots[1 - ss.slot_idx]
        other_slot.empty()

        with active_slot.container():
            if not ss.messages and "pending_prompt" not in ss:
                empty_state()
            for idx, m in enumerate(ss.messages):
                with st.chat_message(m["role"], avatar=None if m["role"] == "user" else ":material/memory:"):
                    st.markdown(m["content"])
                    if b := m.get("build"):
                        if "_sources_only" in b:
                            render_sources(b["_sources_only"])
                        else:
                            render_build(b)
                    is_retryable = (
                        m.get("error")
                        or m.get("can_retry")
                        or "Cloud AI busy" in m.get("content", "")
                        or "Local fallback active" in m.get("content", "")
                    )
                    if is_retryable and idx == len(ss.messages) - 1 and len(ss.messages) >= 2:
                        st.button("↻ Retry", help="Re-run this prompt with Cloud AI", key=f"retry_{idx}", on_click=_retry_last)

            prompt = ss.pop("pending_prompt", None)
            if prompt:
                is_retry = ss.pop("retrying", False)
                if not ss.chat_id:
                    initial_title = ss.category or (prompt[:36] + ("…" if len(prompt) > 36 else ""))
                    ss.chat_id = db.create_conversation(initial_title, ss.category, user_id=ss.user_id)
                    st.query_params["chat"] = ss.chat_id
                db.add_message(ss.chat_id, "user", prompt)

                ss.messages.append({"role": "user", "content": prompt})
                with st.chat_message("user"):
                    st.markdown(prompt)
                with st.chat_message("assistant", avatar=":material/memory:"):
                    history = []
                    for m in ss.messages:
                        if m.get("error") and not m.get("build"):
                            continue
                        txt = m["content"]
                        if b := m.get("build"):
                            if "parts" in b:
                                parts_str = ", ".join(f"{k}: {p}" for k, p, _, _ in b["parts"])
                                txt += f"\n[Recommended PC parts: {parts_str}]"
                            elif "_sources_only" in b:
                                items_str = ", ".join(s["name"] for s in b["_sources_only"][:5])
                                txt += f"\n[Shown product sources: {items_str}]"
                        history.append({"role": m["role"], "content": txt})

                    user_ctx = db.get_user_context_summary(ss.user_id, exclude_conv_id=ss.chat_id)
                    slot = st.empty()
                    with slot, st.spinner("Thinking again…" if is_retry else "Thinking…"):
                        reply = get_techwise_reply(
                            history,
                            beginner_mode=ss.get("beginner", True),
                            category=ss.get("category"),
                            user_context=user_ctx,
                        )
                    slot.empty()

                build_payload = reply.get("build") or ({"_sources_only": reply["sources"]} if reply.get("sources") else None)
                db.add_message(
                    ss.chat_id,
                    "assistant",
                    reply["content"],
                    build=build_payload,
                    is_error=reply.get("error", False) or reply.get("can_retry", False),
                )
                if build_payload and build_payload.get("title"):
                    db.update_conversation_title(ss.chat_id, build_payload["title"])

                ss.messages.append({
                    "role": "assistant",
                    "content": reply["content"],
                    "build": build_payload,
                    "error": reply.get("error", False),
                    "can_retry": reply.get("can_retry", False),
                })
                st.rerun()

    if q := st.chat_input("Ask about budget, specs, or compare products…"):
        if q.strip():
            ss.pending_prompt = q.strip()
            st.rerun()
    st.caption("TechWise can make mistakes. Verify prices, availability and specs with official sources.")


# router
page_slot = st.empty()
if ss.page == "landing":
    with page_slot.container():
        landing()
else:
    page_slot.empty()
    chat()

if st.context.cookies.get("tw_uid") != ss.user_id:
    cookie_html = (
        f"<script>try{{window.parent.document.cookie='tw_uid={ss.user_id};"
        "path=/;max-age=2592000;SameSite=Lax';}}catch(e){{}}</script>"
    )
    if hasattr(st, "iframe"):
        st.iframe(cookie_html, width=1, height=1)
    else:
        import streamlit.components.v1 as components
        components.html(cookie_html, height=0)