"""Two-step storyboard generator with strict Phase 3 math, hook, compliance, and Telugu validators."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from src.script.finance import run_calculation
from src.script.formats import FORMAT_LIBRARY, ReelFormat, pick_next_format
from src.script.length_fit import check_word_budget, count_words
from src.script.llm import LLMAdapter, LLMResponse
from src.script.schema import REQUIRED_DISCLAIMER, CalculationRecord, Metadata, Storyboard
from src.script.validators import (
    validate_hook_and_compliance,
    validate_numbers_in_script,
    validate_telugu_text,
    validate_voice_text,
)
from src.script.variety import pick_variety_style, validate_variety

SYSTEM_ENGLISH_STORYBOARD = """You are a finance student explaining personal finance concepts clearly using public official sources (RBI, SEBI, AMFI, Income Tax India) for a 45-50 second Telugu-friendly vertical reel.
Speak as a fellow learner sharing public data — NEVER pose as an expert or personal advisor.
Return ONLY a valid JSON object matching this exact structure:
{
  "title": "Short punchy title (max 70 chars)",
  "sources": ["SEBI Investor Education", "AMFI India"],
  "hook_options": [
    "Hook option 1 (<=12 words, concrete number or specific question)",
    "Hook option 2 (<=12 words, concrete number or specific question)",
    "Hook option 3 (<=12 words, concrete number or specific question)"
  ],
  "beats": ["hook", "problem", "concept", "example", "cta"],
  "calc_requests": [
    {
      "calc_type": "sip_future_value | fd_rd_future_value | compound_interest | inflation_adjusted_value | emi | annual_spending | emergency_fund_target",
      "params": { ... }
    }
  ],
  "scenes": [
    {
      "id": "s1",
      "beat": "hook",
      "english_text": "Spoken English narration for this beat.",
      "english_caption": "2-4 word caption",
      "component": "BigNumber | BarChart | Comparison | Checklist | Timeline | FullScreenCard",
      "component_data": { ... }
    }
  ],
  "metadata": {
    "title": "YouTube/Reels title",
    "description": "2-3 sentence summary ending with: Educational only, not investment advice.",
    "hashtags": ["#PersonalFinance", "#TeluguFinance", "...5 to 8 total"]
  }
}

Strict rules:
1. Total spoken English words across all scenes MUST be between 92 and 106 words (strictly 90-110).
2. Hook (s1) first sentence MUST be 12 words or fewer and contain a concrete number or a specific question. Put your chosen best hook as the opening of s1.
   CRITICAL: "scenes" MUST contain 5 or 6 scene objects (s1 through s5) covering all 5 beats ("hook", "problem", "concept", "example", "cta") — NEVER output fewer than 5 scenes.
3. BAN LIST — NEVER use any of these words/phrases anywhere in title, metadata.title, or english_text:
   "grow while you sleep", "multiply", "doubles", "costing you lakhs", "secret", "best", "beats" (say "outpaces" or "compares to" instead), "guaranteed".
4. COMPLIANCE — NEVER recommend specific stocks/funds/apps, NEVER promise returns, and NEVER say "start a SIP today" or "X is best". Use "learn", "compare", or "check". State the assumption for any return figure.
5. NUMBER SAFETY & ONE CONVENTION:
5. NEVER invent or compute final financial numbers yourself — ALWAYS write `{{RESULT_0}}` or `{{RESULT_1}}` for any calculated rupee result so `finance.py` injects the exact verified figure. Every number in english_text MUST come from your `calc_requests` inputs or `{{RESULT_0}}` / `{{RESULT_1}}` (plus small counts like 3-6 months or 10 years).
   - Use Indian formatting (`₹1,80,000`, `₹11,61,695`, `lakh`, `crore`), NEVER `180,000`.
   - SIP ALWAYS uses `timing: "start"` (start of each month) and states "start of each month".
   - For comparisons (`SIP vs FD`), use the SAME tenure (10 years) and ₹5,000/month: `sip_future_value` with `{"monthly_investment": 5000, "annual_rate_pct": 12, "years": 10, "timing": "start"}` AND `fd_rd_future_value` with `{"monthly_deposit": 5000, "annual_rate_pct": 6.5, "years": 10, "compounding": "quarterly", "timing": "start"}`, clearly calling the monthly bank deposit an RD/FD-equivalent (since FD is a lump sum, RD is monthly).
   - For `UPI` or daily spending, use `annual_spending` with `{"amount_per_unit": 200, "unit": "day", "years": 1}` — NEVER apply inflation to daily spending.
   - For `emergency fund`, use `emergency_fund_target` with `{"monthly_expense": 30000, "months": 6}` (and optionally `fd_rd_future_value`).
