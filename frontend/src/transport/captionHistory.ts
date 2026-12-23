/**
 * Bounded caption history with duplicate suppression.
 *
 * Policy: the newest entry is kept first. A caption identical to the newest
 * one (same gloss, status, Thai and English text) arriving within the
 * suppression window is folded into it (timestamp refreshed, repeat count
 * incremented) instead of appending duplicates. The list is capped.
 */

import type { CaptionStatus, CaptionUpdateMessage } from "./messageTypes";

export const DEFAULT_CAPTION_HISTORY_LIMIT = 20;
export const DEFAULT_CAPTION_SUPPRESS_WINDOW_MS = 3000;

export interface CaptionEntry {
  id: string;
  glossId: string | null;
  thai: string | null;
  english: string | null;
  status: CaptionStatus;
  vocabularyVersion: string;
  modelVersion: string | null;
  confidence: number | null;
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

  const newest = history[0];
  if (
    newest &&
    newest.glossId === message.gloss_id &&
    newest.status === message.caption_status &&
    newest.thai === message.thai_caption &&
    newest.english === message.english_caption &&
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
    thai: message.thai_caption,
    english: message.english_caption,
    status: message.caption_status,
    vocabularyVersion: message.vocabulary_version,
    modelVersion: message.model_version,
    confidence: message.confidence,
    receivedAt: now,
    isMock: message.is_mock,
    repeatCount: 1,
    usageNote: message.usage_note,
  };
  return [entry, ...history].slice(0, limit);
}
