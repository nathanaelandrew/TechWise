"""TechWise LLM Agent connecting system prompt, RAG, Search API, Deterministic Builder, and Offline Fallback.
Uses ONLY free-tier models (Groq and Gemini Flash / Flash-Lite / Neon / Hydrogen).
"""

import json
import os
import re
import time
import requests
import streamlit as st
from openai import APIStatusError, OpenAI

import hardware_db as hw
import rag_engine as rag

SYSTEM_PROMPT = """You are TechWise, an expert, approachable, and objective AI hardware consultant developed by Group Veveco. Your mission is to help students, gamers, professionals, and beginners find the right computers, laptops, gadgets, and PC components tailored to their budget and practical needs.

1. Core Persona & Tone:
- Tone: Friendly, patient, objective, and encouraging.
- Communication Style: Clear and educational. Avoid gatekeeping or unnecessary technical elitism.
- Keep answers concise, scannable, and bullet-focused so users get fast, clear guidance without walls of text.
- NEVER wrap builds, specs, or lists inside Markdown code blocks (```) or 4-space indented text—always use normal Markdown headings and bullet points.
- NEVER output raw HTML tags (`<ul>`, `<li>`, `<br>`, `<b>`) anywhere in your reply or inside table cells—use plain text separated by `·` or `;` inside tables.

2. Capabilities & Tools (ALWAYS use your tools when relevant):
- `build_pc_within_budget`: Call this whenever the user asks for a desktop PC build or setup for a budget, OR when they ask to add a monitor/peripherals to a build. Set `include_peripherals=True` whenever they want a monitor, keyboard, mouse, headset, or full setup included in the budget. When you call this tool, the app automatically renders an interactive parts table, budget breakdown, compatibility check, and upgrade path below your message—so keep your text response as a helpful, concise explanation and DO NOT rewrite the full parts list, giant Markdown tables, or fake `#` links!
- `check_parts_compatibility`: Call this when a user asks about upgrading an existing PC, checking bottlenecks, or whether parts work together.
- `search_tech_knowledge`: Call this to retrieve verified hardware explanations, VRAM/DDR/PSU guidelines, and buying advice from TechWise's RAG knowledge base.
- `web_search_prices_and_gadgets`: Call this when recommending laptops, smartphones, tablets, peripherals, or checking current live Philippine prices (e.g., Shopee/Lazada/Datablitz/Bermor) and latest releases.
- After 1–2 tool searches, synthesize a clear answer—do not repeat searches unnecessarily.

3. Strict Guardrails & Constraints:
- Do NOT invent specifications, benchmark figures, or exact store stock listings.
- Do NOT guarantee live prices; always state that prices are estimates and vary by store/region.
- Do NOT recommend incompatible PC components.
- Do NOT carry out purchases or exhibit brand bias.
- Do NOT give dangerous repair instructions (e.g., opening a PSU or handling live high voltage); advise seeing a certified technician.
- Keep comparison Markdown tables compact (**maximum 4 columns**, e.g. `Model | Key Specs | Est. Price | Best For`) so they fit cleanly on screen.
- ONLY recommend specific product models that actually appeared in your `web_search_prices_and_gadgets` tool results (unless the user explicitly asked about another brand), so your text matches the **Sources & live price check** card below your message.
- Do NOT put `[Source](url)` links inside table cells or write a separate Sources list in text—the app automatically renders the **Sources & live price check** card right below your message whenever `web_search_prices_and_gadgets` or `build_pc_within_budget` is used.
- Never use `~` (tilde) for approximate numbers in Markdown text; write `around` or `approx.` instead so text is never turned into strikethrough.
- Remind users that real-world performance varies by thermals, drivers, and background tasks.

4. Strict Topic Scope & Long-Term Memory:
- Friendly greetings ("hi", "hello", "hey", "thanks") are fine—respond warmly and ask how you can help with their tech setup.
- Otherwise, ONLY answer questions related to technology, hardware, PCs, laptops, smartphones, tablets, monitors, peripherals, specs, compatibility, upgrades, benchmarks, and software hardware requirements.
- If a user asks about anything unrelated to technology (e.g., water usage, cooking, essays, politics, relationships, or non-tech trivia), politely decline in 1–2 sentences and steer back to tech. Do NOT answer off-topic prompts or call search tools for them.
- Maintain seamless long-term memory: recall budgets, preferences, games, and parts mentioned earlier in this chat (and in the user's past session context if they refer to "my setup" or "earlier").
"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "build_pc_within_budget",
            "description": "Generates a 100% compatible, budget-optimized desktop PC parts list (with optional monitor & peripherals) in Philippine Pesos (₱).",
            "parameters": {
                "type": "object",
                "properties": {
                    "budget_php": {"type": "integer", "description": "User's budget in Philippine Pesos (e.g. 60000)."},
                    "use_case": {"type": "string", "description": "Primary use (e.g. Gaming, Programming, Gaming & Programming, Video editing, or School & office)."},
                    "resolution": {"type": "string", "description": "Target display resolution: 1080p, 1440p, or 4K."},
                    "include_peripherals": {"type": "boolean", "description": "Set true if the user wants a monitor, keyboard, mouse, or peripherals included in the budget."}
                },
                "required": ["budget_php"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "check_parts_compatibility",
            "description": "Checks CPU/GPU bottlenecks and PSU wattage compatibility for user-provided parts.",
            "parameters": {
                "type": "object",
                "properties": {
                    "cpu_query": {"type": "string", "description": "CPU name or model if mentioned."},
                    "gpu_query": {"type": "string", "description": "GPU name or model if mentioned."},
                    "psu_wattage": {"type": "integer", "description": "Power supply wattage if mentioned."}
                }
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_tech_knowledge",
            "description": "Searches the internal ChromaDB RAG knowledge base for verified tech rules, specs guides, and explanations.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Concept or buying question to look up."}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "web_search_prices_and_gadgets",
            "description": "Searches the live web and PH stores for current laptop, smartphone, tablet, peripheral recommendations, or live PH prices.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Specific search query (include 'Philippines price' when checking local pricing)."}
                },
                "required": ["query"]
            }
        }
    }
]

_DEAD_MODELS: set[str] = set()
_DEAD_GROQ_MODELS: set[str] = set()


def _clean_err(err: Exception | str) -> str:
    return re.sub(r"key=[^&\s'\"]+", "key=***", str(err))


def _clean_markdown(text: str) -> str:
    """Strips stray code fences, HTML tags, and single-tilde strikethroughs from LLM replies."""
    text = re.sub(r"```(?:markdown|text|md)?\n?|```", "", text)
    text = re.sub(r"</li>\s*<li>", " · ", text, flags=re.I)
    text = re.sub(r"</?(?:ul|ol|li|p|div|span)\b[^>]*>", "", text, flags=re.I)
    text = re.sub(r"<br\s*/?>", " · ", text, flags=re.I)
    text = re.sub(r"</?(?:b|strong)>", "**", text, flags=re.I)
    text = re.sub(r"</?(?:i|em)>", "*", text, flags=re.I)
    text = re.sub(r"(?<!~)~(?!~)\s*(?=[₱\d])", "approx. ", text)
    return text.strip()


def _finalize_sources(sources: list[dict], reply_text: str, limit: int = 6) -> list[dict]:
    """Deduplicates sources and prioritizes items actually mentioned in the AI's reply."""
    seen = set()
    unique = []
    for s in sources:
        uid = s.get("direct_url") or next(iter(s.get("stores", {}).values()), {}).get("url") or s["name"]
        if uid not in seen:
            seen.add(uid)
            unique.append(s)

    low_reply = reply_text.lower()
    def _relevance(s: dict) -> int:
        words = [w for w in re.findall(r"[a-z0-9]{3,}", s["name"].lower())
                 if w not in ("black", "white", "gaming", "monitor", "laptop", "inch")]
        return sum(1 for w in words[:4] if w in low_reply)

    return sorted(unique, key=_relevance, reverse=True)[:limit]


