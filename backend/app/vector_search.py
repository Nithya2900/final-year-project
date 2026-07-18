import os
import json
import logging
import numpy as np
import faiss
from sentence_transformers import SentenceTransformer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Model configurations
MODEL_NAME = os.getenv("EMBEDDING_MODEL", "AI-Growth-Lab/PatentSBERTa")
FALLBACK_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
INDEX_PATH = os.path.join(os.path.dirname(__file__), "faiss_index.bin")
ID_MAP_PATH = os.path.join(os.path.dirname(__file__), "faiss_id_map.json")

class PatentEmbedder:
    def __init__(self):
        logger.info(f"Loading embedding model: {MODEL_NAME}...")
        try:
            self.model = SentenceTransformer(MODEL_NAME)
            logger.info("Successfully loaded PatentSBERTa model.")
        except Exception as e:
            logger.warning(f"Failed to load {MODEL_NAME} due to: {e}. Falling back to {FALLBACK_MODEL}...")
            try:
                self.model = SentenceTransformer(FALLBACK_MODEL)
                logger.info(f"Successfully loaded fallback model: {FALLBACK_MODEL}")
            except Exception as fe:
                logger.error(f"Failed to load fallback model: {fe}")
                raise fe

    def encode(self, text: str) -> np.ndarray:
        if not text:
            text = " "
        # Generate embedding
        embedding = self.model.encode(text, convert_to_numpy=True)
        # Normalize for cosine similarity
        norm = np.linalg.norm(embedding)
        if norm > 0:
            embedding = embedding / norm
        return embedding

    def encode_batch(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, 0))
        embeddings = self.model.encode(texts, convert_to_numpy=True)
        # Normalize each vector
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        # Prevent division by zero
        norms[norms == 0] = 1.0
        embeddings = embeddings / norms
        return embeddings


class PatentSearchIndex:
    def __init__(self, embedder: PatentEmbedder):
        self.embedder = embedder
        self.dimension = self.embedder.model.get_sentence_embedding_dimension()
        self.index = None
        self.id_map = {}  # Maps FAISS integer ID (as string for JSON key compatibility) to DB Patent ID (int)
        self.load_index()

    def load_index(self):
        if os.path.exists(INDEX_PATH) and os.path.exists(ID_MAP_PATH):
            try:
                logger.info("Loading existing FAISS index and ID map...")
                self.index = faiss.read_index(INDEX_PATH)
                with open(ID_MAP_PATH, "r") as f:
                    self.id_map = json.load(f)
                logger.info(f"FAISS index loaded. Total vectors: {self.index.ntotal}")
            except Exception as e:
                logger.error(f"Error loading FAISS index: {e}. Creating new index.")
                self.create_new_index()
        else:
            logger.info("No existing FAISS index found. Initializing a new one.")
            self.create_new_index()

    def create_new_index(self):
        # We use IndexFlatIP for cosine similarity since we normalize our embeddings.
        # We wrap it in IndexIDMap to assign arbitrary integer IDs (SQL primary keys).
        quantizer = faiss.IndexFlatIP(self.dimension)
        self.index = faiss.IndexIDMap(quantizer)
        self.id_map = {}
        logger.info("New FAISS index initialized.")

    def save_index(self):
        try:
            faiss.write_index(self.index, INDEX_PATH)
            with open(ID_MAP_PATH, "w") as f:
                json.dump(self.id_map, f)
            logger.info("FAISS index and ID map saved to disk.")
        except Exception as e:
            logger.error(f"Failed to save FAISS index: {e}")

    def add_patents(self, patents: list[dict]):
        """
        patents: List of dicts, each with keys: 'id' (DB primary key) and 'text' (concatenated title + abstract)
        """
        if not patents:
            return

        texts = [p['text'] for p in patents]
        ids = np.array([p['id'] for p in patents], dtype=np.int64)

        logger.info(f"Generating embeddings for {len(patents)} patents...")
        embeddings = self.embedder.encode_batch(texts)

        # Add to index
        self.index.add_with_ids(embeddings, ids)

        # Update local id_map mapping FAISS internal integer ID (string key in JSON) to DB patent ID (int)
        for pid in ids:
            self.id_map[str(pid)] = int(pid)

        self.save_index()
        logger.info(f"Added {len(patents)} patents to FAISS index.")

    def search(self, query: str, k: int = 5) -> list[tuple[int, float]]:
        """
        Returns a list of tuples: (db_patent_id, similarity_score)
        """
        if self.index.ntotal == 0:
            logger.warning("FAISS index is empty. Cannot search.")
            return []

        query_vector = self.embedder.encode(query).reshape(1, -1).astype(np.float32)
        scores, faiss_ids = self.index.search(query_vector, k)

        results = []
        for score, fid in zip(scores[0], faiss_ids[0]):
            if fid == -1:
                continue
            db_id = self.id_map.get(str(fid))
            if db_id is not None:
                results.append((db_id, float(score)))

        return results
