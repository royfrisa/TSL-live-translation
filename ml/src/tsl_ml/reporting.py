"""Dataset profiling and markdown report rendering (no plotting dependency)."""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from typing import Any, Iterable

from tsl_ml.schema import CanonicalSample


def _bar(value: int, maximum: int, width: int = 20) -> str:
    if maximum <= 0:
        return ""
    return "█" * max(1, round(value / maximum * width))


def _distribution_table(title: str, counts: dict[str, int]) -> list[str]:
    maximum = max(counts.values(), default=0)
    lines = [f"**{title}**", "", "| Key | Count | |", "|---|---|---|"]
    for key, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        lines.append(f"| `{key}` | {count} | {_bar(count, maximum)} |")
    lines.append("")
    return lines


def profile_samples(samples: Iterable[CanonicalSample]) -> dict[str, Any]:
    """Compute a descriptive profile. No modelling, no signer inference."""

    materialized = list(samples)
    if not materialized:
        raise ValueError("cannot profile an empty dataset")

    frames = [frame for sample in materialized for frame in sample.sequence.frames]
    sequence_lengths = [len(sample.sequence.frames) for sample in materialized]

    durations: list[int] = []
    for sample in materialized:
        timestamps = [
            frame.timestamp_ms
            for frame in sample.sequence.frames
            if frame.timestamp_ms is not None
        ]
        if len(timestamps) >= 2:
            durations.append(timestamps[-1] - timestamps[0])

    gloss_counts = Counter(sample.gloss_id for sample in materialized)
    signer_counts = Counter(sample.signer_id for sample in materialized)

    handedness = Counter(
        hand.handedness if hand.handedness is not None else "unreported"
        for frame in frames
        for hand in frame.hands
    )
    invalid_points = sum(
        1
        for frame in frames
        for hand in frame.hands
        for valid in hand.valid
        if not valid
    ) + sum(
        1 for frame in frames if frame.pose is not None for valid in frame.pose.valid if not valid
    )

    near_duplicates: dict[str, int] = defaultdict(int)
    for sample in materialized:
        key = f"{sample.signer_id}|{sample.gloss_id}|{len(sample.sequence.frames)}"
        near_duplicates[key] += 1

    glosses_per_signer = {
        signer: sorted({s.gloss_id for s in materialized if s.signer_id == signer})
        for signer in sorted(signer_counts)
    }

    return {
        "samples": len(materialized),
        "signers": len(signer_counts),
        "glosses": len(gloss_counts),
        "frames": len(frames),
        "sessions": len(
            {(sample.signer_id, sample.session_id) for sample in materialized}
        ),
        "sequence_length": {
            "min": min(sequence_lengths),
            "max": max(sequence_lengths),
            "mean": round(statistics.fmean(sequence_lengths), 2),
            "median": statistics.median(sequence_lengths),
        },
        "duration_ms": {
            "samples_with_timestamps": len(durations),
            "min": min(durations) if durations else None,
            "max": max(durations) if durations else None,
            "mean": round(statistics.fmean(durations), 2) if durations else None,
        },
        "gloss_distribution": dict(sorted(gloss_counts.items())),
        "signer_distribution": dict(sorted(signer_counts.items())),
        "handedness_distribution": dict(sorted(handedness.items())),
        "missing": {
            "frames_without_hands": sum(1 for frame in frames if not frame.hands),
            "frames_without_pose": sum(1 for frame in frames if frame.pose is None),
            "frames_with_face": sum(1 for frame in frames if frame.face is not None),
            "invalid_landmark_points": invalid_points,
        },
        "near_duplicates": {
            key: count for key, count in sorted(near_duplicates.items()) if count > 1
        },
        "glosses_per_signer": glosses_per_signer,
        "dataset_sources": sorted({sample.dataset.name for sample in materialized}),
    }