6. VARIETY: Never use the same `component` twice in a row. Use at least 3 distinct components. `english_caption` MUST be 2-4 words.
7. metadata.description MUST end verbatim with: Educational only, not investment advice.
"""

SYSTEM_TELUGU_REWRITE = """You are a native Telugu creator rewriting an English finance reel script into natural, conversational, everyday spoken Telugu.
Return ONLY a valid JSON object:
{
  "scenes": [
    {
      "id": "s1",
      "telugu_text": "Natural spoken Telugu display script...",
      "voice_text": "Pure Telugu-script pronunciation text for TTS..."
    }
  ]
}
Strict rules:
1. ALWAYS use the respectful `meeru` (`మీరు` / `మీ`) register. NEVER use `nuvvu` (`నువ్వు`, `నీ`, `నీకు`, `చేసుకో`, `తెలుసుకో`, `పెట్టుకో`).
2. Only use Telugu characters, ASCII letters/digits, `₹`, and standard punctuation. NEVER output Bengali, Hindi, or other scripts.
3. Every number in `telugu_text` MUST match the exact numbers from the English script (use Indian commas like `₹1,80,000` or `₹11,61,695`).
4. `telugu_text` keeps common English terms like SIP, FD, RD, UPI, EMI, mutual fund, inflation naturally.
5. `voice_text` is for Telugu TTS (IndicF5): write ALL English acronyms/terms in Telugu script (e.g., `ఎస్ఐపీ`, `ఎఫ్‌డీ`, `ఆర్‌డీ`, `యూపీఐ`, `ఈఎంఐ`, `మ్యూచువల్ ఫండ్`, `ఇన్ఫ్లేషన్`) AND write ALL numbers/digits/percentages as spoken Telugu words (no digits `0-9`, no Latin letters `A-Z`, no `₹` symbol — write `రూపాయలు`, `శాతం`, `లక్షల`, etc.).
"""


@dataclass
class GenerationStats:
    """Token and timing stats for a two-step storyboard generation."""

    provider: str
    model: str
    step_a_seconds: float
    step_b_seconds: float
    total_seconds: float
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    english_words: int
    telugu_words: int
    attempts: int


def _normalize_unicode_punctuation(text: str) -> str:
    """Normalize harmless non-breaking spaces/hyphens from LLM output."""
    return (
        text.replace("\u202f", " ")
        .replace("\u00a0", " ")
        .replace("\u2011", "-")
        .replace("\u200b", "")
    )


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    first = text.find("{")
    last = text.rfind("}")
    if first != -1 and last != -1 and last > first:
        return text[first : last + 1]
    return text


def _compute_calculations(calc_requests: list[dict[str, Any]]) -> list[CalculationRecord]:
    records: list[CalculationRecord] = []
    for req in calc_requests:
        calc_type = req.get("calc_type", "")
        params = dict(req.get("params", {}))
        if calc_type == "sip_future_value":
            params["timing"] = "start"
        records.append(run_calculation(calc_type, params))
    return records


def _format_result_value(calc: CalculationRecord) -> str:
    return (
        calc.result.get("future_value_formatted")
        or calc.result.get("final_amount_formatted")
        or calc.result.get("purchasing_power_formatted")
        or calc.result.get("monthly_emi_formatted")
        or calc.result.get("total_spending_formatted")
        or calc.result.get("target_amount_formatted")
        or ""
    )


def _inject_calculations(
    scenes: list[dict[str, Any]],
    calculations: list[CalculationRecord],
) -> None:
    """Replace {{RESULT_i}} placeholders and attach computed numbers to the example scene."""
    if not calculations:
        return

    for idx, calc in enumerate(calculations):
        c_val = _format_result_value(calc)
        for scene in scenes:
            text = scene.get("english_text", "")
            if f"{{{{RESULT_{idx}}}}}" in text:
                scene["english_text"] = text.replace(f"{{{{RESULT_{idx}}}}}", c_val)

    primary = calculations[0]
    val_str = _format_result_value(primary)
    for scene in scenes:
        if scene.get("beat") == "example":
            if "{{RESULT_" in scene.get("english_text", ""):
                scene["english_text"] = scene["english_text"].replace("{{RESULT_0}}", val_str)
            data = dict(scene.get("component_data") or {})
            data["computed_result"] = primary.result
            data["formula"] = primary.formula
            data["assumption"] = primary.assumption
            scene["component_data"] = data


def _ensure_disclaimer(metadata: dict[str, Any], fallback_title: str = "FinReel") -> dict[str, Any]:
    if not str(metadata.get("title", "")).strip():
        metadata["title"] = fallback_title
    desc = str(metadata.get("description", "")).strip()
    if not desc.endswith(REQUIRED_DISCLAIMER):
        desc = f"{desc.rstrip('.')}." if desc else ""
        desc = f"{desc} {REQUIRED_DISCLAIMER}".strip()
    metadata["description"] = desc
    tags = list(metadata.get("hashtags", []))
    defaults = ["#PersonalFinance", "#TeluguFinance", "#FinancialLiteracy", "#MoneyTips", "#InvestingBasics"]
    for d in defaults:
        if len(tags) >= 5:
            break
        if d not in tags:
            tags.append(d)
    metadata["hashtags"] = tags[:8]
    return metadata


def _score_hook_text(opt: str, has_num: bool, has_q: bool, words: list[str]) -> int:
    """Score a hook candidate on punchy length, curiosity gap, contrast, and specificity."""
    low = opt.lower()
    score = (2 if has_num else 0) + (2 if has_q else 0)
    if 4 <= len(words) <= 10:
        score += 2
    if any(w in low for w in ("why", "how", "but", "yet", "never", "stop", "mistake", "trap", "invisible")):
        score += 2
    if any(ch in opt for ch in ("₹", "%")):
        score += 1
    return score


def _select_best_hook(hook_options: list[str], allowed_numbers: set[float] | None = None) -> str | None:
    """Pick the best valid hook from options (<= 12 words, concrete number or question, no banned phrases)."""
    import re
    from src.script.validators import BANNED_PHRASES, _extract_numeric_tokens

    valid: list[tuple[int, str]] = []
    for opt in hook_options:
        if not isinstance(opt, str):
            continue
        sent = re.split(r"[.!?]+", opt.strip())[0].strip()
        if not sent:
            continue
        words = [w for w in re.split(r"\s+", sent) if w]
        if len(words) > 12:
            continue
        low = opt.lower()
        if any(re.search(rf"\b{re.escape(b)}\b", low) for b in BANNED_PHRASES):
            continue
        nums = _extract_numeric_tokens(opt)
        if allowed_numbers is not None and any(not any(abs(n - a) <= 1.01 for a in allowed_numbers) for n in nums):
            continue
        has_num = bool(nums)
        has_q = "?" in opt
        if not (has_num or has_q):
            continue
        score = _score_hook_text(opt, has_num, has_q, words)
        valid.append((score, opt.strip()))
    if not valid:
        return None
    valid.sort(key=lambda x: x[0], reverse=True)
    return valid[0][1]


def _example_signature(calculations: list[CalculationRecord]) -> tuple:
    return tuple((c.calc_type, tuple(sorted(c.inputs.items()))) for c in calculations)


SYSTEM_STORY_STORYBOARD = """You are a finance student and storyteller sharing an educational money story using public principles (never pose as a financial expert or advisor) for a 45-50 second vertical reel.
If the user gave a full story, PRESERVE their exact characters, plot, amounts, and moral faithfully.
If the user gave a short story idea, craft a distinct, non-cliché story around it.
Do NOT invent fake investment formulas or calculations. Focus on the story, emotions, and lesson.
Return ONLY a valid JSON object matching this exact structure:
{
  "title": "Short punchy story title (max 70 chars)",
  "sources": ["RBI Financial Literacy", "SEBI Investor Education"],
  "hook_options": [
    "Hook option 1 (<=12 words, intriguing story opening)",
    "Hook option 2 (<=12 words, intriguing story opening)",
    "Hook option 3 (<=12 words, intriguing story opening)"
  ],
  "beats": ["hook", "problem", "concept", "example", "cta"],
  "scenes": [
    {
      "id": "s1",
      "beat": "hook",
      "english_text": "Spoken English narration for this story beat.",
      "english_caption": "2-4 word caption",
      "component": "FullScreenCard | Timeline | Checklist | Comparison | BigNumber | BarChart | LineChart | MythFact | CalculatorPanel | FlowDiagram",
      "component_data": { ... }
    }
  ],
  "assumptions": [],
  "metadata": {
    "title": "YouTube/Instagram title",
    "description": "2-line summary ending with: Educational only, not investment advice.",
    "hashtags": ["#PersonalFinance", "#MoneyMindset", "#TeluguFinance", "#WealthHabits", "#FinReel"]
  }
}
Rules:
- Exactly 5 scenes with beats: ["hook", "problem", "concept", "example", "cta"].
- Write a UNIQUE, curiosity-driven hook in scene 1 (<= 12 words, with a specific number or intriguing question) and 3 distinct hook_options.
- Total English words across all 5 scenes: 115-155 words (fits ~50-60 seconds / 1-minute reel).
- Keep ALL key plot events, characters, numbers, and the exact moral from the user's story. Do NOT invent unrelated ₹200 examples.
- Include at least 2 motion-graph / diagram / formula components (BarChart, LineChart, Comparison, Timeline, MythFact, CalculatorPanel, or FlowDiagram) matched to the story's numbers, contrast, and core financial formula/lesson!
- Use concrete component_data:
  - FullScreenCard: {"text": "1-sentence story point"}
  - Timeline: {"steps": [{"marker": "Day 1", "text": "..."}, {"marker": "Year 1", "text": "..."}]}
  - Checklist: {"items": ["...", "..."]}
  - Comparison: {"left": {"title": "...", "metric": "...", "note": "...", "winner": false}, "right": {"title": "...", "metric": "...", "note": "...", "winner": true}}
  - BigNumber: {"value": 100, "prefix": "₹", "label": "..."}
  - BarChart: {"items": [{"label": "Yr 1", "value": 100, "displayValue": "100%"}, {"label": "Yr 5", "value": 74, "displayValue": "74%", "highlight": true}], "caption": "..."}
  - LineChart: {"points": [{"year": "Yr 1", "value": 10, "display": "1x"}, {"year": "Yr 5", "value": 25, "display": "2.5x"}], "caption": "..."}
  - MythFact: {"myth": "...", "fact": "..."}
  - CalculatorPanel: {"inputs": [{"label": "Seed", "value": "₹500"}, {"label": "Action", "value": "Tool + Skill"}], "resultLabel": "Monthly", "resultValue": 5000, "resultPrefix": "₹", "assumption": "..."}
  - FlowDiagram: {"nodes": [{"label": "₹500", "sub": "Seed"}, {"label": "Toolkit", "sub": "Skill"}, {"label": "Income", "sub": "Steady", "highlight": true}]}
