"""Multi-source RAG knowledge base backed by ChromaDB.

Vector store: ChromaDB (persistent local vector database at .cache/chroma),
cosine space, with sentence-transformer embeddings computed locally.

Grounding sources (each document carries a `source` tag for filtered search):
  - "guide"          data/survival_guide.md — curated NDMA survival guide with
                     real sections/pages (falls back to raw PDF extraction).
                     Semantic breakpoint chunking: sentences are embedded and
                     text splits where cosine similarity between consecutive
                     sentences drops below a percentile — where meaning shifts —
                     never at fixed sizes.
  - "field_reports"  data/disaster_tweets_sample.csv — disaster-relevant tweets
                     (target==1 only) as ground-level situation reports.
  - "hubs"           data/hubs.csv — relief hub network (also available as a
                     structured lookup tool).
  - "crisis_qa"      data/crisis_qa.md — curated appropriate responses to
                     crisis-situation questions (one doc per Q&A).
  - "rumor_watch"    data/rumor_watch.md — registry of known fake-news
                     patterns (landslide/fire/earthquake/flood warnings);
                     used to flag and correct misinformation, never as fact.

The index rebuilds automatically when any source file changes (fingerprint).
"""
import csv
import hashlib
import re
import time

import config

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9•\-])")


class KnowledgeBase:
    def __init__(self, obs=None):
        # Heavy ML deps load only when the KB is first built (first chat turn).
        import chromadb
        import numpy as np
        from sentence_transformers import SentenceTransformer

        self._np = np
        self.obs = obs
        self.model = SentenceTransformer(config.EMBEDDING_MODEL)
        self.client = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
        self.col = None
        self._build_index()

    # --------------------------------------------------- semantic chunking
    @staticmethod
    def _sentences(text: str) -> list[str]:
        raw = _SENTENCE_SPLIT.split(text.replace("\n", " "))
        return [s.strip() for s in raw if len(s.strip()) > 15]

    def _semantic_split(self, text: str) -> list[str]:
        """Breakpoint semantic chunking for long passages."""
        sents = self._sentences(text)
        if len(sents) <= 1:
            return [text] if text.strip() else []
        emb = self.model.encode(sents, normalize_embeddings=True)
        sims = self._np.sum(emb[:-1] * emb[1:], axis=1)
        threshold = self._np.percentile(sims, 100 - config.SEMANTIC_BREAKPOINT_PERCENTILE)
        breakpoints = {i for i, s in enumerate(sims) if s < threshold}

        chunks, current = [], []
        for i, sent in enumerate(sents):
            current.append(sent)
            size = sum(len(s) for s in current)
            if (i in breakpoints and size >= config.MIN_CHUNK_CHARS) \
                    or size >= config.MAX_CHUNK_CHARS:
                chunks.append(" ".join(current))
                current = []
        if current:
            chunks.append(" ".join(current))
        return chunks

    # ------------------------------------------------------------- sources
    def _guide_docs(self) -> list[dict]:
        docs = []
        if config.GUIDE_MD_PATH.exists():
            text = config.GUIDE_MD_PATH.read_text(encoding="utf-8")
            section, page, buff = "Survival Guide", 0, []

            def flush():
                body = "\n".join(buff).strip()
                buff.clear()
                if not body:
                    return
                parts = ([body] if len(body) <= config.MAX_CHUNK_CHARS
                         else self._semantic_split(body))
                for p in parts:
                    docs.append({"text": p, "source": "guide",
                                 "section": section, "page": page})

            for line in text.splitlines():
                m_pg = re.match(r"\s*<!--\s*page:\s*(\d+)", line)
                if m_pg:
                    page = int(m_pg.group(1))
                    continue
                m_hd = re.match(r"#{2,3}\s+(.*)", line)
                if m_hd:
                    flush()
                    section = m_hd.group(1).strip()
                    continue
                if line.startswith("# "):
                    continue
                buff.append(line)
            flush()
        elif config.SURVIVAL_GUIDE_PATH.exists():
            from pypdf import PdfReader
            reader = PdfReader(str(config.SURVIVAL_GUIDE_PATH))
            for i, pg in enumerate(reader.pages, start=1):
                body = re.sub(r"[ \t]+", " ", (pg.extract_text() or "").strip())
                for p in self._semantic_split(body):
                    docs.append({"text": p, "source": "guide",
                                 "section": "Survival Guide", "page": i})
        else:
            raise FileNotFoundError(
                f"No grounding guide found: add {config.GUIDE_MD_PATH.name} "
                f"or the survival guide PDF to the data/ folder.")
        return docs

    @staticmethod
    def _tweet_docs() -> list[dict]:
        docs = []
        if not config.TWEETS_PATH.exists():
            return docs
        with open(config.TWEETS_PATH, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if str(row.get("target", "")).strip() != "1":
                    continue  # keep disaster-relevant reports only
                loc = row.get("location", "").strip()
                docs.append({
                    "text": f"Field report near {loc}: {row['text'].strip()}",
                    "source": "field_reports",
                    "section": f"report #{row.get('id', '?')} ({row.get('keyword', '')})",
                    "page": 0,
                })
        return docs

    @staticmethod
    def _hub_docs() -> list[dict]:
        docs = []
        if not config.HUBS_PATH.exists():
            return docs
        with open(config.HUBS_PATH, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                docs.append({
                    "text": (f"Relief hub {row['name']} ({row['type']}) at "
                             f"{row['address']}; capacity {row['capacity']} "
                             f"persons; status {row['status']}."),
                    "source": "hubs",
                    "section": row["hub_id"],
                    "page": 0,
                })
        return docs

    @staticmethod
    def _md_section_docs(path, source: str) -> list[dict]:
        """One document per `###` section — used for the crisis Q&A dataset
        and the rumor registry, where each section is a self-contained item."""
        docs = []
        if not path.exists():
            return docs
        text = path.read_text(encoding="utf-8")
        section, buff = None, []

        def flush():
            body = " ".join(line.strip() for line in buff if line.strip())
            buff.clear()
            if section and body:
                docs.append({"text": f"{section}\n{body}", "source": source,
                             "section": section[:80], "page": 0})

        for line in text.splitlines():
            m = re.match(r"###\s+(.*)", line)
            if m:
                flush()
                section = m.group(1).strip()
                continue
            if line.startswith(("# ", "## ")):
                flush()
                section = None
                continue
            buff.append(line)
        flush()
        return docs

    # ----------------------------------------------------------------- index
    @staticmethod
    def _fingerprint() -> str:
        parts = [config.EMBEDDING_MODEL, "v3-chroma"]
        for p in (config.GUIDE_MD_PATH, config.SURVIVAL_GUIDE_PATH,
                  config.TWEETS_PATH, config.HUBS_PATH,
                  config.CRISIS_QA_PATH, config.RUMOR_WATCH_PATH):
            if p.exists():
                s = p.stat()
                parts.append(f"{p.name}|{s.st_size}|{s.st_mtime}")
        return hashlib.md5("|".join(parts).encode()).hexdigest()

    def _build_index(self):
        fp = self._fingerprint()
        marker = config.CACHE_DIR / "kb_fingerprint.txt"
        if marker.exists() and marker.read_text() == fp:
            try:
                self.col = self.client.get_collection(config.CHROMA_COLLECTION)
                if self.col.count() > 0:
                    return
            except Exception:  # noqa: BLE001 — collection missing/corrupt
                pass

        try:
            self.client.delete_collection(config.CHROMA_COLLECTION)
        except Exception:  # noqa: BLE001
            pass
        self.col = self.client.create_collection(
            config.CHROMA_COLLECTION, metadata={"hnsw:space": "cosine"})

        docs = (self._guide_docs() + self._tweet_docs() + self._hub_docs()
                + self._md_section_docs(config.CRISIS_QA_PATH, "crisis_qa")
                + self._md_section_docs(config.RUMOR_WATCH_PATH, "rumor_watch"))
        texts = [d["text"] for d in docs]
        embs = self.model.encode(texts, normalize_embeddings=True,
                                 show_progress_bar=False)
        self.col.add(
            ids=[f"doc-{i}" for i in range(len(docs))],
            embeddings=embs.tolist(),
            documents=texts,
            metadatas=[{"source": d["source"], "section": d["section"],
                        "page": d["page"]} for d in docs],
        )
        marker.write_text(fp)

    # ------------------------------------------------------------- retrieval
    def retrieve(self, query: str, top_k: int | None = None,
                 source: str | None = None) -> list[dict]:
        """Top chunks above the similarity guardrail, optionally filtered by
        source ('guide' | 'field_reports' | 'hubs')."""
        t0 = time.perf_counter()
        top_k = top_k or config.RAG_TOP_K
        q = self.model.encode([query], normalize_embeddings=True)[0]
        res = self.col.query(
            query_embeddings=[q.tolist()],
            n_results=top_k,
            where={"source": source} if source else None,
        )
        hits = []
        for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0],
                                   res["distances"][0]):
            score = 1.0 - float(dist)          # cosine distance -> similarity
            if score < config.RAG_MIN_SIMILARITY:  # validation guardrail
                continue
            hits.append({"text": doc, "score": round(score, 3), **meta})
        if self.obs:
            self.obs.rag_retrieval(query, hits, time.perf_counter() - t0)
        return hits

    def retrieve_as_text(self, query: str, source: str | None = "guide") -> str:
        hits = self.retrieve(query, source=source)
        label = source or "knowledge base"
        if not hits:
            return (f"NO RELEVANT CONTENT FOUND in {label} for this query. "
                    "Do not invent information.")
        blocks = []
        for h in hits:
            page = f", p.{h['page']}" if h.get("page") else ""
            blocks.append(f"[{h['source']} — {h['section']}{page} "
                          f"(relevance {h['score']})]\n{h['text']}")
        return "\n\n".join(blocks)


# Backwards-compatible alias (app/tools/tests referenced this name earlier)
SurvivalGuideRAG = KnowledgeBase