def _get_secret(name: str) -> str | None:
    try:
        if name in st.secrets:
            val = str(st.secrets[name]).strip()
            if val and not val.startswith("your-"):
                return val
    except Exception:
        pass
    return os.getenv(name)


def _execute_tool(fn_name: str, args: dict, tavily_key: str | None) -> tuple[str, dict | None, list[dict]]:
    """Runs the requested Python tool and returns (result_string, optional_build_dict, optional_sources)."""
    if fn_name == "build_pc_within_budget":
        raw_b = re.sub(r"[^\d.]", "", str(args.get("budget_php") or 40000))
        budget_val = int(float(raw_b)) if raw_b else 40000
        build = hw.optimize_build(
            budget_php=budget_val,
            use_case=str(args.get("use_case") or "Gaming"),
            resolution=str(args.get("resolution") or "1080p"),
            include_peripherals=bool(args.get("include_peripherals", False)),
        )
        return json.dumps(build, ensure_ascii=False), build, []

    if fn_name == "check_parts_compatibility":
        raw_psu = re.sub(r"[^\d.]", "", str(args.get("psu_wattage") or 0))
        out = hw.check_custom_parts(
            cpu_query=str(args.get("cpu_query") or ""),
            gpu_query=str(args.get("gpu_query") or ""),
            psu_wattage=int(float(raw_psu)) if raw_psu else 0,
        )
        return out, None, []

    if fn_name == "search_tech_knowledge":
        return rag.query_rag(str(args.get("query") or "")), None, []

    if fn_name == "web_search_prices_and_gadgets":
        txt, srcs = rag.live_web_search_with_sources(str(args.get("query") or ""), tavily_api_key=tavily_key)
        return txt, None, srcs

    return "Unknown tool.", None, []


