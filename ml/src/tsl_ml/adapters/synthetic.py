"""Deterministic synthetic samples for tests and pipeline demonstrations.

These are NOT Thai Sign Language data and their recognition results must never
be reported as TSL model performance.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from tsl_ml.schema import (
    CanonicalSample,
    CanonicalSequence,
    CoordinateSpace,
    DatasetSource,
    Frame,
    Hand,
    Landmark,
    Pose,
)


@dataclass(frozen=True)
class SyntheticConfig:
    signers: int = 5
    glosses: int = 4
    samples_per_signer: int = 3
    min_frames: int = 8
    max_frames: int = 20
    seed: int = 7
    missing_hand_rate: float = 0.0
    include_pose: bool = True
    dataset_name: str = "synthetic"


def _hand(
    rng: random.Random,
    handedness: str,
    gloss_index: int,
    signer_index: int,
    frame_index: int,
) -> Hand:
    landmarks: list[Landmark] = []
    for point in range(21):
        phase = (gloss_index + 1) * 0.4 + frame_index * 0.15
        landmarks.append(
            Landmark(
                x=0.5 + 0.1 * math.sin(phase + point * 0.1) + 0.01 * signer_index,
                y=0.5 + 0.1 * math.cos(phase + point * 0.1),
                z=-0.02 * point,
                visibility=None,
                presence=None,
            )
        )
    return Hand(
        handedness=handedness,
        handedness_score=None,
        landmarks=landmarks,
        world_landmarks=None,
        valid=[True] * 21,
    )


def generate_synthetic_samples(config: SyntheticConfig = SyntheticConfig()) -> list[CanonicalSample]:
    """Generate deterministic, structurally valid samples grouped by signer."""

    rng = random.Random(config.seed)
    samples: list[CanonicalSample] = []
    dataset = DatasetSource(
        name=config.dataset_name,
        version="1",
        source_url=None,
        license="synthetic test data (not a real dataset)",
    )

    for signer in range(config.signers):
        signer_id = f"S{signer + 1:02d}"
        for gloss in range(config.glosses):
            gloss_id = f"G{gloss + 1:02d}"
            for repetition in range(config.samples_per_signer):
                frame_count = rng.randint(config.min_frames, config.max_frames)
                frames: list[Frame] = []
                timestamp = 0
                for frame_index in range(frame_count):
                    hands: list[Hand] = []
                    if rng.random() >= config.missing_hand_rate:
                        hands.append(_hand(rng, "Right", gloss, signer, frame_index))
                    if rng.random() >= config.missing_hand_rate:
                        hands.append(_hand(rng, "Left", gloss, signer, frame_index))
                    pose = None
                    if config.include_pose:
                        pose_landmarks = [
                            Landmark(x=0.5, y=0.5, z=0.0, visibility=0.9) for _ in range(33)
                        ]
                        pose = Pose(landmarks=pose_landmarks, world_landmarks=None, valid=[True] * 33)
                    frames.append(
                        Frame(
                            frame_index=frame_index,
                            timestamp_ms=timestamp,
                            hands=hands,
                            pose=pose,
                        )
                    )
                    timestamp += rng.choice([33, 34])

                samples.append(
                    CanonicalSample(
                        sample_id=f"{config.dataset_name}-{signer_id}-{gloss_id}-{repetition:02d}",
                        dataset=dataset,
                        signer_id=signer_id,
                        session_id=f"{signer_id}-session-1",
                        gloss_id=gloss_id,
                        sequence=CanonicalSequence(
                            frames=frames,
                            coordinate_space=CoordinateSpace(
                                normalized="image-normalized", world=None
                            ),
                            preprocessing_version="raw",
                        ),
                    )
                )
    return samples
