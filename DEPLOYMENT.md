# Deploying SUTRAM Forensic Intelligence Platform

This repository is packaged as a single multi-stage Docker container that builds the React/Vite dashboard and serves both the UI and the FastAPI backend on `${PORT:-8000}`.

## 1. Render (Free Tier — Easiest)

1. Push this folder to a GitHub repository.
2. Open [Render](https://render.com) → **New** → **Blueprint**, connect your repository, and Render will automatically read `render.yaml`.
3. (Optional) Add `ANTHROPIC_API_KEY` in the Render environment settings to enable LLM-written summaries; without it, the offline template summarizer runs automatically.
4. Once live, open the URL and click **Load Sample Case** to verify the five-phase pipeline immediately.

## 2. Hugging Face Spaces (Free Docker Space)

1. Create a new Space on [Hugging Face Spaces](https://huggingface.co/spaces) with **SDK: Docker** (Blank template).
2. Upload all files from this folder (or push via Git) to the Space repository.
3. Add a Space variable `PORT=7860` (or set `app_port: 8000` in the Space `README.md` YAML frontmatter).
4. The container runs as non-root UID `1000`, which matches Hugging Face Spaces requirements out of the box.

## 3. Railway

1. Push this folder to GitHub.
2. Open [Railway](https://railway.app) → **New Project** → **Deploy from GitHub Repo**.
3. Railway automatically detects `railway.toml` and `Dockerfile`, builds the image, and wires `/api/health`.

## 4. Fly.io (Persistent Disk)

```bash
fly launch --copy-config --no-deploy
fly volumes create sutram_data --region bom --size 1
fly deploy
```

## 5. Self-Hosted Docker Compose

```bash
cp .env.example .env
docker compose up -d --build
```

The app will be available at `http://localhost:8000` with persistent case storage under `./data`.
