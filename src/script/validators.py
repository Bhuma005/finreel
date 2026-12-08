"""Strict Phase 3 validators: number safety, Indian format, hooks, compliance, Telugu rules."""

from __future__ import annotations

import re
from typing import Any

from src.script.schema import Storyboard

BANNED_PHRASES = (
    "grow while you sleep",
    "multiply",
    "doubles",
    "costing you lakhs",
    "secret",
    "best",
    "beats",
    "guaranteed",
)

BANNED_CTA_PATTERNS = (
    r"\bstart a sip today\b",
    r"\binvest in [a-z0-9 ]+ today\b",
)

NUVVU_REGISTER_PATTERNS = (
    r"(?<!\S)నువ్వు(?!\S)",
    r"(?<!\S)నీకు(?!\S)",
    r"(?<!\S)నిన్ను(?!\S)",
    r"(?<!\S)నీ(?!\S)",
    r"(?<!\S)నీది(?!\S)",
    r"చేసుకో(?=[\s,.!?]|$)",
    r"తెలుసుకో(?=[\s,.!?]|$)",
    r"పెట్టుకో(?=[\s,.!?]|$)",
    r"ఫాలో అవు(?=[\s,.!?]|$)",
)


def validate_indian_number_format(text: str) -> None:
    """Reject Western 3-digit comma grouping like 180,000 or 1,000,000 and 3-digit leading groups like 100,00,000."""
    grouped = re.findall(r"\b\d{1,3}(?:,\d{2,3})+\b", text)
    for num_str in grouped:
        groups = num_str.split(",")
        if len(groups[-1]) != 3:
            raise ValueError(f"Non-Indian comma grouping '{num_str}' found.")
        if len(groups) == 2 and len(groups[0]) == 3:
            raise ValueError(f"Western number format '{num_str}' found; use Indian grouping (e.g. 1,80,000).")
        if len(groups) >= 3 and (len(groups[0]) > 2 or any(len(g) != 2 for g in groups[1:-1])):
            raise ValueError(f"Non-Indian comma grouping '{num_str}' found.")


def _collect_allowed_numbers_from_calcs(calculations: list[Any]) -> set[float]:
    """Build the set of all numbers authorized by finance.py inputs and results."""
    allowed: set[float] = {
        # Small structural/conversational integers (e.g., 3-6 months, 45 seconds, 100 rupees, step counts)
        0, 1, 2, 3, 4, 5, 6, 7, 10, 12, 15, 20, 30, 45, 50, 100,
    }

    def _add_val(v: Any) -> None:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            allowed.add(float(v))
            allowed.add(float(round(v)))
            if v >= 1000:
                allowed.add(round(v / 100_000, 1))
                allowed.add(round(v / 100_000, 2))
                allowed.add(float(round(v / 100_000)))
                allowed.add(float(round(v / 1_000) * 1_000))
                allowed.add(round(v / 1000, 1))

    for calc in calculations:
        for v in calc.inputs.values():
            _add_val(v)
        for v in calc.result.values():
            _add_val(v)

    return allowed


def _collect_allowed_numbers(storyboard: Storyboard) -> set[float]:
    return _collect_allowed_numbers_from_calcs(storyboard.calculations)


def _extract_numeric_tokens(text: str) -> list[float]:
    """Extract numeric literals (handling commas) from text."""
    # Match numbers like 11,61,695 or 8.4 or 5,000 or 200
    raw = re.findall(r"\d+(?:,\d+)*(?:\.\d+)?", text)
    values: list[float] = []
    for item in raw:
        cleaned = item.replace(",", "")
        try:
            values.append(float(cleaned))
        except ValueError:
            continue
    return values


