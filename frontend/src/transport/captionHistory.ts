/**
 * Bounded caption history with duplicate suppression.
 *
 * Policy: the newest entry is kept first. A caption identical to the newest
 * one (same gloss sequence, status, Thai and English text) arriving within the
 * suppression window is folded into it (timestamp refreshed, repeat count
 * incremented) instead of appending duplicates. The list is capped. History
 * is session-only in-memory state: nothing is persisted or logged.
 */

import type { CaptionStatus, CaptionUpdateMessage } from "./messageTypes";

export const DEFAULT_CAPTION_HISTORY_LIMIT = 20;
export const DEFAULT_CAPTION_SUPPRESS_WINDOW_MS = 3000;

export interface CaptionEntry {
  id: string;
  glossId: string | null;
  glossSequence: string[];
  thai: string | null;
  english: string | null;
  status: CaptionStatus;
  vocabularyVersion: string;
  modelVersion: string | null;
  confidence: number | null;
  predictionTimestampMs: number | null;
  sequenceStart: number | null;
  sequenceEnd: number | null;
  receivedAt: number;
  isMock: boolean;
  repeatCount: number;
  usageNote: string | null;
}

export interface CaptionHistoryOptions {
  limit?: number;
  suppressWindowMs?: number;
  now?: number;
  nextId?: () => string;
}

function sameSequence(left: readonly string[], right: readonly string[]): boolean {
  return left.length === right.length && left.every((value, index) => value === right[index]);
}

export function addCaptionToHistory(
  history: readonly CaptionEntry[],
  message: CaptionUpdateMessage,
  options: CaptionHistoryOptions = {},
): CaptionEntry[] {
  const {
    limit = DEFAULT_CAPTION_HISTORY_LIMIT,
    suppressWindowMs = DEFAULT_CAPTION_SUPPRESS_WINDOW_MS,
    now = Date.now(),
    nextId = () => `caption-${now}-${Math.random().toString(36).slice(2, 10)}`,
  } = options;

  const glossSequence =
    message.gloss_sequence && message.gloss_sequence.length > 0
      ? [...message.gloss_sequence]
      : message.gloss_id
        ? [message.gloss_id]
        : [];

  const newest = history[0];
  if (
    newest &&
    newest.glossId === message.gloss_id &&
    sameSequence(newest.glossSequence, glossSequence) &&
    newest.status === message.caption_status &&
    newest.thai === message.thai_caption &&
    newest.english === message.english_caption &&
    newest.vocabularyVersion === message.vocabulary_version &&
    now - newest.receivedAt <= suppressWindowMs
  ) {
    return [
      { ...newest, receivedAt: now, repeatCount: newest.repeatCount + 1 },
      ...history.slice(1),
    ];
  }

  const entry: CaptionEntry = {
    id: nextId(),
    glossId: message.gloss_id,
    glossSequence,
    thai: message.thai_caption,
    english: message.english_caption,
    status: message.caption_status,
    vocabularyVersion: message.vocabulary_version,
    modelVersion: message.model_version,
    confidence: message.confidence,
    predictionTimestampMs: message.prediction_timestamp_ms ?? null,
    sequenceStart: message.sequence_start ?? null,
    sequenceEnd: message.sequence_end ?? null,
    receivedAt: now,
    isMock: message.is_mock,
    repeatCount: 1,
    usageNote: message.usage_note,
  };
  return [entry, ...history].slice(0, limit);
}