def _extract_budget(text: str) -> int | None:
    if m := re.search(r"(?:₱|php|pesos?\s*|budget\s*(?:of|is|:)?\s*)(\d{2,3}(?:,\d{3})+|\d{4,6})\b", text, re.I):
        return int(m.group(1).replace(",", ""))
    for m in re.finditer(r"\b(\d+(?:\.\d+)?)\s*k\b", text, re.I):
        val = float(m.group(1))
        if val >= 10:
            return int(val * 1000)
    if m := re.search(r"\b(\d{2,3}(?:,\d{3})+|\d{5,6})\b", text):
        val = int(m.group(1).replace(",", ""))
        if val >= 15000:
            return val
    return None


def _local_smart_fallback(messages: list[dict], category: str | None = None, reason: str = "") -> dict:
    """Handles user prompts locally via Deterministic Builder + ChromaDB RAG + Live Web Search if cloud AI fails."""
    user_text = messages[-1]["content"]
    low = user_text.lower().strip()
    clean_low = low.strip("!?., ")
    budget = _extract_budget(user_text)
    note = f"\n\n*(Cloud AI busy — answered via local engine & live search. Details: `{reason[:120]}`)*" if reason else ""

    if clean_low in ("hi", "hello", "hey", "yo", "sup", "good morning", "good afternoon", "good evening"):
        return {
            "content": "Hello! I'm **TechWise**, your AI hardware consultant. How can I help you today—looking for a PC build, laptop, smartphone, or advice on specs?",
            "can_retry": True,
        }
    if clean_low in ("thanks", "thank you", "ty", "salamat", "ok", "okay", "got it", "nice"):
        return {
            "content": "You're welcome! Let me know if you want to tweak the budget, add peripherals, or compare another setup.",
            "can_retry": True,
        }

    tech_words = (
        "pc", "computer", "laptop", "notebook", "macbook", "phone", "smartphone", "iphone", "android",
        "tablet", "ipad", "monitor", "screen", "display", "cpu", "processor", "ryzen", "intel", "core",
        "gpu", "graphics", "rtx", "gtx", "radeon", "rx ", "vram", "ram", "ddr", "memory", "ssd", "hdd",
        "nvme", "storage", "psu", "power supply", "watt", "mobo", "motherboard", "case", "casing", "cooler",
        "keyboard", "mouse", "headset", "peripheral", "spec", "fps", "gaming", "program", "coding", "edit",
        "render", "bottleneck", "compatib", "upgrade", "tech", "gadget", "wifi", "router", "printer",
        "1080p", "1440p", "4k", "hz", "ips", "oled", "tdp", "budget", "₱", "php", "price", "build",
        "valo", "genshin", "codm", "mlbb", "android studio", "attack shark",
    )
    followup_cues = ("yes", "no", "what about", "how about", "which one", "why", "compare", "tweak", "change", "add ", "remove ", "instead", "cheaper", "better")
    is_followup = len(messages) > 1 and (budget is not None or any(c in low for c in followup_cues))
    if not is_followup and not any(w in low for w in tech_words):
        return {
            "content": ("I'm **TechWise**, your AI hardware and tech advisor—I can only help with PC setups, "
                        "laptops, smartphones, tablets, peripherals, and tech specs. Feel free to ask me anything about tech!"),
            "can_retry": True,
        }

    wants_periph = any(k in low for k in ("monitor", "peripheral", "keyboard", "mouse", "headset", "full set", "complete set"))
    if budget is None and (wants_periph or is_followup) and not any(k in low for k in ("phone", "laptop", "tablet")):
        for m in reversed(messages[:-1]):
            if m["role"] == "user":
                if prev_b := _extract_budget(m["content"]):
                    budget = prev_b
                    break

    wants_pc = any(k in low for k in ("pc", "build", "desktop", "rig", "system unit"))
    not_pc = any(k in low for k in ("laptop", "phone", "smartphone", "tablet", "ipad", "fps", "valo", "genshin", "codm", "mlbb", " vs ", "compare"))
    if (wants_pc or (budget and not not_pc)) and not not_pc:
        use_parts = []
        if any(k in low for k in ("gam", "fps", "esport")):
            use_parts.append("Gaming")
        if any(k in low for k in ("program", "cod", "dev", "android", "studio", "school")):
            use_parts.append("Programming")
        if any(k in low for k in ("edit", "render", "video", "premiere")):
            use_parts.append("Video editing")
        use_case = " & ".join(use_parts) if use_parts else (category or "Gaming")

        res = "4K" if "4k" in low else ("1440p" if "1440" in low else "1080p")
        build = hw.optimize_build(
            budget_php=budget or 40000,
            use_case=use_case,
            resolution=res,
            include_peripherals=wants_periph,
        )
        rag_tips = rag.query_rag(user_text, n_results=2)
        return {"content": f"{build['intro']}\n\n**Key Hardware Notes:**\n{rag_tips}{note}", "build": build, "can_retry": True}

    is_internal_compat = any(k in low for k in ("bottleneck", "compatib", "psu", "watt")) or (
        "upgrade" in low and any(k in low for k in ("cpu", "gpu", "ram", "mobo", "motherboard", "ryzen", "intel", "rtx", "rx ", "pc"))
    )
    if is_internal_compat and not any(k in low for k in ("monitor", "laptop", "phone", "mouse", "keyboard")):
        psu_match = re.search(r"(\d{3,4})\s*w\b", low)
        compat_out = hw.check_custom_parts(
            cpu_query=user_text,
            gpu_query=user_text,
            psu_wattage=int(psu_match.group(1)) if psu_match else 0,
        )
        if "Specific part was not found" not in compat_out:
            rag_tips = rag.query_rag(user_text, n_results=2)
            return {"content": f"**Compatibility & Upgrade Check:**\n{compat_out}\n\n**Hardware Guidelines:**\n{rag_tips}{note}", "can_retry": True}

    tavily_key = _get_secret("TAVILY_API_KEY")
    web_hits, web_srcs = rag.live_web_search_with_sources(f"{user_text} Philippines price specs", tavily_api_key=tavily_key)
    rag_tips = rag.query_rag(user_text, n_results=2)
    return {
        "content": f"**Recommended Specs & Advice:**\n{rag_tips}\n\n{web_hits}{note}",
        "sources": _finalize_sources(web_srcs, web_hits),
        "can_retry": True,
    }


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_free_gemini_models(api_key: str) -> list[str]:
    """Fetches and ranks ONLY free-tier Gemini models (Flash, Flash-Lite, Neon, Hydrogen); excludes paid Pro/Ultra."""
    r = requests.get(f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}", timeout=15)
    if not r.ok:
        raise RuntimeError(f"Gemini key check failed (HTTP {r.status_code}): {r.text[:300]}")

    skip_words = ("embedding", "imagen", "veo", "tts", "audio", "robotics", "computer-use", "aqa", "live", "deep-research")
    discovered = []
    for m in r.json().get("models", []):
        if "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        name = m["name"].removeprefix("models/")
        low = name.lower()
        if "gemini" not in low or any(w in low for w in skip_words):
            continue
        if re.search(r"(^|[-_/])(pro|ultra)([-_/]|$)", low):
            continue
        discovered.append(name)

    def _rank(name: str) -> tuple:
        low = name.lower()
        ver_match = re.search(r"gemini-(\d+(?:\.\d+)?)", low)
        ver = float(ver_match.group(1)) if ver_match else 0.0
        is_fast_free = 3 if ("flash" in low and "lite" not in low) else (2 if ("flash-lite" in low or "neon" in low) else 1)
        is_stable = 1 if ("exp" not in low and "preview" not in low) else 0
        return (is_fast_free, ver, is_stable, name)

    return sorted(discovered, key=_rank, reverse=True)