def validate_numbers_in_script(storyboard: Storyboard) -> None:
    """Ensure every computed/large number in English & Telugu text comes from finance.py."""
    if not storyboard.calculations:
        raise ValueError("Storyboard must include at least one calculation from finance.py.")

    allowed = _collect_allowed_numbers(storyboard)
    for scene in storyboard.scenes:
        for field_name, content in (("english_text", scene.english_text), ("telugu_text", scene.telugu_text)):
            validate_indian_number_format(content)
            for num in _extract_numeric_tokens(content):
                # Allow exact match or within +/- 1 for rounded display
                if any(abs(num - a) <= 1.01 for a in allowed):
                    continue
                raise ValueError(
                    f"Unauthorized number '{num:g}' in scene '{scene.id}' ({field_name}). "
                    "All numbers must come from finance.py."
                )


def validate_hook_and_compliance(storyboard: Storyboard) -> None:
    """Enforce hook <= 12 words with number/question, ban list, and educational compliance."""
    hook_scene = next((s for s in storyboard.scenes if s.beat == "hook"), None)
    if hook_scene is None:
        raise ValueError("Missing 'hook' scene.")

    first_sentence = re.split(r"[.!?]+", hook_scene.english_text.strip())[0].strip()
    words = [w for w in re.split(r"\s+", first_sentence) if w]
    if len(words) > 12:
        raise ValueError(f"Hook first sentence too long ({len(words)} words > 12): '{first_sentence}'")

    has_number = bool(re.search(r"\d", hook_scene.english_text))
    has_question = "?" in hook_scene.english_text
    if not (has_number or has_question):
        raise ValueError("Hook must contain a concrete number or a specific question.")

    all_english = " ".join([storyboard.title, storyboard.metadata.title] + [s.english_text for s in storyboard.scenes]).lower()
    for banned in BANNED_PHRASES:
        if re.search(rf"\b{re.escape(banned)}\b", all_english):
            raise ValueError(f"Banned phrase '{banned}' found in script/title.")

    for pat in BANNED_CTA_PATTERNS:
        if re.search(pat, all_english):
            raise ValueError(f"Compliance violation: advice-like CTA matching '{pat}'. Use 'learn' or 'compare'.")


def validate_telugu_text(text: str, field_name: str = "telugu_text") -> None:
    """Allow only Telugu, ASCII, digits, ₹, and punctuation; reject nuvvu register."""
    # Allowed: Telugu (\u0C00-\u0C7F), ASCII printable (\u0020-\u007E), ₹ (\u20B9), zero-width joiners (\u200C-\u200D), smart quotes/dashes
    bad_chars = re.findall(r"[^\u0C00-\u0C7F\u0020-\u007E\u20B9\u200C\u200D\u2013\u2014\u2018\u2019\u201C\u201D\n]", text)
    if bad_chars:
        unique = "".join(sorted(set(bad_chars)))
        raise ValueError(f"Invalid/stray non-Telugu characters in {field_name}: '{unique}'")

    for pat in NUVVU_REGISTER_PATTERNS:
        m = re.search(pat, text)
        if m:
            raise ValueError(f"Informal 'nuvvu' register '{m.group(0)}' found in {field_name}; use 'meeru' register.")


def validate_voice_text(voice_text: str) -> None:
    """voice_text should use Telugu script (no Latin acronyms or digits for IndicF5)."""
    validate_telugu_text(voice_text, field_name="voice_text")
    if re.search(r"[A-Za-z]{2,}", voice_text):
        raise ValueError(f"Latin word found in voice_text (spell in Telugu script for IndicF5): '{voice_text}'")
    if re.search(r"\d", voice_text):
        raise ValueError(f"Digit found in voice_text (write numbers as Telugu words for IndicF5): '{voice_text}'")


def validate_storyboard_all(storyboard: Storyboard) -> None:
    """Run all Phase 3 validators on a Storyboard."""
    validate_numbers_in_script(storyboard)
    validate_hook_and_compliance(storyboard)
    for scene in storyboard.scenes:
        validate_telugu_text(scene.telugu_text, field_name=f"{scene.id}.telugu_text")
        validate_voice_text(scene.voice_text)


UNSUPPORTED_CLAIMS = (
    "most people choose",
    "most choose",
    "everyone knows",
    "always wins",
    "guaranteed higher",
)


