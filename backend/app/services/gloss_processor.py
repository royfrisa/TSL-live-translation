"""Gloss sequence validation stage of the caption pipeline.

Turns a validated prediction (or an explicit gloss sequence for future
sequence-aware providers) into an immutable, order-preserving sequence. The
input prediction is never modified. Structural problems are reported in the
result instead of raising into the WebSocket handler.

An unsupported (not-registered) gloss is a language-resource question and is
handled by ``TranslationResolver``; this stage only validates sequence shape
and metadata.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, Sequence

from app.schemas.prediction import SignPredictionEvent

RECOGNITION_STATUSES = ("recognized", "uncertain")
GLOSS_ID_MAX_LENGTH = 64
MAX_GLOSS_SEQUENCE_LENGTH = 32

GlossSequenceStatus = Literal["ok", "empty", "malformed", "not_recognition"]


@dataclass(frozen=True)
class GlossSequence:
    """Immutable processing view of one prediction's gloss content."""

    status: GlossSequenceStatus
    stream_id: str
    window_id: int
    sequence_start: int | None
    sequence_end: int | None
    glosses: tuple[str, ...]
    issues: tuple[str, ...] = ()
    model_version: str | None = None
    confidence: float | None = None
    latency_ms: float | None = None
    prediction_timestamp_ms: int | None = None
    is_mock: bool = False


def _valid_gloss_id(value: object) -> bool:
    if not isinstance(value, str):
        return False
    if not 1 <= len(value) <= GLOSS_ID_MAX_LENGTH:
        return False
    if value.strip() != value:
        return False
    return not any(ord(char) < 32 or ord(char) == 127 for char in value)


def _valid_non_negative_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _valid_optional_number(value: object) -> bool:
    return value is None or (
        isinstance(value, (int, float)) and not isinstance(value, bool)
    )


