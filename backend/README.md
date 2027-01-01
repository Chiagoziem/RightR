# RightR backend

## Health check

1. Copy env files and start Postgres from the repo root:

   ```bash
   cp .env.example .env
   cp backend/.env.example backend/.env
   docker compose up -d
   ```

2. Install dependencies and run the API from `backend/`:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   uvicorn app.main:app --reload --port 8000
   ```

3. `GET /health` should return Postgres connectivity and the `pgvector` extension:

   ```bash
   curl http://localhost:8000/health
   ```
