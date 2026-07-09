"""Central configuration for the Disaster Relief Resource Allocation Agent."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"
CACHE_DIR = BASE_DIR / ".cache"

# --- LLM (Ollama) ---
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "ollama/llama3.1:8b")
LLM_TEMPERATURE = 0.2          # low temperature -> fewer hallucinations

# --- Crew ---
# "hierarchical" (spec default) or "sequential" (fallback if the local model
# struggles with hierarchical delegation/function-calling).
CREW_PROCESS = os.getenv("CREW_PROCESS", "hierarchical")

# --- Data ---
RESOURCES_PATH = DATA_DIR / "resources.json"
NEEDS_PATH = DATA_DIR / "needs.json"
SURVIVAL_GUIDE_PATH = DATA_DIR / "Disaster survival guide.pdf"
# Structured, curated version of the guide (preferred RAG source when present)
GUIDE_MD_PATH = DATA_DIR / "survival_guide.md"
# Additional grounding sources
TWEETS_PATH = DATA_DIR / "disaster_tweets_sample.csv"
HUBS_PATH = DATA_DIR / "hubs.csv"
CRISIS_QA_PATH = DATA_DIR / "crisis_qa.md"
RUMOR_WATCH_PATH = DATA_DIR / "rumor_watch.md"
# Vector store (ChromaDB, persistent)
CHROMA_DIR = CACHE_DIR / "chroma"
CHROMA_COLLECTION = "relief_kb"

# --- RAG ---
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
RAG_TOP_K = 4
RAG_MIN_SIMILARITY = 0.30      # guardrail: drop weakly-related chunks
SEMANTIC_BREAKPOINT_PERCENTILE = 80   # split where sentence similarity drops
MAX_CHUNK_CHARS = 1400
MIN_CHUNK_CHARS = 200

# --- Conversation ---
CRITICAL_SLOTS = ["location", "resource_type", "quantity", "urgency"]
MAX_HISTORY_TURNS = 20   # 10 full exchanges of in-conversation context

LOG_DIR.mkdir(exist_ok=True)
CACHE_DIR.mkdir(exist_ok=True)
