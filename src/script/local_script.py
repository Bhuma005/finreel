"""Build a storyboard from the user's complete script without a cloud LLM."""

from __future__ import annotations

import re

from src.script.schema import Metadata, REQUIRED_DISCLAIMER, Scene, Storyboard, VarietyStyle


def build_local_storyboard(script: str, creator_take: str = '', sources: list[str] | None = None) -> Storyboard:
    """Preserve the supplied narration; splitting it does not verify its claims or calculations."""
    text = ' '.join(script.split())
    if len(text.split()) < 40:
        raise ValueError('A complete script of at least 40 words is needed without an AI key. Paste your full narration, or add a Gemini or Groq key for a short idea.')

    sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z₹"\'])', text)
    parts: list[str] = []
    for sentence in sentences:
        remaining = sentence.strip()
        while len(remaining) > 170:
            cut = remaining.rfind(' ', 0, 170)
            if cut < 20:
                raise ValueError('A word in the script is too long. Please shorten it and try again.')
            parts.append(remaining[:cut].strip())
            remaining = remaining[cut:].strip()
        if remaining:
            parts.append(remaining)
    while len(parts) < 5:
        idx = max(range(len(parts)), key=lambda i: len(parts[i].split()))
        words = parts[idx].split()
        if len(words) < 2:
            raise ValueError('Please provide a complete script with at least five short phrases.')
        midpoint = len(words) // 2
        parts[idx:idx + 1] = [' '.join(words[:midpoint]), ' '.join(words[midpoint:])]

    beats = ['hook'] + ['concept'] * (len(parts) - 2) + ['cta']
    cards = ['FullScreenCard', 'Checklist', 'Timeline', 'StepList', 'BigNumber']
    scenes = []
    for index, (part, beat) in enumerate(zip(parts, beats)):
        caption = ' '.join(part.split()[:8]).rstrip('.,;:!?') or 'Finance explained'
        scenes.append(Scene(id=f's{index + 1}', beat=beat, english_text=part,
                            telugu_text='Not provided', voice_text=part,
                            english_caption=caption, component=cards[index % len(cards)],
                            component_data={'text': part, 'items': [part]},
                            seconds=max(2.0, len(part.split()) / 2.5)))
    title = ' '.join(parts[0].split()[:12]).strip(' .!?')[:100] or 'Finance explained'
    if len(title) < 3:
        title = 'Finance explained'
    return Storyboard(
        idea=text, title=title, format_id='user-script', layout_mode='classic-card',
        creator_take=creator_take, sources=sources or ['Sources not provided; verify claims before publishing'],
        beats=['hook', 'concept', 'cta'], scenes=scenes,
        assumptions=['User-provided narration; financial claims and calculations require review.'],
        style=VarietyStyle(seed=0, palette_variant='mint', font_pairing='sans', motion_style='gentle', photo_motion_direction='none'),
        metadata=Metadata(title=title, description=f'An educational finance explainer. {REQUIRED_DISCLAIMER}',
                          hashtags=['#Finance', '#FinancialEducation', '#Money', '#Saving', '#Explained']),
    )
