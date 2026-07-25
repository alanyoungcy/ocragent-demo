# Capco Agentic Document Processing

Demo UI for OCR parse → schema extract → document chat, built for Wealth & Asset Management showcases.

Stack: **Next.js** UI · **FastAPI** API · **Landing AI ADE** *or* **DeepSeek-OCR** + **LangGraph** · **uv** for Python.

## Quick start

1. Copy env and set keys (never commit `.env`):

```bash
cp .env.example .env
```

2. Choose a provider in `.env`:

### Option A — Landing AI ADE (default)

```env
DOCUMENT_PROVIDER=ade
VISION_AGENT_API_KEY=…
OPENAI_API_KEY=…
```

### Option B — DeepSeek-OCR local (MPS) + LLM agent (ADE-independent)

```env
DOCUMENT_PROVIDER=deepseek
DEEPSEEK_OCR_MODEL=deepseek-ai/DeepSeek-OCR
DEEPSEEK_OCR_DEVICE=mps
OPENAI_API_KEY=…
OPENAI_BASE_URL=…   # orchestration LLM (extract / validate / chat)
OPENAI_MODEL=gpt-4o-mini
```

The OCR model is loaded **in-process** with Hugging Face Transformers on Apple Silicon,
following [DeepSeekOCR-Cli](https://github.com/benedict2310/DeepSeekOCR-Cli) MPS patterns.

Pinned for Mac: `transformers==4.46.3` (use Python **3.12** — see `.python-version`). First parse downloads HF weights (~8GB) into `HF_HOME`.

3. Drop sample PDFs into `raw/` (gitignored — local test data only).

4. Start both services:

```bash
./scripts/dev.sh
```

- UI: http://localhost:3000  
- API: http://localhost:8000/api/health  
- Config: http://localhost:8000/api/config  

Requires [uv](https://docs.astral.sh/uv/) and Node.js/npm.

**After changing `DOCUMENT_PROVIDER`:** restart `./scripts/dev.sh` and hard-refresh the browser. Uvicorn does not reload `.env` automatically.

## Architecture

High-level services and how the UI talks to the API and document backends.

```mermaid
flowchart TB
  subgraph Client["Browser"]
    UI["Next.js Workspace<br/>Parse · Extract · Chat · PDF overlays"]
  end

  subgraph API["FastAPI :8000"]
    Routes["/api/documents · /parse · /extract · /chat · /config"]
    Jobs["Background jobs<br/>capco-doc thread pool"]
    Session["In-memory session store<br/>+ output/ sidecars"]
    Factory["get_document_backend()"]
  end

  subgraph Providers["Document providers"]
    ADE["AdeBackend<br/>Landing AI ADE"]
    DS["DeepseekBackend<br/>Local HF DeepSeek-OCR"]
  end

  subgraph LLM["Orchestration LLM"]
    LG["LangGraph / LangChain<br/>extract · validate · chat"]
  end

  UI -->|HTTP JSON| Routes
  Routes --> Session
  Routes --> Jobs
  Jobs --> Factory
  Factory -->|DOCUMENT_PROVIDER=ade| ADE
  Factory -->|DOCUMENT_PROVIDER=deepseek| DS
  Jobs --> LG
  ADE -.->|HTTP| LandingAI["Landing AI cloud"]
  DS -.->|MPS/CPU| HF["Hugging Face weights<br/>HF_HOME"]
  LG -.->|OpenAI-compatible| LLMAPI["OPENAI_BASE_URL"]
```

## System data flow

End-to-end path for a document through parse, extract, and chat. Parse is progressive (page-by-page); extract reuses a saved parse when present.

```mermaid
sequenceDiagram
  participant U as User (UI)
  participant A as FastAPI
  participant J as Doc worker thread
  participant B as Backend (ADE / DeepSeek)
  participant D as output/ sidecars

  U->>A: POST /documents/{id}/parse
  A->>A: Lock doc · status=parsing
  A-->>U: 202-style payload (busy)
  A->>J: start_parse_job

  loop Each page (DeepSeek) / one shot (ADE)
    J->>B: OCR / parse
    B-->>J: markdown + regions
    J->>D: Write _parse.md · _regions.json · _grounded.mmd
    J->>A: Update session (pages_done)
    U->>A: GET /documents/{id} (poll)
    A-->>U: Partial markdown + boxes
  end

  J->>A: status=ready
  U->>A: POST /documents/{id}/extract
  alt Parse already on disk / session
    A->>J: extract only (reuse markdown)
  else No parse yet
    A->>J: parse then extract
  end
  J->>D: Write _extraction.json
  A-->>U: Structured fields + notes

  U->>A: POST /documents/{id}/chat
  A->>J: Grounded Q&A on markdown / fields
  A-->>U: Answer + history
```

## Component diagram

Main code modules and responsibilities.

```mermaid
flowchart LR
  subgraph Web["web/"]
    WS["Workspace.tsx"]
    PV["DocumentViewer<br/>PDF.js overlays"]
    PP["ParsePanel<br/>Markdown + HTML tables"]
    EP["ExtractPanel"]
    CP["ChatPanel"]
  end

  subgraph Src["src/"]
    Main["api/main.py"]
    Jobs["api/jobs.py"]
    Persist["api/persist.py"]
    Pipe["agents/pipeline.py"]
    Fac["backends/factory.py"]
    AdeB["backends/ade.py"]
    DsB["backends/deepseek.py"]
    Ocr["ocr/deepseek_client.py"]
    Reg["ocr/deepseek_regions.py"]
    AdeC["ade/client.py"]
    LLM["agents/llm_extraction.py"]
  end

  WS --> PV
  WS --> PP
  WS --> EP
  WS --> CP
  WS -->|fetch| Main
  Main --> Jobs
  Jobs --> Pipe
  Pipe --> Fac
  Fac --> AdeB
  Fac --> DsB
  AdeB --> AdeC
  DsB --> Ocr
  Ocr --> Reg
  Jobs --> Persist
  DsB --> LLM
```

## Demo flow

1. Open the UI — PDFs you place in `raw/` are listed automatically.
2. Select a statement (or upload your own).
3. **Parse** — OCR → Markdown + grounded regions (page-by-page for DeepSeek). You can switch files while one doc is locked.
4. **Extract** — schema → structured JSON + validation notes (reuses parse when available).
5. **Chat** — ask e.g. “What is the closing market value?”

## CLI (optional)

```bash
uv sync
uv run python main.py list-docs
uv run python main.py extract Brokerage_March2021.pdf --schema schemas/brokerage_statement.json
uv run python main.py chat "List documents"
```

## Project layout

| Path | Role |
|------|------|
| `scripts/dev.sh` | Starts API + Next.js together |
| `src/api/` | FastAPI routes, jobs, session, sidecars |
| `src/backends/` | ADE / DeepSeek provider adapters |
| `src/ocr/` | Local DeepSeek-OCR (Transformers + MPS) |
| `src/ade/`, `src/agents/` | ADE client + LangGraph agents |
| `prompts/` | Customizable extract/validate agent prompts |
| `web/` | Next.js Capco-branded workspace |
| `schemas/` | Extraction JSON schemas |
| `raw/` | Input PDFs (**local only**, gitignored) |
| `output/` | Parse/extract sidecars (**local only**, gitignored) |

## Security notes

- Copy `.env.example` → `.env`. **Do not commit** `.env`, `.env.local`, or API keys.
- `raw/` and `output/` are gitignored (test PDFs and generated artifacts).
- `GET /api/config` exposes provider labels only — never secrets.

## API overview

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/config` | Active provider + model labels (no secrets) |
| GET | `/api/documents` | List documents |
| POST | `/api/documents` | Upload |
| POST | `/api/documents/{id}/parse` | Start async OCR parse |
| POST | `/api/documents/{id}/extract` | Start async extract (parse-first if needed) |
| POST | `/api/documents/{id}/chat` | Grounded Q&A |
| GET | `/api/schemas` | List schemas |
