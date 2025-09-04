Backend (FastAPI) for GoI Health Chatbot.

Setup:
1. Python 3.10+
2. Create venv: python -m venv .venv && source .venv/bin/activate
3. pip install -r requirements.txt
4. Set OPENAI_API_KEY environment variable
5. Start: uvicorn main:app --reload --port 8000

Endpoints:
- POST /ingest { "max_pages": 50 }  -> builds FAISS index from seeded GoI sites
- POST /ask { "question": "..." }  -> returns answer + sources