def validate_no_unsupported_claims(text: str) -> None:
    """Reject unsupported generalizations unless sourced."""
    low = text.lower()
    for phrase in UNSUPPORTED_CLAIMS:
        if phrase in low:
            raise ValueError(f"Unsupported claim '{phrase}' found; remove or state a neutral observation.")


def validate_fd_rd_consistency(text: str, monthly_deposit: bool = True) -> None:
    """Ensure monthly bank deposits are labeled RD (Recurring Deposit), never FD (lump sum)."""
    low = text.lower()
    if monthly_deposit and re.search(r"\bmonthly\b[^.]{0,40}\bfd\b", low):
        raise ValueError("Inconsistent label: a monthly bank deposit is an RD, not an FD (lump sum).")
    if "rd 6.5%" in low and "fd 6.5%" in low:
        raise ValueError("Inconsistent label: mixed 'RD 6.5%' and 'FD 6.5%' in the same comparison.")


def validate_beat_visual_numbers(
    spoken_or_captioned_text: str,
    visual_data: dict[str, Any],
    allowed_numbers: set[float],
) -> None:
    """Every number in visual_data must be authorized by finance.py and reflected in the beat's text/caption."""
    vis_json = str(visual_data)
    vis_nums = _extract_numeric_tokens(vis_json)
    text_nums = _extract_numeric_tokens(spoken_or_captioned_text)
    for num in vis_nums:
        if not any(abs(num - a) <= 1.01 for a in allowed_numbers):
            raise ValueError(f"Unauthorized visual number '{num:g}' not in finance.py.")
        # Require major numbers (>= 100) to also appear in spoken/captioned text for this beat
        if num >= 100 and not any(abs(num - t) <= 1.01 or abs(num / 100_000 - t) <= 0.15 for t in text_nums):
            raise ValueError(
                f"Narration-visual mismatch: visual shows '{num:g}' but sentence/caption does not mention it."
            )


_FORMULAIC_TROPES = (
    "faded clothes",
    "torn clothes",
    "millionaire in",
    "drops a ₹500",
    "two brothers",
    "two strangers find",
)


def check_formulaic_story(idea_or_text: str) -> list[str]:
    """Return warnings if a story uses overused formulaic tropes."""
    low = idea_or_text.lower()
    warnings: list[str] = []
    for trope in _FORMULAIC_TROPES:
        if trope in low:
            warnings.append(f"Formulaic story trope detected ('{trope}'); use a distinct original angle.")
    return warnings


def check_storyboard_similarity(
    storyboard: Storyboard,
    recent_storyboards: list[dict[str, Any]],
) -> list[str]:
    """Compare a new storyboard against up to 10 recent videos (format, beats, components, hook)."""
    warnings: list[str] = []
    recent = recent_storyboards[:10]
    if not recent:
        return warnings

    new_comps = [s.component for s in storyboard.scenes]
    new_beats = [str(b) for b in storyboard.beats]
    new_hook_words = set(re.findall(r"[a-z0-9₹]+", storyboard.scenes[0].english_text.lower()))

    if recent[0].get("format_id") and recent[0].get("format_id") == storyboard.format_id:
        warnings.append(f"Format '{storyboard.format_id}' repeats the immediately previous video.")

    for idx, prev in enumerate(recent):
        prev_scenes = prev.get("scenes") or []
        prev_comps = [str(s.get("component", "")) for s in prev_scenes]
        prev_beats = [str(b) for b in (prev.get("beats") or [])]
        if prev_comps == new_comps and prev_beats == new_beats:
            warnings.append(f"Exact beat + component sequence matches recent video #{idx + 1}.")
        if prev_scenes:
            prev_hook_words = set(re.findall(r"[a-z0-9₹]+", str(prev_scenes[0].get("english_text", "")).lower()))
            if new_hook_words and prev_hook_words:
                jaccard = len(new_hook_words & prev_hook_words) / len(new_hook_words | prev_hook_words)
                if jaccard >= 0.7:
                    warnings.append(f"Opening hook closely overlaps recent video #{idx + 1} ({int(jaccard * 100)}%).")
    return warnings
