from types import SimpleNamespace

import pytest

from src.pipeline.youtube_qa import validate_render_specs


def _spec(**overrides):
    data = {
        "sentence_id": "s1",
        "voice_text": "Save money every month.",
        "caption": "Save money every month.",
        "component": "BigNumber",
        "data": {"value": 5000},
        "scene_mode": "visual",
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def test_youtube_qa_requires_verbatim_subtitles_and_unique_adjacent_visuals() -> None:
    validate_render_specs([_spec(), _spec(sentence_id="s2", voice_text="Start with a budget.", caption="Start with a budget.", data={"value": 1})])

    with pytest.raises(ValueError, match="exactly match"):
        validate_render_specs([_spec(caption="Save every month.")])

    with pytest.raises(ValueError, match="repeats the preceding visual"):
        validate_render_specs([_spec(), _spec(sentence_id="s2")])