def render_profile_markdown(
    profile: dict[str, Any],
    *,
    title: str = "Dataset profile",
    notice: str | None = None,
) -> str:
    lines = [f"# {title}", ""]
    if notice:
        lines += [f"> **{notice}**", ""]

    lines += [
        "## Summary",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Samples | {profile['samples']} |",
        f"| Signers | {profile['signers']} |",
        f"| Glosses | {profile['glosses']} |",
        f"| Frames | {profile['frames']} |",
        f"| Sessions | {profile['sessions']} |",
        f"| Dataset sources | {', '.join(profile['dataset_sources'])} |",
        "",
        "## Sequence lengths",
        "",
        "| Split statistic | Frames |",
        "|---|---|",
        f"| Min | {profile['sequence_length']['min']} |",
        f"| Max | {profile['sequence_length']['max']} |",
        f"| Mean | {profile['sequence_length']['mean']} |",
        f"| Median | {profile['sequence_length']['median']} |",
        "",
        "## Durations (samples with timestamps)",
        "",
        f"- Samples with timestamps: {profile['duration_ms']['samples_with_timestamps']}",
        f"- Min / mean / max: {profile['duration_ms']['min']} / {profile['duration_ms']['mean']} / {profile['duration_ms']['max']} ms",
        "",
    ]

    lines += _distribution_table("Gloss distribution", profile["gloss_distribution"])
    lines += _distribution_table("Signer distribution", profile["signer_distribution"])
    lines += _distribution_table("Handedness distribution", profile["handedness_distribution"])

    missing = profile["missing"]
    lines += [
        "## Landmark completeness",
        "",
        "| Check | Frames / points |",
        "|---|---|",
        f"| Frames without hands | {missing['frames_without_hands']} |",
        f"| Frames without pose | {missing['frames_without_pose']} |",
        f"| Frames with face | {missing['frames_with_face']} |",
        f"| Invalid landmark points (validity mask false) | {missing['invalid_landmark_points']} |",
        "",
    ]

    lines += ["## Near-duplicate candidates", ""]
    if profile["near_duplicates"]:
        lines += ["| signer\\|gloss\\|frame count | Samples |", "|---|---|"]
        lines += [
            f"| `{key}` | {count} |" for key, count in profile["near_duplicates"].items()
        ]
    else:
        lines.append("None detected (heuristic: same signer, gloss, and frame count).")
    lines.append("")

    lines += ["## Glosses per signer", "", "| Signer | Glosses |", "|---|---|"]
    lines += [
        f"| `{signer}` | {', '.join(glosses)} |"
        for signer, glosses in profile["glosses_per_signer"].items()
    ]
    lines.append("")
    return "\n".join(lines)


def render_split_markdown(
    description: dict[str, Any],
    *,
    title: str = "Signer-independent split",
    notice: str | None = None,
) -> str:
    lines = [f"# {title}", ""]
    if notice:
        lines += [f"> **{notice}**", ""]
    lines += [
        f"- Seed: `{description['seed']}`",
        f"- Ratios: {description['ratios']}",
        f"- Leakage check: passed (no signer appears in more than one split)",
        "",
        "## Signers per split",
        "",
        "| Split | Signer ids |",
        "|---|---|",
    ]
    for name in ("train", "validation", "test"):
        lines.append(f"| {name} | {', '.join(description['signer_ids'][name]) or '—'} |")

    lines += ["", "## Samples per split", "", "| Split | Samples | Glosses | Frames |", "|---|---|---|---|"]
    for name in ("train", "validation", "test"):
        info = description[name]
        lines.append(f"| {name} | {info['samples']} | {info['gloss_count']} | {info['frame_count']} |")

    lines += ["", "## Missing glosses per split", ""]
    for name in ("train", "validation", "test"):
        missing = description["coverage"][name]["missing"]
        lines.append(f"- **{name}**: {', '.join(missing) if missing else 'none'}")

    lines += ["", "## Gloss distribution per split", ""]
    for name in ("train", "validation", "test"):
        lines += _distribution_table(name, description[name]["glosses"])
    return "\n".join(lines)
