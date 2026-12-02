# DocChat — Zero-Login Multimodal Knowledge & Document Q&A

Drop a PDF, paste a URL or raw text, attach images — then ask questions in **English, हिंदी or Hinglish**
and get grounded answers with page-level citations. React (Vite + Tailwind v4) → FastAPI (MCP client + agent)
→ MCP server (RAG + Vision tools) → ChromaDB + OpenAI (`gpt-4o-mini`, `text-embedding-3-small`).

---

## Part 1 — Architecture

```
┌──────────────────────────────────────────────────────────────────────────────────────────┐
│  BROWSER  ·  React + Vite + Tailwind v4                (no login: random X-Session-Id in   │
│                                                          localStorage → isolated workspace)│
│  ┌──────────────┐ ┌──────────────────────────┐ ┌──────────────────────────────────────┐  │
│  │ Sources      │ │ Unified Drop & Paste box │ │ Chat thread                          │  │
│  │ sidebar      │ │ PDF · URL(s) · raw text  │ │  [MCP badges] answer [1][2] ▸Sources │  │
│  └──────────────┘ └──────────────────────────┘ │ Language pill: Auto|EN|हिंदी|Hinglish │  │
│                                                 │ Composer (paste/drop images)         │  │
└───────────────┬───────────────────────────────┴──────────────────────────┬───────────┘
                │ REST (multipart / JSON)                                    │ POST /api/chat
                │ /api/ingest/{pdf,url,text} /api/upload/image /api/sources  │ ← SSE stream:
                ▼                                                            ▼   tool_start/tool_end/
┌──────────────────────────────────────────────────────────────────────────────────────────┐ citations/token/done
│  FASTAPI BACKEND  (app/api/main.py)                                                        │
│                                                                                            │
│   ┌────────────────────────────────┐        ┌──────────────────────────────────────────┐  │
│   │ Cross-lingual ChatAgent        │ tools  │ MCPToolClient (app/agent/mcp_client.py)  │  │
│   │ (app/agent/agent.py)           │◀──────▶│  • spawns MCP server over stdio once      │  │
│   │ • language policy prompt       │ schema │  • list_tools → OpenAI function schemas   │  │
│   │ • OpenAI tool-calling loop     │        │  • hides+injects session_id               │  │
│   │ • citation registry [n]        │        │  • call_tool(name, args)                  │  │
│   │ • streams tokens/badges (SSE)  │        └───────────────────┬──────────────────────┘  │
│   └───────────────┬────────────────┘                            │ JSON-RPC over stdio       │
└───────────────────┼─────────────────────────────────────────────┼──────────────────────────┘
                    │ chat.completions (stream, tools)            ▼
                    │                      ┌──────────────────────────────────────────────────┐
                    │                      │  MCP SERVER  (app/mcp_server/server.py, FastMCP) │
                    │                      │  LLM tools:  search_knowledge_base(query)        │
                    │                      │              ingest_url_source(url)              │
                    │                      │              analyze_visual(image_path, question)│
                    │                      │  App tools:  ingest_pdf_file · ingest_raw_text   │
                    │                      │              list_sources · delete_source · clear│
                    │                      │ ┌──────────────────────────────────────────────┐ │
                    │                      │ │ Phase-1 pipeline (app/indexer/pipeline.py)    │ │
                    │                      │ │ PDF → PyMuPDF text/page ─┐                    │ │
                    │                      │ │     → images/diagrams → Vision summary ─┐    │ │
                    │                      │ │ URL → trafilatura / BS4 ─┤               │    │ │
                    │                      │ │ Text ────────────────────┴→ chunk 800/150 ┴→ embed → Chroma
                    │                      │ │ Search: query → hi/hinglish→EN + variants │ │
                    │                      │ │         → multi-query kNN → RRF → top-k   │ │
                    │                      │ └───────────────┬───────────────────────────┘ │
                    │                      └─────────────────┼───────────────┬─────────────┘
                    ▼                                        ▼               ▼
        ┌──────────────────────────────────┐   ┌────────────────────┐  ┌────────────────────────┐
        │ OpenAI API                       │◀──│ (embeddings,       │  │ ChromaDB (persistent)  │
        │ gpt-4o-mini  chat + vision       │   │  vision, query     │  │ collection per session │
        │ text-embedding-3-small           │   │  expansion)        │  │ data/chroma            │
        └──────────────────────────────────┘   └────────────────────┘  │ + data/uploads, images │
                                                                       └────────────────────────┘
```

**Request flow for a question** (e.g. Hindi question over an English PDF):