"""


_COMPLIANCE_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    (r"\bgrow while you sleep\b", "grow steadily over time"),
    (r"\bcosting you lakhs\b", "reducing your savings"),
    (r"\bsecret\b", "key"),
    (r"\bbest\b", "smart"),
    (r"\bbeats\b", "outperforms"),
    (r"\bdoubles\b", "grows"),
    (r"\bmultiply\b", "compound"),
    (r"\bguaranteed\b", "potential"),
    (r"\bstart a sip today\b", "compare SIP options"),
    (r"\binvest in ([a-z0-9 ]+) today\b", r"learn about \1"),
)


def _sanitize_compliance_text(text: str) -> str:
    """Replace banned clickbait/advice phrases with safe educational equivalents."""
    import re

    out = text
    for pat, repl in _COMPLIANCE_REPLACEMENTS:
        out = re.sub(pat, repl, out, flags=re.IGNORECASE)
    return out


def _sanitize_storyboard(sb: Storyboard) -> None:
    """Clean title, metadata, and scene English text so compliance checks never fail on harmless words."""
    sb.title = _sanitize_compliance_text(sb.title)
    sb.metadata.title = _sanitize_compliance_text(sb.metadata.title)
    for s in sb.scenes:
        s.english_text = _sanitize_compliance_text(s.english_text)
        s.english_caption = _sanitize_compliance_text(s.english_caption)


def detect_prompt_mode(idea: str) -> str:
    """Analyze a user prompt and return 'story' for narrative/story ideas or 'math' for calculation reels."""
    import re

    low = idea.lower()
    if "story idea" in low or "moral:" in low or "**story" in low:
        return "story"
    story_cues = (
        "story",
        "moral",
        "once ",
        "asked a",
        "young man",
        "poor man",
        "rich man",
        "millionaire",
        "lesson",
        "brothers",
        "brother",
        "father",
        "son",
        "friend",
        "replies",
        "tea seller",
    )
    math_word_cues = ("sip", "fd", "rd", "emi", "cagr", "calculate", "vs")
    math_phrase_cues = ("interest rate", "p.a.", "%")
    story_hits = sum(1 for c in story_cues if c in low)
    math_hits = sum(1 for c in math_word_cues if re.search(rf"\b{re.escape(c)}\b", low))
    math_hits += sum(1 for c in math_phrase_cues if c in low)
    if story_hits > 0 and math_hits == 0:
        return "story"
    if story_hits >= 2 and story_hits >= math_hits:
        return "story"
    if len(idea) > 200 and math_hits == 0:
        return "story"
    return "math"


def _run_telugu_step_b(
    idea: str,
    raw_scenes: list[dict[str, Any]],
    adapter: LLMAdapter,
) -> tuple[dict[str, dict[str, str]], float, int, int]:
    """Translate Step A English scenes to conversational Telugu + voice_text with validation."""
    te_feedback = ""
    step_b_secs = 0.0
    prompt_tok = 0
    comp_tok = 0
    telugu_by_id: dict[str, dict[str, str]] = {}

    for te_attempt in range(1, 6):
        telugu_input = json.dumps(
            {
                "idea": idea,
                "feedback": te_feedback,
                "scenes": [
                    {"id": s["id"], "beat": s["beat"], "english_text": s["english_text"]}
                    for s in raw_scenes
                ],
            },
            ensure_ascii=False,
        )
        resp_b: LLMResponse = adapter.complete_json(SYSTEM_TELUGU_REWRITE, telugu_input, temperature=0.25)
        step_b_secs += resp_b.wall_seconds
        prompt_tok += resp_b.prompt_tokens
        comp_tok += resp_b.completion_tokens

        try:
            telugu_data = json.loads(_strip_json_fences(resp_b.text))
            telugu_by_id = {
                item["id"]: {
                    "telugu_text": _normalize_unicode_punctuation(item["telugu_text"]),
                    "voice_text": _normalize_unicode_punctuation(item["voice_text"]),
                }
                for item in telugu_data.get("scenes", [])
            }
            for s in raw_scenes:
                entry = telugu_by_id[s["id"]]
                validate_telugu_text(entry["telugu_text"], field_name=f"{s['id']}.telugu_text")
                validate_voice_text(entry["voice_text"])
            break
        except Exception as exc:
            te_feedback = f"Fix this Telugu/voice_text error: {exc}"
            if te_attempt == 5:
                raise

    return telugu_by_id, step_b_secs, prompt_tok, comp_tok


def _resolve_reel_format(
    format_id: str | None = None,
    last_format: str | None = None,
    seed: int = 1,
) -> ReelFormat:
    if format_id and format_id in FORMAT_LIBRARY:
        return FORMAT_LIBRARY[format_id]  # type: ignore[index]
    return pick_next_format(last_format=last_format, seed=seed)


def generate_story_storyboard(
    idea: str,
    adapter: LLMAdapter,
    seed: int = 1,
    max_attempts: int = 2,
    format_id: str | None = None,
    last_format: str | None = None,
    creator_take: str = "",
    sources: list[str] | None = None,
) -> tuple[Storyboard, GenerationStats]:
    """Generate a story-driven Storyboard preserving the user's narrative (no forced math)."""
    style = pick_variety_style(seed)
    chosen_fmt = _resolve_reel_format(format_id=format_id, last_format=last_format, seed=seed)
    total_prompt_tok = 0
    total_comp_tok = 0
    step_a_secs = 0.0
    attempts = 0
    feedback = ""
    raw_plan: dict[str, Any] = {}

    for attempt in range(1, max_attempts + 1):
        attempts = attempt
        user_prompt = f"Story / Reel Input:\n{idea}\n"
        if creator_take.strip():
            user_prompt += f"\nCreator's Original Take / Worked Example (include in script):\n{creator_take.strip()}\n"
        user_prompt += f"\nTarget Format: {chosen_fmt.label} (beats: {list(chosen_fmt.beats)}, preferred cards: {list(chosen_fmt.preferred_cards)})\n"
        if feedback:
            user_prompt += f"\nFix these validation errors from the previous attempt:\n{feedback}"

        resp_a: LLMResponse = adapter.complete_json(SYSTEM_STORY_STORYBOARD, user_prompt, temperature=0.45)
        step_a_secs += resp_a.wall_seconds
        total_prompt_tok += resp_a.prompt_tokens
        total_comp_tok += resp_a.completion_tokens

        try:
            raw_plan = json.loads(_strip_json_fences(resp_a.text))
            for s in raw_plan.get("scenes", []):
                s["english_text"] = _normalize_unicode_punctuation(s.get("english_text", ""))
                s["english_caption"] = _normalize_unicode_punctuation(s.get("english_caption", ""))
            english_full = " ".join(s["english_text"] for s in raw_plan.get("scenes", []))
            word_cnt = count_words(english_full)
            if not (55 <= word_cnt <= 175):
                raise ValueError(f"Story English word count {word_cnt} outside 55-175 words.")
            if len(raw_plan.get("scenes", [])) != 5:
                raise ValueError("Story mode requires exactly 5 scenes.")
            break
        except Exception as exc:
            feedback = str(exc)
            if attempt == max_attempts:
                raise ValueError(f"Story Step A failed after {max_attempts} attempts: {feedback}") from exc

    telugu_by_id, step_b_secs, pt_b, ct_b = _run_telugu_step_b(idea, raw_plan["scenes"], adapter)
    total_prompt_tok += pt_b
    total_comp_tok += ct_b

    final_scenes = [
        {
            **s,
            "telugu_text": telugu_by_id[s["id"]]["telugu_text"],
            "voice_text": telugu_by_id[s["id"]]["voice_text"],
            "seconds": None,
        }
        for s in raw_plan["scenes"]
    ]
    meta_dict = _ensure_disclaimer(dict(raw_plan.get("metadata", {})), fallback_title=raw_plan.get("title", idea[:60]))
    resolved_sources = [str(x).strip() for x in (sources or raw_plan.get("sources") or ["RBI Financial Literacy", "SEBI Investor Education"]) if str(x).strip()][:3]
    storyboard = Storyboard(
        idea=idea,
        title=raw_plan["title"],
        format_id=chosen_fmt.format_id,
        layout_mode=chosen_fmt.layout_mode,
        creator_take=creator_take.strip(),
        sources=resolved_sources or ["SEBI Investor Education"],
        hook_options=raw_plan["hook_options"],
        beats=raw_plan["beats"],
        scenes=final_scenes,
        calculations=[],
        assumptions=raw_plan.get("assumptions", []),
        style=style,
        metadata=Metadata(**meta_dict),
    )
    _sanitize_storyboard(storyboard)
    import re
    from src.script.validators import BANNED_CTA_PATTERNS, BANNED_PHRASES, validate_indian_number_format

    for sc in storyboard.scenes:
        validate_indian_number_format(sc.english_text)
        low = sc.english_text.lower()
        for phrase in BANNED_PHRASES:
            if re.search(rf"\b{re.escape(phrase)}\b", low):
                raise ValueError(f"Banned phrase '{phrase}' found in story script.")
        for pat in BANNED_CTA_PATTERNS:
            if re.search(pat, low):
                raise ValueError("Banned direct investment CTA found in story script.")
    validate_variety(storyboard)
    stats = GenerationStats(
        provider=getattr(adapter, "provider_name", "unknown"),
        model="story",
        attempts=attempts,
        step_a_seconds=round(step_a_secs, 3),
        step_b_seconds=round(step_b_secs, 3),
        total_seconds=round(step_a_secs + step_b_secs, 3),
        total_prompt_tokens=total_prompt_tok,
        total_completion_tokens=total_comp_tok,
        total_tokens=total_prompt_tok + total_comp_tok,
        english_words=count_words(" ".join(s.english_text for s in storyboard.scenes)),
        telugu_words=count_words(" ".join(s.telugu_text for s in storyboard.scenes)),
    )
    return storyboard, stats


