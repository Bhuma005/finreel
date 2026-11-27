"""Unit tests for Phase 3 finance math, schema, variety rules, length-fit, and validators."""

from __future__ import annotations

import pytest

from src.script.finance import (
    annual_spending,
    compound_interest,
    emergency_fund_target,
    emi,
    fd_rd_future_value,
    inflation_adjusted_value,
    sip_future_value,
)
from src.script.length_fit import check_word_budget, estimate_duration_seconds, fit_storyboard_length
from src.script.schema import REQUIRED_DISCLAIMER, Metadata, Scene, Storyboard
from src.script.validators import (
    validate_hook_and_compliance,
    validate_indian_number_format,
    validate_numbers_in_script,
    validate_telugu_text,
    validate_voice_text,
)
from src.script.variety import pick_variety_style, validate_variety


def test_sip_5000_12pct_10yrs_start_of_month() -> None:
    rec = sip_future_value(monthly_investment=5000, annual_rate_pct=12.0, years=10, timing="start")
    assert abs(rec.result["future_value"] - 1161695) <= 1
    assert rec.result["future_value_formatted"] == "₹11,61,695"
    assert "start of each month" in rec.assumption


def test_fd_6_5pct_10yrs_matches_8_4_lakhs() -> None:
    rec_start = fd_rd_future_value(
        monthly_deposit=5000,
        annual_rate_pct=6.5,
        years=10,
        compounding="quarterly",
        timing="start",
    )
    rec_end = fd_rd_future_value(
        monthly_deposit=5000,
        annual_rate_pct=6.5,
        years=10,
        compounding="quarterly",
        timing="end",
    )
    assert rec_start.result["future_value_lakhs"] == 8.4
    assert rec_end.result["future_value_lakhs"] == 8.4


def test_other_finance_calculators() -> None:
    ci = compound_interest(100000, 8.0, 5, compounding="quarterly")
    assert ci.result["final_amount"] > 148000

    inf = inflation_adjusted_value(100000, 6.0, 10)
    assert inf.result["purchasing_power_today_rs"] < 60000
    assert inf.result["future_cost_rs"] > 175000

    loan = emi(1000000, 9.0, 10)
    assert 12600 <= loan.result["monthly_emi"] <= 12700

    upi = annual_spending(200, "day", 1)
    assert upi.result["total_spending"] == 73000

    ef = emergency_fund_target(30000, 6)
    assert ef.result["target_amount_formatted"] == "₹1,80,000"


def _make_storyboard(
    components: list[str],
    words_per_scene: int = 19,
    hook_text: str = "Why do ₹5,000 monthly savings differ? Let us compare.",
    example_text: str | None = None,
) -> Storyboard:
    beats = ["hook", "problem", "concept", "example", "cta"]
    filler = " ".join(["word"] * words_per_scene)
    calcs = [sip_future_value(5000, 12.0, 10, timing="start")]
    scenes = [
        Scene(
            id=f"s{i+1}",
            beat=beats[i],
            english_text=hook_text if i == 0 else (example_text if i == 3 and example_text else filler),
            telugu_text="మీరు ₹11,61,695 చూడండి" if i == 3 else "మీరు తెలుసుకోండి",
            voice_text="మీరు పదకొండు లక్షల చూడండి" if i == 3 else "మీరు తెలుసుకోండి",
            english_caption="Two three words",
            component=components[i],
        )
        for i in range(5)
    ]
    return Storyboard(
        idea="SIP vs FD",
        title="SIP vs FD comparison",
        beats=beats,
        scenes=scenes,
        calculations=calcs,
        assumptions=[calcs[0].assumption],
        style=pick_variety_style(1),
        metadata=Metadata(
            title="SIP vs FD compared",
            description=f"Compare SIP and FD. {REQUIRED_DISCLAIMER}",
            hashtags=["#SIP", "#FD", "#TeluguFinance", "#PersonalFinance", "#Money"],
        ),
    )


def test_variety_rules_reject_consecutive_or_few_components() -> None:
    good = _make_storyboard(["BigNumber", "BarChart", "FullScreenCard", "Comparison", "Checklist"])
    validate_variety(good)

    consecutive = _make_storyboard(["BigNumber", "BigNumber", "FullScreenCard", "Comparison", "Checklist"])
    with pytest.raises(ValueError, match="twice in a row"):
        validate_variety(consecutive)

    too_few = _make_storyboard(["BigNumber", "BarChart", "BigNumber", "BarChart", "BigNumber"])
    with pytest.raises(ValueError, match="at least 3 distinct"):
        validate_variety(too_few)


def test_number_safety_and_indian_format_validators() -> None:
    bad_num = _make_storyboard(
        ["BigNumber", "BarChart", "FullScreenCard", "Comparison", "Checklist"],
        example_text="Invest ₹5,000 monthly and get ₹5,359 in one year.",
    )
    with pytest.raises(ValueError, match="Unauthorized number '5359'"):
        validate_numbers_in_script(bad_num)

    with pytest.raises(ValueError, match="Western number format"):
        validate_indian_number_format("Target is ₹180,000 for emergencies.")


def test_hook_ban_list_and_telugu_validators() -> None:
    banned_sb = _make_storyboard(
        ["BigNumber", "BarChart", "FullScreenCard", "Comparison", "Checklist"],
        hook_text="Want your money to grow while you sleep?",
    )
    with pytest.raises(ValueError, match="Banned phrase"):
        validate_hook_and_compliance(banned_sb)

    with pytest.raises(ValueError, match="stray non-Telugu"):
        validate_telugu_text("ఇది చాలా বেস্ট ఆప్షన్")

    with pytest.raises(ValueError, match="nuvvu"):
        validate_telugu_text("నువ్వు ఇప్పుడే తెలుసుకో")

    with pytest.raises(ValueError, match="Latin word"):
        validate_voice_text("మీరు SIP గురించి తెలుసుకోండి")

    with pytest.raises(ValueError, match="Digit found"):
        validate_voice_text("మీరు 10 సంవత్సరాలు వేచి ఉండండి")


def test_metadata_requires_disclaimer_and_hashtags() -> None:
    with pytest.raises(ValueError, match="Educational only"):
        Metadata(
            title="Test",
            description="Missing disclaimer.",
            hashtags=["#a", "#b", "#c", "#d", "#e"],
        )


def test_length_fit_interface() -> None:
    short = _make_storyboard(["BigNumber", "BarChart", "FullScreenCard", "Comparison", "Checklist"], words_per_scene=10)
    ok, count, _ = check_word_budget(short)
    assert not ok and count < 90
    assert estimate_duration_seconds(100) > 40.0

    fitted = fit_storyboard_length(
        short,
        lambda sb, reason: _make_storyboard(
            ["BigNumber", "BarChart", "FullScreenCard", "Comparison", "Checklist"],
            words_per_scene=22,
        ),
    )
    ok_after, count_after, _ = check_word_budget(fitted)
    assert ok_after and 90 <= count_after <= 110
