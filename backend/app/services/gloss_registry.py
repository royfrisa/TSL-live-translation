"""Versioned gloss registry loading and validation.

Runtime validation uses Pydantic (``app.schemas.gloss``); ``vocabulary/schema.json``
documents the same format for external tooling and is kept in sync by a test.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path

from pydantic import ValidationError

from app.schemas.gloss import (
    GlossEntry,
    GlossRegistryDocument,
    GlossRegistryMetadata,
    PhraseMappingEntry,
)

REGISTRY_SCHEMA_VERSION = "1.0"


class GlossRegistryError(RuntimeError):
    """The registry is missing, malformed, or inconsistent."""


class UnsupportedVocabularyVersion(GlossRegistryError):
    """The registry version is outside the versions this deployment supports."""


def default_registry_path() -> Path:
    """Repository ``vocabulary/gloss_registry.json`` (configurable via env)."""

    # .../backend/app/services/gloss_registry.py -> services -> app -> backend -> root
    return Path(__file__).resolve().parents[3] / "vocabulary" / "gloss_registry.json"


class GlossRegistry:
    """In-memory, validated registry (read-only after construction)."""

    def __init__(
        self,
        entries: Mapping[str, GlossEntry],
        vocabulary_version: str,
        *,
        notice: str | None = None,
        phrase_mappings: Mapping[tuple[str, ...], PhraseMappingEntry] | None = None,
    ) -> None:
        self._entries = dict(entries)
        self._vocabulary_version = vocabulary_version
        self._notice = notice
        self._phrase_mappings = dict(phrase_mappings or {})

    @property
    def vocabulary_version(self) -> str:
        return self._vocabulary_version

    @property
    def notice(self) -> str | None:
        return self._notice

    @property
    def entry_count(self) -> int:
        return len(self._entries)

    @property
    def phrase_mapping_count(self) -> int:
        return len(self._phrase_mappings)

    @property
    def approved_entry_count(self) -> int:
        """Count gloss entries published under the full governance workflow."""

        return sum(
            1
            for entry in self._entries.values()
            if entry.mapping_status == "approved"
            and entry.review_status == "approved"
            and entry.workflow_status == "published"
        )

    def get(self, gloss_id: str) -> GlossEntry | None:
        return self._entries.get(gloss_id)

    def get_phrase(self, gloss_sequence: Iterable[str]) -> PhraseMappingEntry | None:
        """Exact ordered gloss-sequence lookup (phrase-level mapping)."""

        return self._phrase_mappings.get(tuple(gloss_sequence))

    def all_entries(self) -> tuple[GlossEntry, ...]:
        return tuple(self._entries.values())

    def all_phrase_mappings(self) -> tuple[PhraseMappingEntry, ...]:
        return tuple(self._phrase_mappings.values())

    @classmethod
    def from_document(
        cls,
        document: GlossRegistryDocument,
        *,
        supported_versions: Iterable[str] | None = None,
    ) -> "GlossRegistry":
        if document.schema_version != REGISTRY_SCHEMA_VERSION:
            raise GlossRegistryError(
                f"unsupported registry schema_version: {document.schema_version}"
            )

        if supported_versions is not None and document.vocabulary_version not in set(
            supported_versions
        ):
            raise UnsupportedVocabularyVersion(
                f"vocabulary version {document.vocabulary_version!r} is not supported"
            )

        entries: dict[str, GlossEntry] = {}
        for entry in document.entries:
            if entry.gloss_id in entries:
                raise GlossRegistryError(f"duplicate gloss_id: {entry.gloss_id}")
            if entry.vocabulary_version != document.vocabulary_version:
                raise GlossRegistryError(
                    f"entry {entry.gloss_id} has vocabulary_version "
                    f"{entry.vocabulary_version!r}, expected {document.vocabulary_version!r}"
                )
            entries[entry.gloss_id] = entry

        phrase_mappings: dict[tuple[str, ...], PhraseMappingEntry] = {}
        seen_phrase_ids: set[str] = set()
        for phrase in document.phrase_mappings:
            if phrase.phrase_id in seen_phrase_ids:
                raise GlossRegistryError(f"duplicate phrase_id: {phrase.phrase_id}")
            seen_phrase_ids.add(phrase.phrase_id)
            key = tuple(phrase.gloss_sequence)
            if key in phrase_mappings:
                raise GlossRegistryError(
                    f"duplicate phrase gloss_sequence: {' '.join(key)}"
                )
            if phrase.vocabulary_version != document.vocabulary_version:
                raise GlossRegistryError(
                    f"phrase mapping {phrase.phrase_id} has vocabulary_version "
                    f"{phrase.vocabulary_version!r}, expected {document.vocabulary_version!r}"
                )
            phrase_mappings[key] = phrase

        return cls(
            entries,
            document.vocabulary_version,
            notice=document.notice,
            phrase_mappings=phrase_mappings,
        )

    @classmethod
    def load(
        cls,
        registry_path: Path,
        *,
        metadata_path: Path | None = None,
        supported_versions: Iterable[str] | None = None,
    ) -> "GlossRegistry":
        """Load and fully validate a registry file (plus optional metadata)."""

        if not registry_path.is_file():
            raise GlossRegistryError(f"gloss registry not found: {registry_path}")

        try:
            raw = json.loads(registry_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise GlossRegistryError("gloss registry is not valid JSON") from exc

        try:
            document = GlossRegistryDocument.model_validate(raw)
            registry = cls.from_document(document, supported_versions=supported_versions)
            if metadata_path is not None:
                cls._validate_metadata(metadata_path, document)
        except ValidationError as exc:
            raise GlossRegistryError("gloss registry failed validation") from exc
        return registry

    @staticmethod
    def _validate_metadata(metadata_path: Path, document: GlossRegistryDocument) -> None:
        if not metadata_path.is_file():
            raise GlossRegistryError(f"registry metadata not found: {metadata_path}")
        try:
            metadata = GlossRegistryMetadata.model_validate(
                json.loads(metadata_path.read_text(encoding="utf-8"))
            )
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise GlossRegistryError("registry metadata is not valid JSON") from exc
        except ValidationError as exc:
            raise GlossRegistryError("registry metadata failed validation") from exc

        if metadata.vocabulary_version != document.vocabulary_version:
            raise GlossRegistryError(
                "registry metadata vocabulary_version does not match the registry"
            )
        if metadata.entry_count != len(document.entries):
            raise GlossRegistryError(
                "registry metadata entry_count does not match the registry"
            )
        if metadata.phrase_mapping_count != len(document.phrase_mappings):
            raise GlossRegistryError(
                "registry metadata phrase_mapping_count does not match the registry"
            )
