"""The copy of the cards on disk, which the update process writes and the server reads."""

import hashlib
import json
import logging
import zipfile
from pathlib import Path

import numpy as np

from app.cards.files import CardRecord, read_card_file, read_tag_file
from app.cards.index import CardIndex, Vector, embedding_text
from app.config import Settings

logger = logging.getLogger(__name__)


class SavedCards:
    def __init__(self, settings: Settings) -> None:
        self._folder = Path(settings.card_data_dir)
        self._recipe = f"{settings.embedding_model}:{settings.embedding_dimensions}:"
        # These are Scryfall's own files, so changing how we read them needs no new download.
        self.cards_file = self._folder / "cards.jsonl.gz"
        self.tags_file = self._folder / "tags.jsonl.gz"
        self._version_file = self._folder / "version.txt"
        self._vectors_file = self._folder / "vectors.npz"

    @property
    def version(self) -> str:
        """Which of Scryfall's files these are. Empty if there is no complete copy."""
        if not self._version_file.exists():
            return ""
        return self._version_file.read_text(encoding="utf-8")

    def mark_complete(self, version: str) -> None:
        self._version_file.write_text(version, encoding="utf-8")

    def mark_incomplete(self) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        self._version_file.unlink(missing_ok=True)

    def load_index(self) -> CardIndex:
        records, tags = read_card_file(self.cards_file), read_tag_file(self.tags_file)
        vectors = self._vectors_for(records)
        if vectors is None:
            logger.warning("Some cards have no saved vector, so searching without meaning")
        return CardIndex(records, tags, vectors)

    def _vectors_for(self, records: list[CardRecord]) -> Vector | None:
        known = self.read_vectors()
        keys = self.vector_keys(records)
        return np.stack([known[k] for k in keys]) if all(k in known for k in keys) else None

    def vector_keys(self, records: list[CardRecord]) -> list[str]:
        """One key per card. It changes when the card's text or the embedding model does."""
        return [
            hashlib.sha1(
                (self._recipe + embedding_text(r.card)).encode(), usedforsecurity=False
            ).hexdigest()
            for r in records
        ]

    def read_vectors(self) -> dict[str, Vector]:
        if not self._vectors_file.exists():
            return {}
        try:
            with np.load(self._vectors_file) as saved:
                return dict(zip(json.loads(str(saved["keys"])), saved["vectors"], strict=True))
        except (OSError, KeyError, ValueError, zipfile.BadZipFile) as exc:
            logger.warning("Ignoring unreadable saved vectors: %s", exc)
            return {}

    def write_vectors(self, keys: list[str], vectors: Vector) -> None:
        temporary = self._folder / "vectors.tmp.npz"
        np.savez(temporary, keys=np.array(json.dumps(keys)), vectors=vectors)
        temporary.replace(self._vectors_file)
