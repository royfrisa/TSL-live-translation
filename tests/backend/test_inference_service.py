"""Inference service tests: windows, isolation, bounds, errors, cleanup."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable, Coroutine
from typing import Any, TypeVar

from app.ml.model_adapter import MockModelAdapter
from app.schemas.landmark_stream import LandmarkFrameMessage
from app.services.inference_service import InferenceOutcome, InferenceService
from app.services.preprocessing_service import MockFeatureExtractor, PreprocessingService

T = TypeVar("T")

FrameFactory = Callable[..., LandmarkFrameMessage]


class StubRegistry:
    def __init__(self, adapter: Any) -> None:
        self.adapter = adapter

    def get_adapter(self) -> Any:
        return self.adapter


def run(coro: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coro)


_UNSET = object()


def make_service(adapter: Any = _UNSET, **kwargs: Any) -> InferenceService:
    defaults: dict[str, Any] = {
        "window_frames": 4,
        "min_frames": 2,
        "max_buffer_frames": 8,
        "max_sessions": 4,
        "session_ttl_seconds": 60,
        "max_concurrent": 1,
        "max_workers": 1,
    }
    defaults.update(kwargs)
    resolved = MockModelAdapter() if adapter is _UNSET else adapter
    return InferenceService(
        StubRegistry(resolved),
        PreprocessingService([MockFeatureExtractor()]),
        **defaults,
    )


async def feed(
    service: InferenceService,
    frames: list[LandmarkFrameMessage],
    *,
    connection_id: str = "connection-1",
) -> list[InferenceOutcome]:
    outcomes = []
    for frame in frames:
        outcomes.append(await service.process_frame(frame, connection_id=connection_id))
    return outcomes


def test_not_configured_without_adapter(frame_factory: FrameFactory) -> None:
    service = make_service(adapter=None)

    outcome = run(service.process_frame(frame_factory(sequence=0), connection_id="c1"))
    service.close()

    assert outcome == InferenceOutcome(None, "not_configured")


def test_window_produces_mock_prediction(frame_factory: FrameFactory) -> None:
    service = make_service()
    frames = [frame_factory(sequence=index) for index in range(4)]

    outcomes = run(feed(service, frames))
    service.close()

    assert [outcome.reason for outcome in outcomes] == [
        "window_not_ready",
        "ok",
        "window_not_ready",
        "ok",
    ]
    first = outcomes[1].event
    assert first is not None
    assert first.is_mock is True
    assert first.status == "recognized"
    assert first.gloss_id is not None and first.gloss_id.startswith("MOCK_")
    assert first.window_id == 0
    assert first.sequence_start == 0 and first.sequence_end == 1
    assert first.latency_ms is not None and first.latency_ms >= 0
    assert outcomes[3].event.window_id == 1  # type: ignore[union-attr]


def test_duplicate_and_out_of_order_frames(frame_factory: FrameFactory) -> None:
    service = make_service()

    outcomes = run(
        feed(
            service,
            [
                frame_factory(sequence=5),
                frame_factory(sequence=5),
                frame_factory(sequence=4),
            ],
        )
    )
    service.close()

    assert [outcome.reason for outcome in outcomes] == [
        "window_not_ready",
        "duplicate",
        "out_of_order",
    ]


def test_streams_are_isolated_per_connection(frame_factory: FrameFactory) -> None:
    service = make_service(window_frames=2, min_frames=1)

    async def scenario() -> tuple[InferenceOutcome, InferenceOutcome]:
        first = await service.process_frame(frame_factory(sequence=5), connection_id="c1")
        # Same stream id and sequence from another connection must not be a duplicate.
        second = await service.process_frame(frame_factory(sequence=5), connection_id="c2")
        return first, second

    first, second = run(scenario())
    service.close()

    assert first.reason == "ok"
    assert second.reason == "ok"


def test_close_connection_releases_sessions(frame_factory: FrameFactory) -> None:
    service = make_service(window_frames=2, min_frames=1)
    run(feed(service, [frame_factory(sequence=0)], connection_id="c1"))

    assert service.metrics()["sessions"] == 1.0

    service.close_connection("c1")

    assert service.metrics()["sessions"] == 0.0
    service.close()


def test_sessions_expire_after_ttl(frame_factory: FrameFactory) -> None:
    clock = [0.0]
    service = make_service(
        window_frames=2, min_frames=1, session_ttl_seconds=10, clock=lambda: clock[0]
    )
    run(feed(service, [frame_factory(sequence=0)], connection_id="c1"))
    clock[0] = 100.0
    run(feed(service, [frame_factory(sequence=0)], connection_id="c2"))

    assert service.metrics()["sessions"] == 1.0
    service.close()


def test_least_recently_used_session_is_evicted(frame_factory: FrameFactory) -> None:
    service = make_service(window_frames=2, min_frames=1, max_sessions=1)
    run(feed(service, [frame_factory(sequence=0)], connection_id="c1"))
    run(feed(service, [frame_factory(sequence=0)], connection_id="c2"))

    # c1 was evicted, so its sequence state restarted instead of reporting duplicate.
    outcome = run(feed(service, [frame_factory(sequence=0)], connection_id="c1"))[0]
    sessions = service.metrics()["sessions"]
    service.close()

    assert outcome.reason == "ok"
    assert sessions == 1.0


def test_busy_frames_are_dropped_not_queued(frame_factory: FrameFactory) -> None:
    release = threading.Event()

    class BlockingAdapter(MockModelAdapter):
        def predict(self, features: Any) -> Any:
            release.wait(timeout=5)
            return super().predict(features)

    service = make_service(adapter=BlockingAdapter(), window_frames=2, min_frames=1, max_concurrent=1)

    async def scenario() -> tuple[InferenceOutcome, InferenceOutcome]:
        first = asyncio.create_task(service.process_frame(frame_factory(sequence=0), connection_id="c1"))
        await asyncio.sleep(0.05)
        second = await service.process_frame(frame_factory(sequence=1), connection_id="c1")
        release.set()
        return await first, second

    first, second = run(scenario())
    service.close()

    assert first.reason == "ok"
    assert second == InferenceOutcome(None, "busy")
    assert service.metrics()["dropped_busy_total"] == 1


def test_adapter_exception_is_contained(frame_factory: FrameFactory) -> None:
    class FailingAdapter(MockModelAdapter):
        def predict(self, features: Any) -> Any:
            raise RuntimeError("weights corrupt at /secret/path")

    service = make_service(adapter=FailingAdapter(), window_frames=2, min_frames=1)

    outcomes = run(feed(service, [frame_factory(sequence=0), frame_factory(sequence=1)]))
    service.close()

    # Each frame completes a window (min_frames=1) and each prediction fails.
    assert outcomes[0] == InferenceOutcome(None, "predict_error")
    assert outcomes[1] == InferenceOutcome(None, "predict_error")
    assert service.metrics()["errors_total"] == 2


def test_unknown_feature_schema_fails_closed(frame_factory: FrameFactory) -> None:
    class UnknownSchemaAdapter(MockModelAdapter):
        @property
        def feature_schema_version(self) -> str:
            return "unregistered-features-9"

    service = make_service(adapter=UnknownSchemaAdapter(), window_frames=2, min_frames=1)

    outcome = run(service.process_frame(frame_factory(sequence=0), connection_id="c1"))
    service.close()

    assert outcome.reason == "predict_error"
    assert outcome.event is None


def test_metrics_report_measured_latency(frame_factory: FrameFactory) -> None:
    service = make_service(window_frames=2, min_frames=1)

    run(feed(service, [frame_factory(sequence=0)]))

    metrics = service.metrics()
    service.close()

    assert metrics["windows_total"] == 1
    assert metrics["predictions_total"] == 1
    assert metrics["average_latency_ms"] is not None
    assert metrics["average_latency_ms"] >= 0
