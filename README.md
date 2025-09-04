GoI Health Chatbot — Hackathon Pack

Contents:
- backend/: FastAPI backend with ingestion + FAISS + OpenAI RAG
- frontend/: React (Vite) chat UI

Important:
- You must set OPENAI_API_KEY in environment for embeddings & chat.
- The ingest endpoint crawls only whitelisted GoI domains.
- This package is a demo/prototype for hackathon use. Verify production constraints (rate limits, CORS, security) before deploying live.

Quickstart:
- Backend:
    cd backend
    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    export OPENAI_API_KEY=your_key
    uvicorn main:app --reload --port 8000

- Frontend:
    cd frontend
    npm install
    cp .env.example .env
    npm run dev