class GlossProcessor:
    """Validate gloss sequences without changing ordering or the source object."""

    def from_prediction(
        self,
        prediction: SignPredictionEvent,
        *,
        prediction_timestamp_ms: int | None = None,
    ) -> GlossSequence:
        status = getattr(prediction, "status", None)
        common: dict[str, Any] = {
            "stream_id": getattr(prediction, "stream_id", ""),
            "window_id": getattr(prediction, "window_id", 0),
            "sequence_start": getattr(prediction, "sequence_start", None),
            "sequence_end": getattr(prediction, "sequence_end", None),
            "model_version": getattr(prediction, "model_version", None),
            "confidence": getattr(prediction, "confidence", None),
            "latency_ms": getattr(prediction, "latency_ms", None),
            "prediction_timestamp_ms": prediction_timestamp_ms,
            "is_mock": bool(getattr(prediction, "is_mock", False)),
        }

        if status not in RECOGNITION_STATUSES:
            return GlossSequence(
                status="not_recognition",
                glosses=(),
                issues=("not_recognition",),
                **common,
            )

        gloss_id = getattr(prediction, "gloss_id", None)
        raw_sequence = getattr(prediction, "gloss_sequence", None)
        if raw_sequence is None:
            raw_sequence = [] if gloss_id is None else [gloss_id]
        return self.process_sequence(
            raw_sequence,
            recognition_status=status,
            **common,
        )

    def process_sequence(
        self,
        glosses: Sequence[object],
        *,
        stream_id: str,
        window_id: int,
        sequence_start: int | None = None,
        sequence_end: int | None = None,
        model_version: str | None = None,
        confidence: float | None = None,
        latency_ms: float | None = None,
        prediction_timestamp_ms: int | None = None,
        is_mock: bool = False,
        recognition_status: str = "recognized",
    ) -> GlossSequence:
        """Validate a sequence while preserving order; never mutates ``glosses``."""

        issues: list[str] = []
        if recognition_status not in RECOGNITION_STATUSES:
            return GlossSequence(
                status="not_recognition",
                stream_id=stream_id,
                window_id=window_id,
                sequence_start=sequence_start,
                sequence_end=sequence_end,
                glosses=(),
                issues=("not_recognition",),
                model_version=model_version,
                confidence=confidence,
                latency_ms=latency_ms,
                prediction_timestamp_ms=prediction_timestamp_ms,
                is_mock=is_mock,
            )

        if not isinstance(stream_id, str) or not 1 <= len(stream_id) <= 64:
            issues.append("invalid_stream_id")
        if not _valid_non_negative_int(window_id):
            issues.append("invalid_window_id")
        if sequence_start is not None and not _valid_non_negative_int(sequence_start):
            issues.append("invalid_sequence_start")
        if sequence_end is not None and not _valid_non_negative_int(sequence_end):
            issues.append("invalid_sequence_end")
        if (
            isinstance(sequence_start, int)
            and not isinstance(sequence_start, bool)
            and isinstance(sequence_end, int)
            and not isinstance(sequence_end, bool)
            and sequence_start >= 0
            and sequence_end >= 0
            and sequence_end < sequence_start
        ):
            issues.append("sequence_end_before_start")
        if prediction_timestamp_ms is not None and not _valid_non_negative_int(
            prediction_timestamp_ms
        ):
            issues.append("invalid_prediction_timestamp")
        if not _valid_optional_number(confidence) or (
            confidence is not None and not 0.0 <= float(confidence) <= 1.0
        ):
            issues.append("invalid_confidence")
        if not _valid_optional_number(latency_ms) or (
            latency_ms is not None and float(latency_ms) < 0
        ):
            issues.append("invalid_latency")

        if (
            isinstance(glosses, (str, bytes))
            or not isinstance(glosses, sequence_like_types())
        ):
            return GlossSequence(
                status="malformed",
                stream_id=stream_id,
                window_id=window_id,
                sequence_start=sequence_start,
                sequence_end=sequence_end,
                glosses=(),
                issues=tuple(issues + ["sequence_not_a_list"]),
                model_version=model_version,
                confidence=confidence,
                latency_ms=latency_ms,
                prediction_timestamp_ms=prediction_timestamp_ms,
                is_mock=is_mock,
            )

        if len(glosses) == 0:
            return GlossSequence(
                status="malformed" if issues else "empty",
                stream_id=stream_id,
                window_id=window_id,
                sequence_start=sequence_start,
                sequence_end=sequence_end,
                glosses=(),
                issues=tuple(issues + ([] if issues else ["empty_gloss_sequence"])),
                model_version=model_version,
                confidence=confidence,
                latency_ms=latency_ms,
                prediction_timestamp_ms=prediction_timestamp_ms,
                is_mock=is_mock,
            )

        if len(glosses) > MAX_GLOSS_SEQUENCE_LENGTH:
            issues.append("gloss_sequence_too_long")

        valid: list[str] = []
        seen: set[str] = set()
        for index, token in enumerate(glosses):
            if not _valid_gloss_id(token):
                issues.append(f"malformed_gloss_at_{index}")
                continue
            assert isinstance(token, str)
            if token in seen:
                # Duplicates are preserved in order and surfaced, never silently
                # removed or reordered.
                issues.append(f"duplicate_gloss_at_{index}")
            seen.add(token)
            valid.append(token)

        if any(issue.startswith("malformed_gloss_at_") for issue in issues):
            status: GlossSequenceStatus = "malformed"
        elif issues and any(
            issue
            in {
                "invalid_stream_id",
                "invalid_window_id",
                "invalid_sequence_start",
                "invalid_sequence_end",
                "sequence_end_before_start",
                "invalid_prediction_timestamp",
                "invalid_confidence",
                "invalid_latency",
                "gloss_sequence_too_long",
            }
            for issue in issues
        ):
            status = "malformed"
        else:
            status = "ok"

        return GlossSequence(
            status=status,
            stream_id=stream_id,
            window_id=window_id,
            sequence_start=sequence_start,
            sequence_end=sequence_end,
            glosses=tuple(valid),
            issues=tuple(issues),
            model_version=model_version,
            confidence=confidence,
            latency_ms=latency_ms,
            prediction_timestamp_ms=prediction_timestamp_ms,
            is_mock=is_mock,
        )


def sequence_like_types() -> tuple[type, ...]:
    """Runtime list/tuple check for callers that bypass typing."""

    return (list, tuple)
