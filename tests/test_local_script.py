from pathlib import Path

import pytest

from src.app.worker import default_stage_runner, storyboard_to_sentence_specs
from src.pipeline.youtube_qa import validate_render_specs
from src.script.local_script import build_local_storyboard
from src.script.schema import Storyboard


SCRIPT = ('Maya starts with ₹1,000 in an account. Imagine it earns 10% interest each year. '
          'After one year she has ₹1,100. In the second year, interest is calculated on that larger balance. '
          'She earns ₹110 more and ends with ₹1,210. This example assumes no fees or withdrawals. '
          'Actual returns can differ and the illustration is not a promise.')


def test_user_script_stays_exact_and_passes_voice_qa():
    board = build_local_storyboard(SCRIPT)
    assert ' '.join(scene.english_text for scene in board.scenes) == SCRIPT
    assert board.format_id == 'user-script'
    validate_render_specs(storyboard_to_sentence_specs(board))


def test_short_idea_without_key_explains_what_is_needed():
    with pytest.raises(ValueError, match='at least 40 words'):
        build_local_storyboard('Make a video about interest.')


def test_script_stage_works_without_cloud_keys(tmp_path: Path, monkeypatch):
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    monkeypatch.delenv('GROQ_API_KEY', raising=False)
    job = {'id': 'local', 'job_dir': str(tmp_path), 'idea': SCRIPT, 'creator_take': 'An example', 'sources': ''}
    default_stage_runner('script', job, {})
    board = Storyboard.model_validate_json((tmp_path / 'script.json').read_text(encoding='utf-8'))
    assert ' '.join(scene.english_text for scene in board.scenes) == SCRIPT
