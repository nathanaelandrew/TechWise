# TechWise 🖥️⚡

**An AI-powered hardware, gadget, and PC setup consultant built for students, gamers, professionals, and non-techy buyers in the Philippines.**

🔗 **Live App:** [techwise.streamlit.app](https://techwise.streamlit.app)  
📦 **Repository:** [github.com/nathanaelandrew/TechWise](https://github.com/nathanaelandrew/TechWise)

---

## 👥 Project Team (CS365 — Group Veveco)
* **Alcoseba, Lemuel Vincent V. III**
* **Densing, Lei Sheldon**
* **Gaviola, Michael Lois Z.**
* **Mendoza, Nathanael Andrew C.**

---

## 🎯 Primary Goal
TechWise makes it easy for anyone—especially beginners who find hardware specs intimidating—to find PC builds, laptops, smartphones, tablets, and peripherals that fit their budget and real-world use case, backed by transparent explanations, compatibility checks, and live local store pricing in Philippine Pesos (`₱`).

---

## ✨ Key Features

* **Deterministic PC Build Configurator & Compatibility Engine (`hardware_db.py`):**  
  Exhaustively scores balanced desktop setups (with optional **Monitor & Peripherals** full sets) and enforces 5 strict physical & electrical rules in Python before recommending anything:
  1. CPU Socket ↔ Motherboard Socket (`AM4`, `AM5`, `LGA1700`)
  2. RAM Standard ↔ Motherboard (`DDR4` vs. `DDR5`)
  3. Motherboard Form Factor ↔ Case Support (`ATX`, `mATX`)
  4. GPU Length ↔ Case Clearance (`mm`)
  5. PSU Wattage Headroom (`(CPU TDP + GPU TDP + 100W) × 1.25`)
* **Live Philippine Store Price Sync (`price_fetcher.py`):**  
  Concurrently queries **Bermor Techzone** (WooCommerce JSON API), **DynaQuest PC**, and **DataBlitz** (Shopify Predictive Search JSON) with a 6-hour cache and `0.50×–1.85×` sanity filtering—automatically rebalancing the build if live prices push over budget.
* **Unified `Sources & live price check` Card (`app.py`):**  
  Attaches clickable store & web links to every PC build and gadget recommendation, highlighting the lowest live in-stock PHP price in green.
* **Hybrid Agentic RAG (`rag_engine.py`):**  
  Combines local **ChromaDB** semantic retrieval (`all-MiniLM-L6-v2` ONNX embeddings) for tech concepts with deterministic Python filtering and parallel **Tavily / DuckDuckGo** web search.
* **Beginner Mode & Interactive Tech Decoder (`app.py`, `techwise_ui.py`):**  
  Allows users to toggle plain-language analogies on/off and explore an interactive jargon decoder (`CPU`, `GPU`, `RAM`, `SSD`, `PSU`, `MOBO`, `VRAM`, `TDP`).
* **Long-Term Memory & Private Session Isolation (`chat_db.py`):**  
  Uses a 10-turn sliding window, older-turn summarization, and cross-chat SQLite recall—isolated per visitor via `uid` (`st.query_params` + browser cookie) with one-click **↻ Retry** support.
* **3-Tier Resilient AI Routing (`techwise_backend.py`):**  
  Routes through **Groq** (fast free tier) → **Google Gemini Native REST API** (automatic model fallback across `404`/`429`/`503`/timeouts) → **Local Smart Fallback** (offline-capable builder + RAG).

---

## 🏗️ System Pipeline

```text
User Prompt + Beginner Mode + Last 10 Turns + Past Chat Context (SQLite)
        │
        ▼
[AI Orchestrator & Guardrails]  (techwise_backend.py)
  Tech-Only Scope Filter → Groq → Gemini REST API → Local Smart Fallback
        │
        ├──► Live Online Search (rag_engine.py + price_fetcher.py)
        │      Parallel PH Store JSON APIs + Tavily / DuckDuckGo
        │
        ├──► Deterministic PC Builder & Rules (hardware_db.py)
        │      Compatibility Validation + 2-Pass Live Price Rebalancing
        │
        └──► Vector RAG (ChromaDB + all-MiniLM-L6-v2)
               Hardware Guides, Jargon, Mobile Gaming & Laptop Advice
        │
        ▼
[Sanitization & UI Output]  (techwise_backend.py + app.py + techwise_ui.py)
  Markdown Cleaner + Source Deduplication + Build & Live Price Cards + SQLite
```

---

## 🛡️ Prompt Engineering & Defenses

* **Tech-Only Scope Guardrail:** Welcomes greetings while politely declining off-topic requests (e.g., recipes, essays, non-tech trivia) in both cloud prompts and offline fallback.
* **Hazardous Repair Refusal:** Blocks dangerous electrical/repair instructions (such as opening a live PSU casing) and directs users to certified technicians.
* **Zero-Trust Tool Grounding:** Compatibility, budget math, and product names are grounded in Python tools and search results rather than LLM memory.
* **Injection & XSS Hardening:** Strips raw HTML/XML `<tool_call>` tags, escapes store titles with `html.escape`, scrubs API keys from error messages, validates `uid` (`^[a-f0-9]{12}$`), and uses parameterized SQLite (`?`) queries.

---

## 📁 Project Structure

```text
TechWise/
├── .streamlit/
│   ├── config.toml              # Dark lime UI theme
│   └── secrets.toml.example     # Safe template for API keys
├── app.py                       # Streamlit pages, chat UI, build & source cards
├── techwise_ui.py               # Custom CSS theme & SVG assets
├── techwise_backend.py          # Groq/Gemini agent, tool calling, memory & fallback
├── hardware_db.py               # PC catalog, compatibility rules & budget optimizer
├── price_fetcher.py             # Concurrent Bermor/DynaQuest/DataBlitz live price fetcher
├── rag_engine.py                # ChromaDB vector RAG + Tavily/DuckDuckGo search
├── chat_db.py                   # Per-user SQLite conversation persistence
├── requirements.txt             # Python dependencies
└── .gitignore                   # Excludes venv, secrets, local DBs & cache
```

---

## 📦 Dependencies (`requirements.txt`)

Make sure **`requirements.txt`** contains the following packages (Python **3.12** recommended):

| Package | Version | Purpose |
| :--- | :--- | :--- |
| `streamlit` | `>=1.40` | Frontend chat UI, custom widgets (`st.pills`), session state, `st.context.cookies`, and `st.iframe` |
| `openai` | `>=1.50` | OpenAI-compatible client SDK used for Groq's inference API |
| `chromadb` | `>=0.5.0` | Local vector database with built-in `all-MiniLM-L6-v2` ONNX embeddings for hardware guides |
| `tavily-python` | `>=0.5.0` | LLM-optimized live web search API for gadgets and reviews |
| `duckduckgo-search` | `>=6.0.0` | Free web search fallback when Tavily is not configured |
| `requests` | `>=2.31.0` | HTTP client for Google Gemini `v1beta` REST API and live PH store JSON endpoints |

*(Standard library modules such as `sqlite3`, `json`, `re`, `html`, `concurrent.futures`, and `uuid` require no separate installation.)*

---

## 🚀 How to Run Locally

### 1. Clone the repository
```bash
git clone https://github.com/nathanaelandrew/TechWise.git
cd TechWise
```

### 2. Create and activate a virtual environment

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```
*(If PowerShell blocks script execution, use Command Prompt and run `venv\Scripts\activate.bat`.)*

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies from `requirements.txt`
```bash
pip install -r requirements.txt
```

### 4. Configure API keys
Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and fill in your free API keys:
```toml
# Primary fast LLM (free tier at console.groq.com/keys)
GROQ_API_KEY = "gsk_your-groq-key"

# Automatic backup LLM (free tier at aistudio.google.com/apikey)
GEMINI_API_KEY = "your-gemini-key"

# Optional Search API (free tier at app.tavily.com — falls back to DuckDuckGo if omitted)
TAVILY_API_KEY = "tvly-your-tavily-key"
```

### 5. Launch the app

**Windows:**
```powershell
streamlit run app.py
```

**macOS / Linux:**
```bash
python -m streamlit run app.py
```

Open **`http://localhost:8501`** in your browser. *(Note: On the very first RAG query, ChromaDB will download its ~80MB local embedding model once; subsequent queries run in milliseconds.)*

---

## 📝 Disclaimer
*TechWise provides hardware estimates and compatibility checks for educational and planning purposes. Always verify final retail prices, promos, and stock availability directly with official stores before purchasing.*