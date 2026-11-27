"""Word-budget estimation and length-fit loop interface."""

from __future__ import annotations

import re
from collections.abc import Callable

from src.script.schema import Storyboard

DEFAULT_MIN_WORDS = 90
DEFAULT_MAX_WORDS = 110


def count_words(text: str) -> int:
    """Count whitespace-separated spoken words."""
    return len([w for w in re.split(r"\s+", text.strip()) if w])


def total_english_words(storyboard: Storyboard) -> int:
    """Total spoken English words across all scenes."""
    return sum(count_words(s.english_text) for s in storyboard.scenes)


def total_telugu_words(storyboard: Storyboard) -> int:
    """Total spoken Telugu words across all scenes."""
    return sum(count_words(s.telugu_text) for s in storyboard.scenes)


def estimate_duration_seconds(word_count: int, words_per_second: float = 2.1) -> float:
    """Estimate spoken narration duration in seconds (~90-110 words -> ~43-52s)."""
    return round(word_count / max(0.5, words_per_second), 1)


def check_word_budget(
    storyboard: Storyboard,
    min_words: int = DEFAULT_MIN_WORDS,
    max_words: int = DEFAULT_MAX_WORDS,
    use_telugu: bool = False,
) -> tuple[bool, int, str]:
    """Check whether storyboard spoken word count fits within [min_words, max_words]."""
    words = total_telugu_words(storyboard) if use_telugu else total_english_words(storyboard)
    if words < min_words:
        return False, words, f"Too short ({words} words < {min_words})."
    if words > max_words:
        return False, words, f"Too long ({words} words > {max_words})."
    return True, words, f"Within budget ({words} words)."


def fit_storyboard_length(
    storyboard: Storyboard,
    regenerate_fn: Callable[[Storyboard, str], Storyboard],
    min_words: int = DEFAULT_MIN_WORDS,
    max_words: int = DEFAULT_MAX_WORDS,
    max_attempts: int = 3,
) -> Storyboard:
    """Loop interface to trim/expand storyboard until word budget passes (extended to audio seconds in Phase 4)."""
    current = storyboard
    for _ in range(max_attempts):
        ok, _, reason = check_word_budget(current, min_words=min_words, max_words=max_words)
        if ok:
            return current
        current = regenerate_fn(current, reason)
    return current