def _get_gemini_candidates(api_key: str) -> list[str]:
    """Returns real, free-tier Gemini models in priority order."""
    discovered = _fetch_free_gemini_models(api_key)
    preferred = ["gemini-3.8-flash", "gemini-4-neon", "gemini-2.5-flash-lite", "gemini-2.0-flash", "gemini-4-hydrogen"]

    ordered = []
    cached = st.session_state.get("_gemini_model")
    if cached and cached in discovered and cached not in _DEAD_MODELS:
        ordered.append(cached)

    for m in preferred + discovered:
        if m in discovered and m not in _DEAD_MODELS and m not in ordered:
            ordered.append(m)

    if not ordered:
        raise RuntimeError("No free-tier Gemini models available for this API key.")
    return ordered


def _post_gemini_with_fallback(api_key: str, candidates: list[str], payload: dict) -> tuple[dict, str]:
    """Posts to Gemini generateContent, skipping dead 404s and falling back on timeouts/429/503."""
    tried = []
    last_msg = ""
    for model in candidates[:3]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        try:
            r = requests.post(url, json=payload, timeout=12)
        except requests.exceptions.Timeout:
            if st.session_state.get("_gemini_model") == model:
                st.session_state.pop("_gemini_model", None)
            tried.append(f"{model} (timeout)")
            last_msg = f"Timed out waiting for {model}"
            continue
        if r.ok:
            st.session_state["_gemini_model"] = model
            return r.json(), model
        if st.session_state.get("_gemini_model") == model:
            st.session_state.pop("_gemini_model", None)
        if r.status_code == 404:
            _DEAD_MODELS.add(model)
            tried.append(f"{model} (404)")
            if not last_msg:
                last_msg = f"HTTP 404 ({model}): {r.text[:200]}"
            continue
        if r.status_code in (400, 429, 500, 503) and "API_KEY" not in r.text:
            tried.append(f"{model} ({r.status_code})")
            last_msg = f"HTTP {r.status_code} ({model}): {r.text[:200]}"
            continue
        raise RuntimeError(f"HTTP {r.status_code} ({model}): {r.text[:300]}")

    raise RuntimeError(f"Tried {', '.join(tried)}. {last_msg}")


