"""Long-term patient memory (mem0ai when configured, local store otherwise)."""
import logging
import re
from typing import Dict, List, Set

from ..config import settings

logger = logging.getLogger("medicare.memory")

CHRONIC_PATTERNS = {
    "asthma": "asthma",
    "diabetes": "diabetes",
    "hypertension": "hypertension",
    "high blood pressure": "hypertension",
    "thyroid": "thyroid disorder",
    "copd": "COPD",
    "epilepsy": "epilepsy",
    "kidney disease": "chronic kidney disease",
    "heart disease": "heart disease",
}


class PatientMemory:
    def __init__(self) -> None:
        self._mem0 = None
        self._local: Dict[int, Set[str]] = {
            1: set(),
            2: {"asthma"},  # demo seed: patient 2 is a known asthmatic
        }
        if settings.USE_MEM0 and settings.GROQ_API_KEY:
            try:
                from mem0 import Memory

                config = {
                    "llm": {
                        "provider": "groq",
                        "config": {
                            "model": settings.GROQ_MODEL,
                            "api_key": settings.GROQ_API_KEY,
                        },
                    },
                }
                self._mem0 = Memory.from_config(config)
                logger.info("mem0ai memory initialised.")
            except Exception as exc:  # pragma: no cover
                logger.warning("mem0 init failed (%s). Using local memory.", exc)

    # ------------------------------------------------------------------
    def add_condition(self, patient_id: int, condition: str) -> None:
        condition = condition.strip().lower()
        if not condition:
            return
        if self._mem0 is not None:
            try:
                self._mem0.add(
                    f"Patient has chronic condition: {condition}",
                    user_id=str(patient_id),
                )
                return
            except Exception as exc:  # pragma: no cover
                logger.warning("mem0 add failed: %s", exc)
        self._local.setdefault(patient_id, set()).add(condition)

    def detect_and_store(self, patient_id: int, text: str) -> List[str]:
        """Extract chronic conditions mentioned in free text and store them."""
        lowered = (text or "").lower()
        found = []
        for phrase, canonical in CHRONIC_PATTERNS.items():
            if re.search(rf"\b{re.escape(phrase)}\b", lowered):
                self.add_condition(patient_id, canonical)
                found.append(canonical)
        return found

    def get_conditions(self, patient_id: int) -> List[str]:
        if self._mem0 is not None:
            try:
                results = self._mem0.search(
                    "chronic conditions", user_id=str(patient_id), limit=10
                )
                extracted = []
                for item in results or []:
                    memory_text = (
                        item.get("memory") if isinstance(item, dict) else str(item)
                    ) or ""
                    marker = "chronic condition:"
                    if marker in memory_text.lower():
                        extracted.append(
                            memory_text.lower().split(marker, 1)[1].strip(" .")
                        )
                if extracted:
                    return sorted(set(extracted))
            except Exception as exc:  # pragma: no cover
                logger.warning("mem0 search failed: %s", exc)
        return sorted(self._local.get(patient_id, set()))


patient_memory = PatientMemory()