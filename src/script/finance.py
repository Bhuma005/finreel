"""Deterministic financial calculations in Python (never computed by the LLM)."""

from __future__ import annotations

import inspect
from typing import Any, Literal

from src.script.schema import CalculationRecord

CompoundingConvention = Literal["quarterly", "monthly", "annual"]
PaymentTiming = Literal["start", "end"]


def _format_inr(amount: int) -> str:
    """Format an integer rupee amount using Indian digit grouping (e.g. 11,61,695)."""
    s = str(abs(amount))
    if len(s) <= 3:
        formatted = s
    else:
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        formatted = ",".join(reversed(groups)) + "," + last3
    return f"-₹{formatted}" if amount < 0 else f"₹{formatted}"


def _effective_monthly_rate(annual_rate_pct: float, compounding: CompoundingConvention) -> float:
    r = annual_rate_pct / 100.0
    if compounding == "monthly":
        return r / 12.0
    if compounding == "quarterly":
        return (1.0 + r / 4.0) ** (1.0 / 3.0) - 1.0
    if compounding == "annual":
        return (1.0 + r) ** (1.0 / 12.0) - 1.0
    raise ValueError(f"Unsupported compounding convention: {compounding}")


def sip_future_value(
    monthly_investment: float,
    annual_rate_pct: float,
    years: int,
    timing: PaymentTiming = "start",
) -> CalculationRecord:
    """Compute SIP future value with monthly compounding."""
    if monthly_investment <= 0 or years <= 0 or annual_rate_pct < 0:
        raise ValueError("monthly_investment and years must be > 0, annual_rate_pct >= 0")

    n = years * 12
    r = (annual_rate_pct / 100.0) / 12.0
    if r == 0:
        fv = monthly_investment * n
    else:
        fv = monthly_investment * (((1.0 + r) ** n - 1.0) / r)
        if timing == "start":
            fv *= 1.0 + r

    invested = round(monthly_investment * n)
    fv_rounded = round(fv)
    gain = fv_rounded - invested
    timing_label = "start of each month" if timing == "start" else "end of each month"

    return CalculationRecord(
        calc_type="sip_future_value",
        inputs={
            "monthly_investment": monthly_investment,
            "annual_rate_pct": annual_rate_pct,
            "years": years,
            "timing": timing,
        },
        result={
            "future_value": fv_rounded,
            "future_value_formatted": _format_inr(fv_rounded),
            "future_value_lakhs": round(fv_rounded / 100_000, 1),
            "total_invested": invested,
            "total_invested_formatted": _format_inr(invested),
            "estimated_gain": gain,
        },
        formula="FV = P * [((1 + r)^n - 1) / r] * (1 + r)" if timing == "start" else "FV = P * [((1 + r)^n - 1) / r]",
        assumption=f"Monthly SIP at {annual_rate_pct}% p.a., invested at the {timing_label} for {years} years; illustrative, not guaranteed.",
    )


def fd_rd_future_value(
    monthly_deposit: float,
    annual_rate_pct: float,
    years: int,
    compounding: CompoundingConvention = "quarterly",
    timing: PaymentTiming = "start",
) -> CalculationRecord:
    """Compute recurring/monthly FD-style future value under Indian quarterly compounding by default."""
    if monthly_deposit <= 0 or years <= 0 or annual_rate_pct < 0:
        raise ValueError("monthly_deposit and years must be > 0, annual_rate_pct >= 0")

    n = years * 12
    r_m = _effective_monthly_rate(annual_rate_pct, compounding)
    if r_m == 0:
        fv = monthly_deposit * n
    else:
        fv = monthly_deposit * (((1.0 + r_m) ** n - 1.0) / r_m)
        if timing == "start":
            fv *= 1.0 + r_m

    invested = round(monthly_deposit * n)
    fv_rounded = round(fv)
    timing_label = "start of each month" if timing == "start" else "end of each month"

    r_eff_formula = {
        "quarterly": "(1 + r/4)^(1/3) - 1",
        "monthly": "r / 12",
        "annual": "(1 + r)^(1/12) - 1",
    }[compounding]
    return CalculationRecord(
        calc_type="fd_rd_future_value",
        inputs={
            "monthly_deposit": monthly_deposit,
            "annual_rate_pct": annual_rate_pct,
            "years": years,
            "compounding": compounding,
            "timing": timing,
        },
        result={
            "future_value": fv_rounded,
            "future_value_formatted": _format_inr(fv_rounded),
            "future_value_lakhs": round(fv_rounded / 100_000, 1),
            "total_invested": invested,
            "total_invested_formatted": _format_inr(invested),
        },
        formula=(
            f"FV = P * [((1 + r_eff)^n - 1) / r_eff]{' * (1 + r_eff)' if timing == 'start' else ''}, "
            f"r_eff = {r_eff_formula}"
        ),
        assumption=f"Recurring deposit / FD-equivalent at {annual_rate_pct}% p.a. with {compounding} compounding, deposited at the {timing_label} for {years} years; illustrative.",
    )