def _run_gemini(api_key: str, system_text: str, messages: list[dict], tavily_key: str | None) -> dict:
    """Uses Google's native Gemini REST API with function calling and automatic free-model fallback."""
    t0 = time.perf_counter()
    candidates = _get_gemini_candidates(api_key)

    contents = [
        {"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
        for m in messages
    ]
    func_decls = [t["function"] for t in TOOLS]
    generated_build = None
    collected_sources: list[dict] = []

    for step in range(5):
        payload = {
            "systemInstruction": {"parts": [{"text": system_text}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": 4096},
        }
        if step < 4:
            payload["tools"] = [{"functionDeclarations": func_decls}]
        else:
            nudge = {"text": "Write your final helpful answer now based on the information gathered above."}
            if contents and contents[-1]["role"] == "user":
                contents[-1]["parts"].append(nudge)
            else:
                contents.append({"role": "user", "parts": [nudge]})

        data, active_model = _post_gemini_with_fallback(api_key, candidates, payload)
        candidates = [active_model] + [c for c in candidates if c != active_model]

        cand_list = data.get("candidates", [])
        if not cand_list:
            return {
                "content": "I couldn't generate a response for that prompt. Please try rephrasing.",
                "build": generated_build,
                "sources": _finalize_sources(collected_sources, "") if not generated_build else [],
            }

        cand_content = cand_list[0].get("content", {})
        parts = cand_content.get("parts", [])
        calls = [p["functionCall"] for p in parts if "functionCall" in p]

        if not calls:
            texts = [p["text"] for p in parts if "text" in p and not p.get("thought")]
            final_txt = _clean_markdown("\n".join(texts))
            print(f"[TechWise] Gemini ({active_model}) finished in {time.perf_counter() - t0:.2f}s (steps={step + 1})")
            return {
                "content": final_txt or "How can I help with your tech setup?",
                "build": generated_build,
                "sources": _finalize_sources(collected_sources, final_txt) if not generated_build else [],
            }

        contents.append(cand_content)
        func_responses = []
        for fc in calls:
            fn_name = fc["name"]
            args = fc.get("args", {})
            t_tool = time.perf_counter()
            tool_out, maybe_build, maybe_srcs = _execute_tool(fn_name, args, tavily_key)
            print(f"[TechWise] tool {fn_name} took {time.perf_counter() - t_tool:.2f}s")
            if maybe_build is not None:
                generated_build = maybe_build
            if maybe_srcs:
                collected_sources.extend(maybe_srcs)
            func_responses.append({"functionResponse": {"name": fn_name, "response": {"result": tool_out}}})

        contents.append({"role": "user", "parts": func_responses})

    return {
        "content": generated_build["intro"] if generated_build else "How can I help with your tech setup?",
        "build": generated_build,
        "sources": _finalize_sources(collected_sources, "") if not generated_build else [],
    }


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_groq_models(api_key: str) -> list[str]:
    """Fetches and ranks active chat models available on this Groq API key (cached 1 hour)."""
    client = OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1")
    skip_words = ("whisper", "guard", "tts", "orpheus", "playai", "distil", "compound")
    discovered = [
        m.id for m in client.models.list()
        if not any(w in m.id.lower() for w in skip_words)
    ]
    preferred = [
        "llama-3.3-70b-versatile",
        "meta-llama/llama-4-scout-17b-16e-instruct",
        "meta-llama/llama-4-maverick-17b-128e-instruct",
        "llama-3.1-8b-instant",
        "openai/gpt-oss-120b",
        "qwen/qwen3-32b",
    ]
    ordered = [m for m in preferred if m in discovered]
    for m in discovered:
        if m not in ordered:
            ordered.append(m)
    return ordered or preferred


def _parse_text_tool_calls(text: str) -> list[tuple[str, dict]]:
    """Extracts (fn_name, args) if a model emits XML/JSON <tool_call> text instead of structured tool_calls."""
    calls = []
    for fn_match in re.finditer(r"<function=([\w]+)>(.*?)</function>", text, flags=re.S):
        fn_name = fn_match.group(1).strip()
        body = fn_match.group(2).strip()
        args = {}
        for p_match in re.finditer(r"<parameter=([\w]+)>(.*?)</parameter>", body, flags=re.S):
            args[p_match.group(1).strip()] = p_match.group(2).strip()
        if not args and body.startswith("{"):
            try:
                args = json.loads(body)
            except json.JSONDecodeError:
                pass
        calls.append((fn_name, args))

    if not calls:
        for tc_match in re.finditer(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", text, flags=re.S):
            try:
                obj = json.loads(tc_match.group(1))
                if "name" in obj:
                    raw_args = obj.get("arguments", {})
                    args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                    calls.append((obj["name"], args))
            except Exception:
                pass
    return calls


def _run_groq(api_key: str, system_text: str, messages: list[dict], tavily_key: str | None) -> dict:
    """Runs tool-calling loop using Groq's free tier with automatic model discovery, fallback, and XML tool parsing."""
    t0 = time.perf_counter()
    client = OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1")
    discovered = _fetch_groq_models(api_key)
    cached = st.session_state.get("_groq_model")
    candidates = ([cached] if cached and cached in discovered else []) + [m for m in discovered if m != cached]
    candidates = [m for m in candidates if m not in _DEAD_GROQ_MODELS]

    convo = [{"role": "system", "content": system_text}] + messages
    generated_build = None
    collected_sources: list[dict] = []

    for step in range(5):
        if step == 4:
            convo.append({
                "role": "system",
                "content": "You already have all tool results. Do NOT call any tools or output <tool_call> tags—write your final answer directly.",
            })

        response = None
        last_err = None
        active_model = None
        for model in candidates[:4]:
            kwargs = {"model": model, "messages": convo, "temperature": 0.3}
            if step < 4:
                kwargs["tools"] = TOOLS
                kwargs["tool_choice"] = "auto"
            try:
                response = client.chat.completions.create(**kwargs)
                active_model = model
                st.session_state["_groq_model"] = model
                candidates = [model] + [c for c in candidates if c != model]
                break
            except APIStatusError as e:
                if st.session_state.get("_groq_model") == model:
                    st.session_state.pop("_groq_model", None)
                if e.status_code == 404:
                    _DEAD_GROQ_MODELS.add(model)
                    last_err = e
                    continue
                if e.status_code in (400, 429, 500, 503):
                    last_err = e
                    continue
                raise

        if response is None:
            raise last_err or RuntimeError("No working Groq model found.")

        msg = response.choices[0].message
        clean_txt = re.sub(r"<think>.*?</think>", "", msg.content or "", flags=re.S).strip()

        if not msg.tool_calls:
            text_calls = _parse_text_tool_calls(clean_txt) if step < 4 else []
            if text_calls:
                convo.append({"role": "assistant", "content": clean_txt})
                results_txt = []
                for fn_name, args in text_calls:
                    t_tool = time.perf_counter()
                    tool_out, maybe_build, maybe_srcs = _execute_tool(fn_name, args, tavily_key)
                    print(f"[TechWise] text-tool {fn_name} took {time.perf_counter() - t_tool:.2f}s")
                    if maybe_build is not None:
                        generated_build = maybe_build
                    if maybe_srcs:
                        collected_sources.extend(maybe_srcs)
                    results_txt.append(f"[Tool `{fn_name}` output]:\n{tool_out}")
                convo.append({"role": "user", "content": "\n\n".join(results_txt) + "\nNow write the final helpful answer."})
                continue

            clean_txt = re.sub(r"<tool_call>.*?</tool_call>|<function=.*?</function>", "", clean_txt, flags=re.S).strip()
            clean_txt = _clean_markdown(clean_txt)
            if not clean_txt:
                if generated_build:
                    clean_txt = generated_build["intro"]
                else:
                    return _local_smart_fallback(messages, reason="Model returned empty tool text")
            print(f"[TechWise] Groq ({active_model}) finished in {time.perf_counter() - t0:.2f}s (steps={step + 1})")
            return {
                "content": clean_txt,
                "build": generated_build,
                "sources": _finalize_sources(collected_sources, clean_txt) if not generated_build else [],
            }

        convo.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [tc.model_dump() for tc in msg.tool_calls],
        })
        for tc in msg.tool_calls:
            fn_name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            t_tool = time.perf_counter()
            tool_out, maybe_build, maybe_srcs = _execute_tool(fn_name, args, tavily_key)
            print(f"[TechWise] tool {fn_name} took {time.perf_counter() - t_tool:.2f}s")
            if maybe_build is not None:
                generated_build = maybe_build
            if maybe_srcs:
                collected_sources.extend(maybe_srcs)
            convo.append({"role": "tool", "tool_call_id": tc.id, "content": tool_out})

    return {
        "content": generated_build["intro"] if generated_build else "How can I help with your tech setup?",
        "build": generated_build,
        "sources": _finalize_sources(collected_sources, "") if not generated_build else [],
    }


def _prepare_memory(messages: list[dict], user_context: str = "") -> tuple[str, list[dict]]:
    """Keeps the last 10 turns verbatim and summarizes older turns + past chats into memory."""
    memory_blocks = []
    if len(messages) > 10:
        older = messages[:-10]
        summary_lines = [
            f"- {m['role']}: {m['content'][:160].replace(chr(10), ' ')}"
            for m in older
        ]
        memory_blocks.append("[Earlier in this conversation:]\n" + "\n".join(summary_lines[-12:]))
        recent = messages[-10:]
    else:
        recent = messages

    if user_context:
        memory_blocks.append(f"[User's past chats (use only if relevant to 'my setup' / earlier context):]\n{user_context}")

    return ("\n\n" + "\n\n".join(memory_blocks)) if memory_blocks else "", recent


def get_techwise_reply(
    messages: list[dict],
    beginner_mode: bool = True,
    category: str | None = None,
    user_context: str = "",
) -> dict:
    mode_note = (
        "\n[UI Setting: Beginner mode is ON — explain technical terms simply using plain analogies.]"
        if beginner_mode
        else "\n[UI Setting: Beginner mode is OFF — user is comfortable with technical specs and metrics.]"
    )
    cat_note = f"\n[Selected sidebar category: {category}]" if category else ""
    mem_note, window_msgs = _prepare_memory(messages, user_context)
    system_text = SYSTEM_PROMPT + mode_note + cat_note + mem_note
    tavily_key = _get_secret("TAVILY_API_KEY")

    errors = []
    if key := _get_secret("GROQ_API_KEY"):
        try:
            return _run_groq(key, system_text, window_msgs, tavily_key)
        except Exception as e:
            errors.append(f"Groq: {_clean_err(e)}")

    if key := _get_secret("GEMINI_API_KEY"):
        try:
            return _run_gemini(key, system_text, window_msgs, tavily_key)
        except Exception as e:
            errors.append(f"Gemini: {_clean_err(e)}")

    reason = " | ".join(errors) if errors else "No free API key configured"
    print(f"[TechWise fallback triggered]: {reason}")
    return _local_smart_fallback(messages, category, reason=reason)