1. UI `POST /api/chat {message, language, history, image_paths}` with `X-Session-Id`.
2. Agent builds system prompt with the language rule and attaches any images (Vision input).
3. `gpt-4o-mini` decides to call `search_knowledge_base("मल्टी-हेड अटेंशन क्या है?")` → UI shows an **MCP badge**.
4. MCP server translates/expands → `["मल्टी-हेड…", "What is multi-head attention?", "multi-head attention mechanism", …]`,
   embeds all, queries Chroma, fuses rankings (RRF), returns chunks with `source_name / page_number / chunk_type / image_path`.
5. Agent numbers the chunks `[1]…[n]`, emits a `citations` event, feeds them to the model.
6. Model may call `analyze_visual(image_path, …)` for a retrieved diagram, then streams the answer in Hindi with
   technical terms preserved and `[n]` citations → rendered as clickable chips + collapsible source cards.

Design decisions:

- **All ChromaDB access happens inside the MCP server process**, so only one process writes to the database and the two processes never contend for its lock. FastAPI is a pure MCP client.
- **`session_id` is hidden from the LLM**: it's stripped from the tool JSON-schema and injected by the agent, so a prompt-injected document can't make the model read another session's collection.
- **Cross-lingual retrieval happens in the tool**: every MCP client (including Claude Desktop or MCP Inspector) gets Hindi/Hinglish→English search, not just this app.
- **Charts drawn as vectors** have no raster image to extract, so pages with many drawing ops are rendered to PNG and described by Vision.

---

## Part 2 — Folder structure

```
doc_chatbox/
├── README.md
├── run_backend.sh  run_frontend.sh
├── backend/
│   ├── requirements.txt
│   ├── .env.example                 → copy to .env, set OPENAI_API_KEY
│   ├── data/                        (created at runtime: chroma/, uploads/<sid>/, images/<sid>/)
│   └── app/
│       ├── core/
│       │   ├── config.py            env + paths + tunables
│       │   ├── llm.py               AsyncOpenAI, batched embeddings, Vision describe_image()
│       │   └── security.py          session-id / path-traversal / SSRF guards
│       ├── ingestion/               ── Phase 1
│       │   ├── chunker.py           recursive splitter 800/150 (Devanagari-aware)
│       │   ├── pdf_loader.py        PyMuPDF: page text, embedded images, vector-diagram renders
│       │   └── web_loader.py        httpx + trafilatura (BS4 fallback); PDF links → PDF pipeline
│       ├── indexer/
│       │   ├── vector_store.py      ChromaDB collection-per-session
│       │   └── pipeline.py          ingest_pdf / ingest_url / ingest_text / cross-lingual search
│       ├── mcp_server/              ── Phase 2
│       │   └── server.py            FastMCP tools (stdio | sse | streamable-http)
│       ├── agent/                   ── Phase 3
│       │   ├── mcp_client.py        stdio MCP client → OpenAI tool schemas
│       │   ├── prompts.py           system prompt + language policies
│       │   └── agent.py             streaming tool-calling loop, citation registry
│       └── api/
│           └── main.py              FastAPI routes + SSE
└── frontend/                        ── Phase 4
    ├── package.json  vite.config.js  index.html
    └── src/
        ├── main.jsx  App.jsx  index.css
        ├── lib/api.js               session id, REST + SSE parser
        ├── hooks/useTheme.js
        └── components/
            ├── Header.jsx           logo · New · theme toggle
            ├── SourceDropCard.jsx   unified PDF/URL/text drop & paste box
            ├── SourcesSidebar.jsx   indexed sources + skeleton rows while indexing
            ├── LanguagePill.jsx     Auto | English | हिंदी | Hinglish
            ├── Composer.jsx         chat input, image paste/drop/attach
            ├── Message.jsx          markdown answer, [n] chips, skeleton
            ├── ToolBadges.jsx       MCP tool badges (running/done/error)
            └── Citations.jsx        collapsible source cards (page, thumbnail, link)
```

---

## UI layout blueprint