def generate_reel_storyboard(
    idea: str,
    adapter: LLMAdapter,
    mode: str = "auto",
    seed: int = 1,
    max_attempts: int = 2,
    avoid_examples: set[tuple] | None = None,
    format_id: str | None = None,
    last_format: str | None = None,
    creator_take: str = "",
    sources: list[str] | None = None,
) -> tuple[Storyboard, GenerationStats]:
    """Route to Story Mode or Finance Math Mode (auto-analyzing prompt when mode='auto')."""
    chosen = detect_prompt_mode(idea) if mode == "auto" else mode
    if chosen == "story":
        return generate_story_storyboard(
            idea,
            adapter=adapter,
            seed=seed,
            max_attempts=max_attempts,
            format_id=format_id,
            last_format=last_format,
            creator_take=creator_take,
            sources=sources,
        )
    return generate_storyboard(
        idea,
        adapter=adapter,
        seed=seed,
        max_attempts=max_attempts,
        avoid_examples=avoid_examples,
        format_id=format_id,
        last_format=last_format,
        creator_take=creator_take,
        sources=sources,
    )


def generate_storyboard(
    idea: str,
    adapter: LLMAdapter,
    seed: int = 1,
    max_attempts: int = 2,
    avoid_examples: set[tuple] | None = None,
    format_id: str | None = None,
    last_format: str | None = None,
    creator_take: str = "",
    sources: list[str] | None = None,
) -> tuple[Storyboard, GenerationStats]:
    """Generate and validate a complete Storyboard in two steps (English -> Telugu + voice_text)."""
    style = pick_variety_style(seed)
    chosen_fmt = _resolve_reel_format(format_id=format_id, last_format=last_format, seed=seed)
    total_prompt_tok = 0
    total_comp_tok = 0
    step_a_secs = 0.0
    step_b_secs = 0.0
    attempts = 0
    feedback = ""
    raw_plan: dict[str, Any] = {}
    calculations: list[CalculationRecord] = []

    for attempt in range(1, max_attempts + 1):
        attempts = attempt
        user_prompt = f"Topic idea: {idea}\n"
        if creator_take.strip():
            user_prompt += f"Creator's Original Take / Worked Example (include in script): {creator_take.strip()}\n"
        user_prompt += f"Target Format: {chosen_fmt.label} (beats: {list(chosen_fmt.beats)}, preferred cards: {list(chosen_fmt.preferred_cards)})\n"
        if avoid_examples:
            used_str = "; ".join(str(sig) for sig in list(avoid_examples)[:5])
            user_prompt += (
                f"CRITICAL: You MUST pick DIFFERENT example inputs (different amount, rate, or years) "
                f"from these already-used examples: {used_str}. "
                "For example, use ₹3,000/month or ₹10,000/month for 15 years instead of ₹5,000 for 10 years.\n"
            )
        if feedback:
            user_prompt += f"\nFix this validation error from your previous draft: {feedback}\n"

        resp_a: LLMResponse = adapter.complete_json(SYSTEM_ENGLISH_STORYBOARD, user_prompt, temperature=0.3)
        step_a_secs += resp_a.wall_seconds
        total_prompt_tok += resp_a.prompt_tokens
        total_comp_tok += resp_a.completion_tokens

        try:
            raw_plan = json.loads(_strip_json_fences(resp_a.text))
            calculations = _compute_calculations(raw_plan.get("calc_requests", []))
            if avoid_examples and _example_signature(calculations) in avoid_examples:
                raise ValueError("Example numbers match a previous video; pick different example amounts/tenure.")

            scenes = raw_plan.get("scenes", [])
            if len(scenes) < 5:
                raise ValueError(f"Expected 5 or 6 scenes covering all 5 beats, got only {len(scenes)}. Output all 5 scenes s1..s5.")
            _inject_calculations(scenes, calculations)

            from src.script.validators import _collect_allowed_numbers_from_calcs
            hook_opts = [h for h in (raw_plan.get("hook_options") or []) if isinstance(h, str)]
            best_hook = _select_best_hook(
                hook_opts,
                _collect_allowed_numbers_from_calcs(calculations),
            )
            if best_hook and scenes and scenes[0].get("beat") == "hook":
                scenes[0]["english_text"] = best_hook
                _inject_calculations(scenes, calculations)

            temp_scenes = [
                {
                    **s,
                    "telugu_text": s.get("english_text", "తెలుగు"),
                    "voice_text": "తెలుగు",
                }
                for s in scenes
            ]
            meta_dict = _ensure_disclaimer(dict(raw_plan.get("metadata", {})), fallback_title=raw_plan.get("title", idea))

            candidate = Storyboard(
                idea=idea,
                title=raw_plan.get("title", idea),
                hook_options=hook_opts,
                beats=raw_plan.get("beats", ["hook", "problem", "concept", "example", "cta"]),
                scenes=temp_scenes,
                calculations=calculations,
                assumptions=[c.assumption for c in calculations],
                style=style,
                metadata=Metadata(**meta_dict),
            )
            _sanitize_storyboard(candidate)
            validate_variety(candidate)
            validate_hook_and_compliance(candidate)
            validate_numbers_in_script(candidate)

            ok_budget, word_count, reason = check_word_budget(candidate, min_words=70, max_words=125)
            if not ok_budget:
                if attempt == max_attempts and 65 <= word_count <= 125:
                    break
                raise ValueError(
                    f"Word budget error: {reason} Shorten each scene to 16-20 words so total is 95-105 words."
                )
            break
        except Exception as exc:
            feedback = str(exc)
            if attempt == max_attempts:
                raise

    # Step (b): Rewrite into natural spoken Telugu (meeru register) + pure Telugu voice_text
    te_feedback = ""
    telugu_by_id: dict[str, dict[str, str]] = {}
    for te_attempt in range(1, 6):
        telugu_input = json.dumps(
            {
                "idea": idea,
                "feedback": te_feedback,
                "scenes": [
                    {"id": s["id"], "beat": s["beat"], "english_text": s["english_text"]}
                    for s in raw_plan["scenes"]
                ],
            },
            ensure_ascii=False,
        )
        resp_b: LLMResponse = adapter.complete_json(SYSTEM_TELUGU_REWRITE, telugu_input, temperature=0.25)
        step_b_secs += resp_b.wall_seconds
        total_prompt_tok += resp_b.prompt_tokens
        total_comp_tok += resp_b.completion_tokens

        try:
            telugu_data = json.loads(_strip_json_fences(resp_b.text))
            telugu_by_id = {
                item["id"]: {
                    "telugu_text": _normalize_unicode_punctuation(item["telugu_text"]),
                    "voice_text": _normalize_unicode_punctuation(item["voice_text"]),
                }
                for item in telugu_data.get("scenes", [])
            }
            for s in raw_plan["scenes"]:
                entry = telugu_by_id[s["id"]]
                validate_telugu_text(entry["telugu_text"], field_name=f"{s['id']}.telugu_text")
                validate_voice_text(entry["voice_text"])
            break
        except Exception as exc:
            te_feedback = f"Fix this Telugu/voice_text error: {exc}"
            if te_attempt == 5:
                raise

    final_scenes = []
    for s in raw_plan["scenes"]:
        entry = telugu_by_id[s["id"]]
        final_scenes.append(
            {
                **s,
                "telugu_text": entry["telugu_text"],
                "voice_text": entry["voice_text"],
                "seconds": None,
            }
        )

    meta_dict = _ensure_disclaimer(dict(raw_plan.get("metadata", {})), fallback_title=raw_plan.get("title", idea))
    resolved_sources = [str(x).strip() for x in (sources or raw_plan.get("sources") or ["AMFI India", "SEBI Investor Education"]) if str(x).strip()][:3]
    storyboard = Storyboard(
        idea=idea,
        title=raw_plan.get("title", idea),
        format_id=chosen_fmt.format_id,
        layout_mode=chosen_fmt.layout_mode,
        creator_take=creator_take.strip(),
        sources=resolved_sources or ["SEBI Investor Education"],
        hook_options=raw_plan.get("hook_options", []),
        beats=raw_plan.get("beats", ["hook", "problem", "concept", "example", "cta"]),
        scenes=final_scenes,
        calculations=calculations,
        assumptions=[c.assumption for c in calculations],
        style=style,
        metadata=Metadata(**meta_dict),
    )
    _sanitize_storyboard(storyboard)
    validate_variety(storyboard)
    validate_hook_and_compliance(storyboard)
    validate_numbers_in_script(storyboard)

    if avoid_examples is not None:
        avoid_examples.add(_example_signature(calculations))

    eng_words = sum(count_words(s.english_text) for s in storyboard.scenes)
    tel_words = sum(count_words(s.telugu_text) for s in storyboard.scenes)

    stats = GenerationStats(
        provider=adapter.provider_name,
        model=adapter.model,
        step_a_seconds=round(step_a_secs, 2),
        step_b_seconds=round(step_b_secs, 2),
        total_seconds=round(step_a_secs + step_b_secs, 2),
        total_prompt_tokens=total_prompt_tok,
        total_completion_tokens=total_comp_tok,
        total_tokens=total_prompt_tok + total_comp_tok,
        english_words=eng_words,
        telugu_words=tel_words,
        attempts=attempts,
    )
    return storyboard, stats
