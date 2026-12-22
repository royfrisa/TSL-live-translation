"""Sign inference service.

- Loads the adapter once (through ModelRegistry), never per frame.
- Keeps bounded per-connection/per-stream temporal buffers.
- Runs preprocessing + prediction in a bounded thread pool so the event loop
  is not blocked by synchronous model code.
- Drops work instead of queueing when saturated (bounded backpressure).
- Emits a typed prediction event; never fabricates a prediction.

The legacy ``predict()`` helper remains for the temporary 0.1 protocol path.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Literal

from app.ml.model_adapter import ModelAdapter, PredictionResult
from app.ml.prediction_validator import validate_prediction_payload
from app.schemas.landmark_stream import LandmarkFrameMessage
from app.schemas.landmarks import PredictionResponse
from app.schemas.prediction import SignPredictionEvent
from app.services.model_registry import ModelRegistry
from app.services.preprocessing_service import (
    FeatureExtractionUnavailableError,
    PreprocessingService,
)
from app.services.temporal_buffer import TemporalBuffer

logger = logging.getLogger(__name__)

OutcomeReason = Literal[
    "ok",
    "not_configured",
    "duplicate",
    "out_of_order",
    "window_not_ready",
    "busy",
    "predict_error",
]


@dataclass(frozen=True)
class InferenceOutcome:
    event: SignPredictionEvent | None
    reason: OutcomeReason


@dataclass
class _Session:
    connection_id: str
    stream_id: str
    buffer: TemporalBuffer
    next_window_id: int = 0
    last_seen: float = 0.0


def predict(landmark_sequence: dict) -> PredictionResponse:
    """Legacy 0.1 adapter placeholder (kept for protocol compatibility)."""

    # Do not invent captions when no trained, validated model is loaded.
    return PredictionResponse(status="model_not_configured")


class InferenceService:
    def __init__(
        self,
        registry: ModelRegistry,
        preprocessing: PreprocessingService,
        *,
        window_frames: int = 16,
        min_frames: int = 8,
        max_buffer_frames: int = 32,
        max_sessions: int = 16,
        session_ttl_seconds: int = 120,
        max_concurrent: int = 2,
        max_workers: int = 1,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._registry = registry
        self._preprocessing = preprocessing
        self._window_frames = window_frames
        self._min_frames = min_frames
        self._max_buffer_frames = max_buffer_frames
        self._max_sessions = max_sessions
        self._session_ttl_seconds = session_ttl_seconds
        self._max_concurrent = max_concurrent
        self._clock = clock
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="tsl-inference")
        self._sessions: OrderedDict[tuple[str, str], _Session] = OrderedDict()
        self._in_flight = 0
        self._metrics: dict[str, float] = {
            "windows_total": 0,
            "predictions_total": 0,
            "errors_total": 0,
            "dropped_busy_total": 0,
            "duplicates_total": 0,
            "out_of_order_total": 0,
            "latency_ms_total": 0.0,
            "latency_samples": 0,
        }

    # ---- diagnostics -------------------------------------------------------
    def metrics(self) -> dict[str, float | None]:
        samples = self._metrics["latency_samples"]
        return {
            **self._metrics,
            "average_latency_ms": (self._metrics["latency_ms_total"] / samples) if samples else None,
            "in_flight": float(self._in_flight),
            "sessions": float(len(self._sessions)),
        }

    # ---- session management ------------------------------------------------
    def _expire_sessions(self, now: float) -> None:
        stale = [
            key
            for key, session in self._sessions.items()
            if now - session.last_seen > self._session_ttl_seconds
        ]
        for key in stale:
            del self._sessions[key]

    def _session_for(self, connection_id: str, stream_id: str, now: float) -> _Session:
        self._expire_sessions(now)
        key = (connection_id, stream_id)
        session = self._sessions.get(key)
        if session is None:
            if len(self._sessions) >= self._max_sessions:
                self._sessions.popitem(last=False)  # evict least recently used
            session = _Session(
                connection_id=connection_id,
                stream_id=stream_id,
                buffer=TemporalBuffer(
                    min_frames=self._min_frames,
                    window_frames=self._window_frames,
                    max_frames=self._max_buffer_frames,
                ),
                last_seen=now,
            )
            self._sessions[key] = session
        else:
            self._sessions.move_to_end(key)
        session.last_seen = now
        return session

    def close_connection(self, connection_id: str) -> None:
        """Drop every buffer belonging to one WebSocket connection."""

        for key in [key for key in self._sessions if key[0] == connection_id]:
            del self._sessions[key]

    def close(self) -> None:
        self._sessions.clear()
        self._executor.shutdown(wait=False, cancel_futures=True)

    # ---- inference ---------------------------------------------------------
    async def process_frame(
        self, frame: LandmarkFrameMessage, *, connection_id: str
    ) -> InferenceOutcome:
        adapter = self._registry.get_adapter()
        if adapter is None or adapter.readiness().status != "ready":
            return InferenceOutcome(None, "not_configured")

        now = self._clock()
        session = self._session_for(connection_id, frame.stream_id, now)

        added = session.buffer.add(frame)
        if added == "duplicate":
            self._metrics["duplicates_total"] += 1
            return InferenceOutcome(None, "duplicate")
        if added == "out_of_order":
            self._metrics["out_of_order_total"] += 1
            return InferenceOutcome(None, "out_of_order")
        if not session.buffer.ready():
            return InferenceOutcome(None, "window_not_ready")

        if self._in_flight >= self._max_concurrent:
            self._metrics["dropped_busy_total"] += 1
            return InferenceOutcome(None, "busy")

        window = session.buffer.snapshot()
        self._in_flight += 1
        self._metrics["windows_total"] += 1
        try:
            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(
                self._executor, self._infer_window, adapter, window, session
            )
        finally:
            self._in_flight -= 1

    def _infer_window(
        self,
        adapter: ModelAdapter,
        window: list[LandmarkFrameMessage],
        session: _Session,
    ) -> InferenceOutcome:
        started = time.perf_counter()
        try:
            extractor = self._preprocessing.extractor_for(adapter.feature_schema_version)
            features = extractor.extract(window)
            result: PredictionResult = adapter.predict(features)
            latency_ms = (time.perf_counter() - started) * 1000

            event = validate_prediction_payload(
                {
                    "stream_id": session.stream_id,
                    "window_id": session.next_window_id,
                    "sequence_start": window[0].sequence,
                    "sequence_end": window[-1].sequence,
                    "status": result.status,
                    "gloss_id": result.gloss_id,
                    "confidence": result.confidence,
                    "model_version": adapter.model_version,
                    "latency_ms": round(latency_ms, 2),
                    "is_mock": adapter.is_mock,
                }
            )
            session.next_window_id += 1
            self._metrics["predictions_total"] += 1
            self._metrics["latency_ms_total"] += latency_ms
            self._metrics["latency_samples"] += 1
            return InferenceOutcome(event, "ok")
        except FeatureExtractionUnavailableError:
            logger.error("No feature extractor is registered for the model feature schema")
            self._metrics["errors_total"] += 1
            return InferenceOutcome(None, "predict_error")
        except Exception:
            # Never leak landmark data or exception text to the client.
            logger.exception("Sign prediction failed")
            self._metrics["errors_total"] += 1
            return InferenceOutcome(None, "predict_error")
        finally:
            # Non-overlapping windows: avoid re-predicting nearly identical frames.
            session.buffer.reset()
