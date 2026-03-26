# ai-tooling-mcp-server

FastAPI-based **MCP tool bridge + OpenRouter agent + Chat UI**.

## Run locally

1. Install deps:

```bash
pip install -r requirements.txt
```

2. Configure `.env` (copy from `.env.example`):

- `OPENROUTER_API_KEY`
- `MAZELTOV_API_BASE_URL`

3. Start server (API + UI):

```bash
python main.py --mode http --host 127.0.0.1 --port 8765
```

Open:
- UI: `http://127.0.0.1:8765/ui/`
- Health: `http://127.0.0.1:8765/healthz`

## Deploy (Render)

See `RENDER_DEPLOY.md` and `render.yaml`.

