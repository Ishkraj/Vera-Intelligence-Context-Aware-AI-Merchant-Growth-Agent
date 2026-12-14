# Deployment & Operations Guide

## Environment Variables

Copy `.env.example` to `.env`:

| Variable | Required | Default | Description |
|---|---|---|---|
| `LLM_PROVIDER` | No | `openai` | `openai`, `anthropic`, `gemini`, `deepseek`, `groq`, `openrouter`, or `ollama` |
| `LLM_API_KEY` | No | `""` | Leave blank to run in deterministic offline mode |
| `LLM_MODEL` | No | `gpt-4o-mini` | Model identifier for the chosen provider |
| `LLM_TIMEOUT_SECONDS` | No | `12` | Per-request LLM timeout (must stay well below 30s judge limit) |
| `LLM_MAX_RETRIES` | No | `1` | Bounded retries before fallback |
| `PORT` | No | `8080` | HTTP server port |

## Local Development

```bash
# Backend
pip install -r requirements.txt
python dataset/generate_dataset.py --seed-dir dataset --out dataset/expanded
uvicorn bot:app --host 0.0.0.0 --port 8080

# Frontend (separate terminal, optional for live HMR)
cd frontend && npm install && npm run dev
```

## Production Build & Docker

```bash
# Build frontend static assets served directly by FastAPI
cd frontend && npm run build && cd ..

# Or run full multi-stage container
docker compose up --build -d
```

## Deploying Publicly (Render / Railway / Fly.io)

1. Push the repository to GitHub (excluding `.env` and `dataset/expanded/` which `Dockerfile` regenerates at build time).
2. On **Render**: create a Blueprint / Web Service from `render.yaml`, set `LLM_API_KEY` if desired, and configure `healthCheckPath: /v1/healthz`.
3. **Worker State Consistency**: Run with a single worker (`--workers 1`, default in `Dockerfile` and `CMD`) because `official_store` holds judge contexts in-memory per the challenge contract.
4. **Cold Starts & Sleeping**: On free/hobby tiers that sleep after inactivity, warm the URL with `GET /v1/healthz` before submitting to the magicpin challenge portal, or use an always-on starter instance during the evaluation window.
5. Verify your deployed URL returns HTTP `200` on `/v1/healthz` and `/v1/metadata` before entering it in the submission form.
