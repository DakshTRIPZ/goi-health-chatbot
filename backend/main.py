# backend/main.py
import os
import re
import json
import pickle
from typing import List, Dict, Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import requests
from bs4 import BeautifulSoup

import faiss
import numpy as np

# === CONFIG ===
WHITELIST = [
    ".gov.in", ".nic.in",
    "mohfw.gov.in", "nhp.gov.in", "pmjay.gov.in", "ncdc.gov.in",
    "nhm.gov.in", "mha.gov.in", "cowin.gov.in", "cdsco.gov.in",
]
SEED_URLS = [
    "https://www.mohfw.gov.in/",
    "https://pmjay.gov.in/",
    "https://www.nhp.gov.in/",
    "https://ncdc.gov.in/",
    "https://www.nhm.gov.in/",
    "https://www.cowin.gov.in/",
    "https://cdsco.gov.in/opencms/opencms/en/Home/",
]
DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
DOCS_DIR = os.path.join(DATA_DIR, "docs")
INDEX_PATH = os.path.join(DATA_DIR, "index.faiss")
META_PATH = os.path.join(DATA_DIR, "meta.pkl")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
EMBED_MODEL = "text-embedding-3-large"
CHAT_MODEL = "gpt-4o-mini"

app = FastAPI(title="GoI Health Chatbot API", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def is_allowed(url: str) -> bool:
    u = url.lower()
    return any(d in u for d in WHITELIST)

def normalize_url(base: str, link: str) -> str:
    try:
        from urllib.parse import urljoin
        return urljoin(base, link)
    except Exception:
        return link

def clean_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "aside"]):
        tag.extract()
    text = re.sub(r"\\s+", " ", soup.get_text(" ").strip())
    return text

import requests as rqs
OPENAI_BASE = "https://api.openai.com/v1"

def embed_texts(texts: List[str]):
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY not set in environment.")
    headers = {"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"}
    payload = {"input": texts, "model": EMBED_MODEL}
    resp = rqs.post(f"{OPENAI_BASE}/embeddings", headers=headers, data=json.dumps(payload), timeout=30)
    if resp.status_code != 200:
        raise RuntimeError(f"Embedding error: {resp.text}")
    data = resp.json()["data"]
    vecs = np.array([d["embedding"] for d in data]).astype("float32")
    return vecs

def chat_with_context(question: str, context: str) -> str:
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY not set in environment.")
    system = (
        "You are a helpful health assistant for India. "
        "Answer only using the provided context extracted strictly from Government of India websites. "
        "If the answer is not in the context, say you don't have sufficient information and suggest visiting the cited GoI sources. "
        "Be concise, safe, and add source footnotes [1], [2] mapping to URLs provided."
    )
    headers = {"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": CHAT_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": f"Question: {question}\\n\\nContext:\\n{context}"},
        ],
        "temperature": 0.2,
    }
    resp = rqs.post(f"{OPENAI_BASE}/chat/completions", headers=headers, data=json.dumps(payload), timeout=30)
    if resp.status_code != 200:
        raise RuntimeError(f"Chat error: {resp.text}")
    return resp.json()["choices"][0]["message"]["content"].strip()

class IndexBundle:
    def __init__(self):
        self.index = None
        self.meta: List[Dict[str, Any]] = []

    def save(self):
        if self.index is None:
            return
        os.makedirs(DATA_DIR, exist_ok=True)
        faiss.write_index(self.index, INDEX_PATH)
        with open(META_PATH, "wb") as f:
            pickle.dump(self.meta, f)

    def load(self):
        if os.path.exists(INDEX_PATH) and os.path.exists(META_PATH):
            self.index = faiss.read_index(INDEX_PATH)
            with open(META_PATH, "rb") as f:
                self.meta = pickle.load(f)
            return True
        return False

BUNDLE = IndexBundle()
BUNDLE.load()

class IngestRequest(BaseModel):
    urls: List[str] | None = None
    max_pages: int = 40

@app.post("/ingest")
def ingest(req: IngestRequest):
    urls = req.urls or SEED_URLS
    os.makedirs(DOCS_DIR, exist_ok=True)

    seen = set()
    queue = list(urls)
    pages = []

    while queue and len(pages) < req.max_pages:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        if not is_allowed(url):
            continue
        try:
            resp = requests.get(url, timeout=20)
            if resp.status_code != 200:
                continue
            text = clean_text(resp.text)
            if not text or len(text) < 200:
                continue
            pages.append({"url": url, "text": text[:200000]})
            soup = BeautifulSoup(resp.text, "html.parser")
            host = re.search(r"https?://([^/]+)/?", url)
            host = host.group(1) if host else None
            for a in soup.find_all("a", href=True):
                link = normalize_url(url, a["href"]).split("#")[0]
                if host and (host in link) and is_allowed(link) and link not in seen:
                    if len(queue) + len(pages) < req.max_pages:
                        queue.append(link)
        except Exception:
            continue

    chunks, metas = [], []
    CHUNK_SIZE = 650
    OVERLAP = 80

    for p in pages:
        text = p["text"]
        url = p["url"]
        for i in range(0, len(text), CHUNK_SIZE - OVERLAP):
            chunk = text[i:i + CHUNK_SIZE]
            if len(chunk) < 120:
                continue
            chunks.append(chunk)
            metas.append({"url": url, "i": i})

    if not chunks:
        raise HTTPException(status_code=400, detail="No chunks to index.")

    vecs = embed_texts(chunks)
    dim = vecs.shape[1]
    index = faiss.IndexFlatIP(dim)
    faiss.normalize_L2(vecs)
    index.add(vecs)

    BUNDLE.index = index
    BUNDLE.meta = [{**m, "text": c} for m, c in zip(metas, chunks)]
    BUNDLE.save()

    return {"pages_indexed": len(pages), "chunks": len(chunks)}

class AskRequest(BaseModel):
    question: str
    top_k: int = 6

@app.post("/ask")
def ask(req: AskRequest):
    if not BUNDLE.index or not BUNDLE.meta:
        loaded = BUNDLE.load()
        if not loaded:
            raise HTTPException(status_code=400, detail="Index not built. Call /ingest first.")

    q_vec = embed_texts([req.question])
    faiss.normalize_L2(q_vec)
    D, I = BUNDLE.index.search(q_vec, req.top_k)

    hits = [BUNDLE.meta[i] for i in I[0] if 0 <= i < len(BUNDLE.meta)]

    sources = {}
    numbered = []
    src_counter = 1
    for h in hits:
        url = h["url"]
        if url not in sources:
            sources[url] = src_counter
            src_counter += 1
        n = sources[url]
        excerpt = h["text"][:500]
        numbered.append(f"[{n}] {url}\\nExcerpt: {excerpt}\\n")

    context = "\\n\\n".join(numbered)
    answer = chat_with_context(req.question, context)

    src_map = sorted([(n, u) for u, n in sources.items()], key=lambda x: x[0])
    return {"answer": answer, "sources": [{"n": n, "url": u} for n, u in src_map]}

@app.get("/")
def root():
    return {"ok": True, "message": "GoI Health Chatbot API"}