def compound_interest(
    principal: float,
    annual_rate_pct: float,
    years: int,
    compounding: CompoundingConvention = "quarterly",
) -> CalculationRecord:
    """Compute lump-sum compound interest with explicit compounding convention."""
    if principal <= 0 or years <= 0 or annual_rate_pct < 0:
        raise ValueError("principal and years must be > 0, annual_rate_pct >= 0")

    periods_per_year = {"quarterly": 4, "monthly": 12, "annual": 1}[compounding]
    r = annual_rate_pct / 100.0
    amount = principal * ((1.0 + r / periods_per_year) ** (periods_per_year * years))
    amount_rounded = round(amount)
    interest = amount_rounded - round(principal)

    return CalculationRecord(
        calc_type="compound_interest",
        inputs={
            "principal": principal,
            "annual_rate_pct": annual_rate_pct,
            "years": years,
            "compounding": compounding,
        },
        result={
            "final_amount": amount_rounded,
            "final_amount_formatted": _format_inr(amount_rounded),
            "final_amount_lakhs": round(amount_rounded / 100_000, 1),
            "interest_earned": interest,
        },
        formula="A = P * (1 + r / m)^(m * t)",
        assumption=f"Lump-sum ₹{round(principal):,} at {annual_rate_pct}% p.a. with {compounding} compounding for {years} years; illustrative.",
    )


def inflation_adjusted_value(
    amount: float,
    annual_inflation_pct: float,
    years: int,
) -> CalculationRecord:
    """Compute both future cost and future purchasing power of today's amount."""
    if amount <= 0 or years <= 0 or annual_inflation_pct < 0:
        raise ValueError("amount and years must be > 0, annual_inflation_pct >= 0")

    factor = (1.0 + annual_inflation_pct / 100.0) ** years
    purchasing_power = round(amount / factor)
    future_cost = round(amount * factor)

    return CalculationRecord(
        calc_type="inflation_adjusted_value",
        inputs={
            "amount": amount,
            "annual_inflation_pct": annual_inflation_pct,
            "years": years,
        },
        result={
            "purchasing_power_today_rs": purchasing_power,
            "purchasing_power_formatted": _format_inr(purchasing_power),
            "future_cost_rs": future_cost,
            "future_cost_formatted": _format_inr(future_cost),
        },
        formula="Purchasing Power = Amount / (1 + i)^t; Future Cost = Amount * (1 + i)^t",
        assumption=f"Assumes constant {annual_inflation_pct}% annual inflation over {years} years; illustrative.",
    )


def emi(
    principal: float,
    annual_rate_pct: float,
    years: int,
) -> CalculationRecord:
    """Compute monthly loan EMI and total interest payable."""
    if principal <= 0 or years <= 0 or annual_rate_pct < 0:
        raise ValueError("principal and years must be > 0, annual_rate_pct >= 0")

    n = years * 12
    r = (annual_rate_pct / 100.0) / 12.0
    if r == 0:
        monthly_emi = principal / n
    else:
        pow_term = (1.0 + r) ** n
        monthly_emi = principal * r * pow_term / (pow_term - 1.0)

    emi_rounded = round(monthly_emi)
    total_payment = round(monthly_emi * n)
    total_interest = total_payment - round(principal)

    return CalculationRecord(
        calc_type="emi",
        inputs={"principal": principal, "annual_rate_pct": annual_rate_pct, "years": years},
        result={
            "monthly_emi": emi_rounded,
            "monthly_emi_formatted": _format_inr(emi_rounded),
            "total_payment": total_payment,
            "total_interest": total_interest,
        },
        formula="EMI = P * r * (1 + r)^n / ((1 + r)^n - 1)",
        assumption=f"Fixed {annual_rate_pct}% p.a. reducing-balance loan over {years} years ({n} monthly EMIs).",
    )