```
LANDING (no sources, no messages)                 WORKSPACE
┌───────────────────────────────────────────┐    ┌──────────────────────────────────────────────────┐
│ ◆ DocChat                          [☾]    │    │ ◆ DocChat                           [+New] [☾]   │
│                                           │    ├────────────┬─────────────────────────────────────┤
│     Ask anything about your documents     │    │ SOURCES  2 │            ┌──────────────────────┐ │
│  Drop a PDF, paste a link or text …       │    │ ┌────────┐ │            │ user question      ▌ │ │
│ ┌───────────────────────────────────────┐ │    │ │add URL │ │            └──────────────────────┘ │
│ │ ┌───────────────────────────────────┐ │ │    │ │/PDF  ➜ │ │ ◆ [MCP 🔍 Searched KB ✓ 6 passages] │
│ │ │ ⇪  Drag & drop a PDF              │ │ │    │ └────────┘ │   [MCP 👁 Analyzed visual ✓]         │
│ │ └───────────────────────────────────┘ │ │    │ 📄 paper.pdf│   Answer text with chips [1] [2] …  │
│ │ ┌───────────────────────────────────┐ │ │    │  15p · 64ch │   (shimmer skeleton while waiting)  │
│ │ │ Paste URL or raw text…  [Add URL➜]│ │ │    │ 🌐 MCP spec │   (①② 2 sources ▾)                  │
│ │ └───────────────────────────────────┘ │ │    │ ░░ indexing │   ┌─────────────┐┌─────────────┐   │
│ └───────────────────────────────────────┘ │    │  skeleton   │   │1 paper p.4  ││2 paper p.4 🖼│   │
│  ✓ citations   ✓ diagrams   ✓ हिंदी⇄EN     │    │            │   │snippet…     ││thumb+desc…  │   │
│                                           │    │            │   └─────────────┘└─────────────┘   │
│   [Auto (Match user)|English|हिंदी|Hinglish]│    │            │  [Auto|English|हिंदी|Hinglish]       │
│ ┌───────────────────────────────────────┐ │    │            │ ┌─────────────────────────────────┐ │
│ │ 🖼  …or just ask / paste an image  (↑) │ │    │            │ │🖼 Ask in English, हिंदी…       (↑)│ │
│ └───────────────────────────────────────┘ │    │            │ └─────────────────────────────────┘ │
└───────────────────────────────────────────┘    └────────────┴─────────────────────────────────────┘
```

Glassmorphic cards (`.glass` = translucent bg + backdrop-blur + hairline border), gradient glow background,
Inter + Noto Sans Devanagari typography, shimmer skeletons, dark/light toggle (persisted, follows OS by default).

---

## Part 3 — Running it

Prerequisites: Python ≥ 3.10, Node ≥ 18.

```bash
# 1) Backend  (FastAPI on :8000 – it spawns the MCP server automatically)
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # put your real OPENAI_API_KEY here
uvicorn app.api.main:app --reload --reload-dir app --port 8000

# 2) Frontend (Vite on :5173, proxies /api → :8000)
cd frontend
npm install
npm run dev
# open http://localhost:5173
```

Or simply `./run_backend.sh` and `./run_frontend.sh` in two terminals.

### Use the MCP server on its own

```bash
cd backend
python -m app.mcp_server.server                                  # stdio
python -m app.mcp_server.server --transport streamable-http --port 8765
npx @modelcontextprotocol/inspector .venv/bin/python -m app.mcp_server.server   # browse tools
```

Every tool takes an optional `session_id` (alphanumeric, 8–48 chars) that selects the knowledge base.

### API reference

| Method | Path | Body | Notes |
|---|---|---|---|
| POST | `/api/ingest/pdf` | multipart `file` | text chunks + Vision-described diagrams |
| POST | `/api/ingest/url` | `{url}` | HTML articles or direct PDF links |
| POST | `/api/ingest/text` | `{text, title?}` | |
| POST | `/api/upload/image` | multipart `file` | returns `image_path` for chat |
| POST | `/api/chat` | `{message, language, history, image_paths}` | SSE stream |
| GET | `/api/sources` · DELETE `/api/sources/{id}` · DELETE `/api/session` | | |
| GET | `/api/files/{path}` | | serves extracted diagrams / uploads |

All requests carry header `X-Session-Id`.

### Using a Gemini key instead of OpenAI

In `backend/.env` set `GEMINI_API_KEY=<your key>` and `LLM_PROVIDER=gemini`. The app then talks to
Gemini's OpenAI-compatible endpoint (`generativelanguage.googleapis.com/v1beta/openai/`) with
`gemini-3.5-flash-lite` (chat + vision; `gemini-2.5-flash` is no longer offered to new API keys) and `gemini-embedding-001` (embeddings). You can override these with `CHAT_MODEL` / `EMBED_MODEL`.
Each embedding model gets its own ChromaDB collection, so switching providers never mixes vector sizes. Re-add your sources after switching.
`.env` overrides variables already exported in your shell.

### Notes & limits

- **mcp SDK 1.x and 2.x both work.** v2 renamed `FastMCP` to `MCPServer` and switched tool fields to snake_case; the code handles both.
- **Scanned PDFs** (image-only pages): each page image is described by Vision, but this is not full OCR. For heavy scanned content, add Tesseract or `page.get_textpage_ocr()`.
- **PDF ingestion cost:** one Vision call per figure (capped by `MAX_IMAGES_PER_PDF`, default 40).
- **Query expansion** adds one small `gpt-4o-mini` call per search (`QUERY_EXPANSION=false` to disable).
- **Zero-login is not authentication.** Anyone who has a session id can use that workspace. Put the app behind a reverse proxy with rate limiting before exposing it publicly, because it spends your OpenAI credit.
- **URL ingestion refuses private/internal addresses**, including after redirects (SSRF guard). Set `ALLOW_PRIVATE_URLS=true` only for local testing.
