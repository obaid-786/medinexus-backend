"""ChromaDB-backed RAG over mock WHO / MedlinePlus guidelines.

Uses a dependency-free hashed bag-of-words embedding so the app runs without
downloading any model. If Chroma is unreachable, retrieval silently falls back
to an in-process cosine search over the same corpus.
"""
import hashlib
import logging
import math
import re
from typing import List

from ..config import settings

logger = logging.getLogger("medicare.rag")

EMBED_DIM = 384


def _hash_embed(text: str, dim: int = EMBED_DIM) -> List[float]:
    vec = [0.0] * dim
    for token in re.findall(r"[a-z0-9]+", (text or "").lower()):
        h = int(hashlib.md5(token.encode()).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if (h >> 8) % 2 == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _cosine(a: List[float], b: List[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


# ---------------------------------------------------------------------------
# Mock knowledge base (WHO / MedlinePlus style summaries)
# ---------------------------------------------------------------------------
GUIDELINES = [
    {
        "id": "who-htn-01",
        "text": "WHO guidance on raised blood pressure: adults with systolic pressure "
                "consistently above 140 mmHg should be assessed for cardiovascular risk. "
                "Lifestyle measures include reduced salt, weight management and regular activity.",
        "specialty": "Cardiology",
        "tags": "hypertension blood pressure angina pectoris heart",
    },
    {
        "id": "medlineplus-angina-02",
        "text": "MedlinePlus on angina: chest pain or pressure that spreads to the arm, jaw or "
                "back can indicate coronary artery disease. Urgent evaluation is advised; "
                "any new or worsening chest pain should be treated as an emergency.",
        "specialty": "Cardiology",
        "tags": "angina chest pain heart coronary",
    },
    {
        "id": "who-uri-03",
        "text": "Upper respiratory tract infections are usually viral and self-limiting within "
                "7-10 days. Antibiotics are not indicated for uncomplicated viral URI. "
                "Advise rest, fluids and antipyretics; reassess if fever exceeds 3 days.",
        "specialty": "General Medicine",
        "tags": "upper respiratory tract infection fever cough cold flu throat",
    },
    {
        "id": "medlineplus-migraine-04",
        "text": "Migraine management: identify triggers, maintain consistent sleep and hydration. "
                "Acute treatment with triptans or NSAIDs is effective if taken early. "
                "Frequent attacks may warrant preventive therapy.",
        "specialty": "Neurology",
        "tags": "migraine headache head pain neuro",
    },
    {
        "id": "who-diabetes-05",
        "text": "WHO diabetes guidance: diagnosis is confirmed with fasting plasma glucose "
                ">= 7.0 mmol/L or HbA1c >= 6.5%. First-line therapy for type 2 diabetes is "
                "metformin alongside structured lifestyle modification and annual eye/foot checks.",
        "specialty": "Endocrinology",
        "tags": "type 2 diabetes mellitus sugar thirst urination glucose",
    },
    {
        "id": "medlineplus-gastro-06",
        "text": "Acute gastroenteritis: the priority is oral rehydration. Anti-diarrhoeal agents "
                "are avoided in bloody diarrhoea or high fever. Seek care for signs of dehydration, "
                "blood in stool, or symptoms lasting beyond 5 days.",
        "specialty": "Gastroenterology",
        "tags": "gastroenteritis stomach abdomen nausea vomit diarrhoea",
    },
    {
        "id": "who-asthma-07",
        "text": "WHO asthma guidance: asthma is a chronic condition requiring long-term inhaled "
                "corticosteroid therapy. Acute exacerbations with wheeze and breathlessness are "
                "managed with a short-acting beta-agonist and urgent clinical review.",
        "specialty": "Pulmonology",
        "tags": "asthma breath wheeze respiratory",
    },
    {
        "id": "medlineplus-derm-08",
        "text": "Allergic contact dermatitis: avoid the offending agent, use emollients and a "
                "short course of topical corticosteroid. Oral antihistamines help with pruritus. "
                "Refer if there is secondary infection or no improvement in 2 weeks.",
        "specialty": "Dermatology",
        "tags": "allergic dermatitis rash skin itch",
    },
    {
        "id": "who-elderly-09",
        "text": "WHO guidance for older adults: polypharmacy review is recommended at every "
                "encounter above age 65. Fall-risk assessment, bone health and vaccination status "
                "should be reviewed annually.",
        "specialty": "General Medicine",
        "tags": "elderly older adults polypharmacy falls",
    },
    {
        "id": "medlineplus-pediatric-10",
        "text": "Paediatric assessment: children under 5 with fever require weight-based dosing. "
                "Red flags include lethargy, poor feeding, rash that does not blanch, and "
                "difficulty breathing; these need same-day review.",
        "specialty": "Paediatrics",
        "tags": "child paediatric fever infant",
    },
    {
        "id": "medlineplus-lab-11",
        "text": "Common lab tests: complete blood count (CBC) screens for infection and anaemia; "
                "fasting lipid profile assesses cardiovascular risk; HbA1c reflects 3-month "
                "glycaemic control; liver function tests screen hepatic injury.",
        "specialty": "General Medicine",
        "tags": "lab test blood work cbc lipid hba1c liver",
    },
    {
        "id": "who-safety-12",
        "text": "WHO patient safety: self-medication with antibiotics or prescription medicines "
                "without clinical review is discouraged. Patients should never adjust chronic "
                "medication doses without a clinician's instruction.",
        "specialty": "General Medicine",
        "tags": "safety medication antibiotics dose self-medicate",
    },
]

SPECIALTY_MAP = {
    "Angina Pectoris": "Cardiology",
    "Hypertension": "Cardiology",
    "Upper Respiratory Tract Infection": "General Medicine",
    "Migraine": "Neurology",
    "Type 2 Diabetes Mellitus": "Endocrinology",
    "Gastroenteritis": "Gastroenterology",
    "Asthma Exacerbation": "Pulmonology",
    "Allergic Dermatitis": "Dermatology",
    "Viral Syndrome": "General Medicine",
}


class _HashingEmbeddingFunction:
    """Chroma-compatible embedding function (no external model required)."""

    def __init__(self, dim: int = EMBED_DIM):
        self.dim = dim

    def name(self) -> str:  # required by newer chromadb releases
        return f"medicare-hashing-{self.dim}"

    def __call__(self, input):  # noqa: A002 - chroma API signature
        return [_hash_embed(text, self.dim) for text in input]


_collection = None
_chroma_failed = False


def _ensure_collection():
    global _collection, _chroma_failed
    if _collection is not None or _chroma_failed:
        return _collection
    try:
        import chromadb

        if settings.CHROMA_HOST:
            client = chromadb.HttpClient(
                host=settings.CHROMA_HOST, port=settings.CHROMA_PORT
            )
        else:
            client = chromadb.PersistentClient(path=settings.CHROMA_PATH)

        collection = client.get_or_create_collection(
            name="medicare_guidelines",
            embedding_function=_HashingEmbeddingFunction(),
            metadata={"hnsw:space": "cosine"},
        )
        if collection.count() == 0:
            collection.add(
                ids=[g["id"] for g in GUIDELINES],
                documents=[g["text"] for g in GUIDELINES],
                metadatas=[
                    {"specialty": g["specialty"], "tags": g["tags"]} for g in GUIDELINES
                ],
                embeddings=[_hash_embed(g["text"] + " " + g["tags"]) for g in GUIDELINES],
            )
        _collection = collection
        logger.info("ChromaDB collection ready (%s docs).", collection.count())
    except Exception as exc:  # pragma: no cover - infra fallback
        _chroma_failed = True
        logger.warning("ChromaDB unavailable (%s). Using in-memory retrieval.", exc)
    return _collection


def retrieve(query: str, k: int = 3) -> List[str]:
    """Semantic search over the mock guideline corpus."""
    collection = _ensure_collection()

    if collection is not None:
        try:
            result = collection.query(query_embeddings=[_hash_embed(query)], n_results=k)
            docs = result.get("documents") or [[]]
            return [d for d in docs[0] if d]
        except Exception as exc:  # pragma: no cover
            logger.warning("Chroma query failed (%s). Falling back.", exc)

    # In-memory cosine fallback
    q_vec = _hash_embed(query)
    scored = sorted(
        ((_cosine(q_vec, _hash_embed(g["text"] + " " + g["tags"])), g["text"]) for g in GUIDELINES),
        reverse=True,
    )
    return [text for _, text in scored[:k]]


def specialty_for(disease: str) -> str:
    return SPECIALTY_MAP.get(disease, "General Medicine")