def annual_spending(
    amount_per_unit: float,
    unit: Literal["day", "week", "month"] = "day",
    years: int = 1,
) -> CalculationRecord:
    """Compute total spending over `years` from a recurring daily/weekly/monthly spend."""
    if amount_per_unit <= 0 or years <= 0:
        raise ValueError("amount_per_unit and years must be > 0")
    units_per_year = {"day": 365, "week": 52, "month": 12}[unit]
    total = round(amount_per_unit * units_per_year * years)
    return CalculationRecord(
        calc_type="annual_spending",
        inputs={"amount_per_unit": amount_per_unit, "unit": unit, "years": years},
        result={
            "total_spending": total,
            "total_spending_formatted": _format_inr(total),
            "total_spending_lakhs": round(total / 100_000, 1),
        },
        formula=f"Total = {amount_per_unit} * {units_per_year} * {years}",
        assumption=f"Assumes ₹{round(amount_per_unit):,} per {unit} every {unit} for {years} year(s); illustrative.",
    )


def emergency_fund_target(
    monthly_expense: float,
    months: int = 6,
) -> CalculationRecord:
    """Compute emergency fund target for N months of essential expenses."""
    if monthly_expense <= 0 or months <= 0:
        raise ValueError("monthly_expense and months must be > 0")
    target = round(monthly_expense * months)
    return CalculationRecord(
        calc_type="emergency_fund_target",
        inputs={"monthly_expense": monthly_expense, "months": months},
        result={
            "target_amount": target,
            "target_amount_formatted": _format_inr(target),
            "target_amount_lakhs": round(target / 100_000, 1),
        },
        formula="Target = monthly_expense * months",
        assumption=f"Covers {months} months of essential expenses at ₹{round(monthly_expense):,}/month; illustrative.",
    )


def run_calculation(calc_type: str, params: dict[str, Any]) -> CalculationRecord:
    """Dispatch a calculation chosen by the script planner to Python math."""
    normalized = dict(params)
    for alias in (
        "annual_rate",
        "annual_return",
        "annual_return_percent",
        "annual_return_pct",
        "expected_return",
        "expected_return_pct",
        "return_pct",
        "rate_percent",
        "rate_pct",
        "rate",
        "annual_interest_rate",
        "interest_rate",
    ):
        if alias in normalized and "annual_rate_pct" not in normalized and calc_type != "inflation_adjusted_value":
            normalized["annual_rate_pct"] = normalized.pop(alias)
    if calc_type == "inflation_adjusted_value":
        for alias in ("principal", "initial_amount", "present_value", "current_amount", "value"):
            if alias in normalized and "amount" not in normalized:
                normalized["amount"] = normalized.pop(alias)
        for alias in (
            "annual_rate_pct",
            "annual_rate",
            "annual_inflation_rate",
            "inflation_rate_pct",
            "inflation_percent",
            "inflation_pct",
            "inflation_rate",
            "inflation",
            "rate_percent",
            "rate",
        ):
            if alias in normalized and "annual_inflation_pct" not in normalized:
                normalized["annual_inflation_pct"] = normalized.pop(alias)
    for alias in ("duration_years", "tenure_years"):
        if alias in normalized and "years" not in normalized:
            normalized["years"] = normalized.pop(alias)
    if calc_type == "sip_future_value":
        for alias in ("monthly_amount", "monthly_contribution"):
            if alias in normalized and "monthly_investment" not in normalized:
                normalized["monthly_investment"] = normalized.pop(alias)
    if calc_type == "fd_rd_future_value":
        for alias in ("monthly_amount", "monthly_contribution"):
            if alias in normalized and "monthly_deposit" not in normalized:
                normalized["monthly_deposit"] = normalized.pop(alias)

    dispatch = {
        "sip_future_value": sip_future_value,
        "fd_rd_future_value": fd_rd_future_value,
        "compound_interest": compound_interest,
        "inflation_adjusted_value": inflation_adjusted_value,
        "emi": emi,
        "annual_spending": annual_spending,
        "emergency_fund_target": emergency_fund_target,
    }
    fn = dispatch.get(calc_type)
    if fn is None:
        raise ValueError(f"Unknown calculation type: {calc_type}")
    valid_keys = set(inspect.signature(fn).parameters.keys())
    filtered = {k: v for k, v in normalized.items() if k in valid_keys}
    return fn(**filtered)
