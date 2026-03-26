# Render deployment

This project serves **API + MCP tool bridge + Chat UI** from one FastAPI app.

## What you get after deploy

- **UI**: `/ui/`
- **Health check**: `/healthz`
- **Tool list**: `/tools`
- **Tool invoke**: `/tools/{tool_name}`
- **Chat API**: `/api/chat`

## Deploy steps (Render)

1. Push this repo to GitHub (Render deploys from a git repo).
2. In Render, create a **New → Blueprint** and select your repo.
   - Render will read `render.yaml`.
3. In the created service → **Environment**, set:
   - **`OPENROUTER_API_KEY`**: your real key from `https://openrouter.ai/keys`
   - **`MAZELTOV_API_BASE_URL`**: your backend API origin (no trailing slash)
   - (Optional) **`MAZELTOV_API_ACCESS_TOKEN`** if you want default authenticated tools
4. Deploy.

After deploy, open:

- `https://<your-service>.onrender.com/ui/`

## Notes

- The UI renders Markdown and images. Images must be publicly accessible URLs.
- `MCP_HTTP_BASE` is only needed for the terminal CLI (`python run.py`). The web UI uses the same origin automatically.

