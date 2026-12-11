from functools import lru_cache
import os
import threading

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ml.preprocessing import clean_text_for_ml

_EMBEDDING_MODEL = None
_MODEL_LOAD_FAILED = False
_MODEL_LOCK = threading.Lock()


def _get_embedding_model(allow_load: bool = True):
    """Lazily load and cache the Sentence Transformer model once."""
    global _EMBEDDING_MODEL, _MODEL_LOAD_FAILED

    if _EMBEDDING_MODEL is not None:
        return _EMBEDDING_MODEL
    if not allow_load or _MODEL_LOAD_FAILED or os.getenv("DISABLE_SENTENCE_TRANSFORMERS") == "1":
        return None

    with _MODEL_LOCK:
        if _EMBEDDING_MODEL is not None:
            return _EMBEDDING_MODEL
        try:
            from sentence_transformers import SentenceTransformer

            _EMBEDDING_MODEL = SentenceTransformer("all-MiniLM-L6-v2")
            return _EMBEDDING_MODEL
        except Exception:
            _MODEL_LOAD_FAILED = True
            return None


def preload_embedding_model():
    """Warm up the Sentence Transformer model (safe to run in a background thread)."""
    _get_embedding_model(allow_load=True)


@lru_cache(maxsize=256)
def _encode_cached(cleaned_text: str):
    """Cache text embeddings so ranking many jobs does not re-encode the resume."""
    if _EMBEDDING_MODEL is None:
        return None
    return _EMBEDDING_MODEL.encode(cleaned_text)


def compute_tfidf_similarity(text_a: str, text_b: str) -> float:
    """Compute TF-IDF cosine similarity between two texts (returns 0.0 to 1.0)."""
    clean_a = clean_text_for_ml(text_a)
    clean_b = clean_text_for_ml(text_b)

    if not clean_a or not clean_b:
        return 0.0

    try:
        vectorizer = TfidfVectorizer(stop_words="english")
        tfidf_matrix = vectorizer.fit_transform([clean_a, clean_b])
        score = float(cosine_similarity(tfidf_matrix[0:1], tfidf_matrix[1:2])[0][0])
        return max(0.0, min(1.0, score))
    except ValueError:
        return 0.0


def compute_embedding_similarity(
    text_a: str,
    text_b: str,
    allow_model_load: bool = True,
) -> tuple[float, str]:
    """
    Compute Sentence Transformer cosine similarity (0.0 to 1.0).
    Falls back to TF-IDF if the embedding model is still warming up or offline.
    """
    clean_a = clean_text_for_ml(text_a)
    clean_b = clean_text_for_ml(text_b)

    if not clean_a or not clean_b:
        return 0.0, "empty_text"

    if _get_embedding_model(allow_load=allow_model_load) is None:
        return compute_tfidf_similarity(clean_a, clean_b), "tfidf_fallback"

    try:
        emb_a = _encode_cached(clean_a)
        emb_b = _encode_cached(clean_b)
        if emb_a is None or emb_b is None:
            return compute_tfidf_similarity(clean_a, clean_b), "tfidf_fallback"
        score = float(cosine_similarity([emb_a], [emb_b])[0][0])
        return max(0.0, min(1.0, score)), "sentence_transformer"
    except Exception:
        return compute_tfidf_similarity(clean_a, clean_b), "tfidf_fallback"
