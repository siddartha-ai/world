"""Scenario engine and model calculations (ADR-0032): formulas, cases, sensitivity,
boundaries and reproducibility. Pure functions; no database."""

import math

import pytest

from worldnexus.modules.scenarios import engine
from worldnexus.modules.scenarios.engine import ParameterValue, ScenarioInputError
from worldnexus.modules.scenarios.library import (
    ELECTRICITY_PRICE_INCREASE,
    INDUSTRIAL_DISASTER,
    MODELS,
    OIL_PRICE_SHOCK,
    SHIPPING_DISRUPTION,
    TRADE_RESTRICTION,
    get_model,
    latest_models,
)


def _defaults(model: engine.ScenarioModel, **values: float) -> dict[str, float]:
    base = {p.key: p.default for p in model.parameters}
    base.update(values)
    return base


def _fixed(**values: float) -> dict[str, ParameterValue]:
    return {key: ParameterValue(v, v, v) for key, v in values.items()}


# --- shared helpers -------------------------------------------------------------------


def test_shock_path_ramps_then_decays() -> None:
    assert engine.shock_path(40, 4, 50, 6) == [0.0, 10.0, 20.0, 30.0, 40.0, 20.0, 10.0]


def test_shock_path_with_no_ramp_peaks_in_period_one() -> None:
    assert engine.shock_path(10, 0, 100, 3) == [0.0, 10.0, 10.0, 10.0]
    assert engine.shock_path(10, 0, 0, 2) == [0.0, 10.0, 0.0]


def test_summary_finds_the_value_furthest_from_zero() -> None:
    summary = engine.summarize([0.0, -2.0, 5.0, -5.0, 1.0])
    assert (summary.peak, summary.peak_period, summary.final) == (5.0, 2, 1.0)
    assert summary.mean == pytest.approx(-0.25)


# --- model formulas -------------------------------------------------------------------


def test_oil_shock_passes_through_fuel_to_costs_and_prices() -> None:
    series = OIL_PRICE_SHOCK.compute(
        _defaults(OIL_PRICE_SHOCK, shock_pct=50, ramp_months=1, retention_pct=80,
                  fuel_pass_through_pct=60, energy_cost_share_pct=10, fuel_cpi_weight_pct=5),
        3,
    )  # fmt: skip
    assert series["crude_price_pct"] == pytest.approx([0, 50, 40, 32])
    assert series["fuel_price_pct"] == pytest.approx([0, 30, 24, 19.2])
    assert series["industry_input_cost_pct"] == pytest.approx([0, 3, 2.4, 1.92])
    assert series["consumer_prices_pct"] == pytest.approx([0, 1.5, 1.2, 0.96])


def test_oil_price_fall_gives_negative_changes() -> None:
    series = OIL_PRICE_SHOCK.compute(_defaults(OIL_PRICE_SHOCK, shock_pct=-40), 2)
    assert all(v <= 0 for v in series["industry_input_cost_pct"])


def test_shipping_inventory_covers_lost_supply_until_it_runs_out() -> None:
    values = _defaults(
        SHIPPING_DISRUPTION, capacity_loss_pct=50, duration_weeks=4, recovery_weeks=0,
        route_trade_share_pct=20, freight_elasticity=2, freight_cost_share_pct=10,
        inventory_weeks=1,
    )  # fmt: skip
    series = SHIPPING_DISRUPTION.compute(values, 5)
    assert series["route_capacity_pct"] == pytest.approx([0, -50, -50, -50, -50, 0])
    assert series["freight_rate_pct"] == pytest.approx([0, 100, 100, 100, 100, 0])
    assert series["import_cost_pct"] == pytest.approx([0, 2, 2, 2, 2, 0])
    # One week of stock covers two weeks of a 50% loss; then 50% of 20% goes undelivered.
    assert series["supply_shortfall_pct"] == pytest.approx([0, 0, 0, -10, -10, 0])


def test_shipping_recovery_is_linear() -> None:
    values = _defaults(SHIPPING_DISRUPTION, capacity_loss_pct=40, duration_weeks=1,
                       recovery_weeks=4)  # fmt: skip
    series = SHIPPING_DISRUPTION.compute(values, 6)
    assert series["route_capacity_pct"] == pytest.approx([0, -40, -30, -20, -10, 0, 0])


def test_electricity_bill_nets_out_the_demand_response() -> None:
    values = _defaults(
        ELECTRICITY_PRICE_INCREASE, increase_pct=100, phase_in_months=1, retention_pct=100,
        demand_elasticity=-0.2, electricity_cost_share_pct=10, pass_through_pct=40,
    )  # fmt: skip
    series = ELECTRICITY_PRICE_INCREASE.compute(values, 1)
    assert series["electricity_use_pct"] == pytest.approx([0, -20])
    # (1 + 1.0) * (1 - 0.2) - 1 = 60% higher bill; 10% of costs -> 6%.
    assert series["industry_cost_pct"] == pytest.approx([0, 6])
    assert series["output_price_pct"] == pytest.approx([0, 2.4])
    assert series["absorbed_cost_pct"] == pytest.approx([0, 3.6])


def test_electricity_use_never_falls_below_minus_100_percent() -> None:
    values = _defaults(ELECTRICITY_PRICE_INCREASE, increase_pct=300, demand_elasticity=-1,
                       phase_in_months=0)  # fmt: skip
    series = ELECTRICITY_PRICE_INCREASE.compute(values, 2)
    assert min(series["electricity_use_pct"]) == -100
    assert min(series["industry_cost_pct"]) >= -values["electricity_cost_share_pct"]


def test_disaster_replacement_starts_after_the_lag() -> None:
    values = _defaults(
        INDUSTRIAL_DISASTER, capacity_lost_pct=50, region_output_share_pct=20,
        recovery_months=4, substitution_pct=50, substitution_lag_months=2, price_response=2,
    )  # fmt: skip
    series = INDUSTRIAL_DISASTER.compute(values, 5)
    assert series["regional_capacity_pct"] == pytest.approx([0, -50, -37.5, -25, -12.5, 0])
    # 20% of the lost capacity; half of it replaced from period 3 (1 + lag) on.
    assert series["industry_supply_pct"] == pytest.approx([0, -10, -7.5, -2.5, -1.25, 0])
    assert series["industry_price_pct"] == pytest.approx([0, 20, 15, 5, 2.5, 0])


def test_trade_restriction_costs_fall_as_sourcing_shifts() -> None:
    values = _defaults(
        TRADE_RESTRICTION, tariff_pct=20, quota_cut_pct=10, import_share_pct=50,
        tariff_incidence_pct=100, substitution_max_pct=50, substitution_months=2,
        substitute_premium_pct=10,
    )  # fmt: skip
    series = TRADE_RESTRICTION.compute(values, 3)
    # t=1: 25% shifted: 0.375 * 20 + 0.5 * 0.25 * 10 = 8.75
    assert series["input_cost_pct"] == pytest.approx([0, 8.75, 7.5, 7.5])
    assert series["restricted_dependence_pct"] == pytest.approx([50, 37.5, 25, 25])
    assert series["input_supply_pct"] == pytest.approx([0, -3.75, -2.5, -2.5])


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.key)
def test_no_shock_means_no_change(model: engine.ScenarioModel) -> None:
    zeros = {p.key: 0.0 for p in model.parameters if p.group == "shock" and p.minimum <= 0}
    if model is INDUSTRIAL_DISASTER:
        zeros = {"capacity_lost_pct": 0.0}
    if model is SHIPPING_DISRUPTION:
        zeros = {"capacity_loss_pct": 0.0}
    series = model.compute(_defaults(model, **zeros), model.horizon.default)
    for key, points in series.items():
        if key == "restricted_dependence_pct":
            continue  # a level, not a change
        assert all(v == 0 for v in points), key


# --- cases, sensitivity, validation --------------------------------------------------


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.key)
def test_cases_are_ordered_on_the_headline_metric(model: engine.ScenarioModel) -> None:
    results = engine.run(model, {}, model.horizon.default)
    assert [c.case for c in results.cases] == ["best", "base", "worst"]
    peaks = {c.case: abs(c.summary[model.headline_metric].peak) for c in results.cases}
    assert peaks["best"] <= peaks["base"] <= peaks["worst"]
    assert results.periods == list(range(model.horizon.default + 1))


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.key)
def test_every_model_runs_at_its_bounds(model: engine.ScenarioModel) -> None:
    for pick in ("minimum", "maximum"):
        values = {
            p.key: ParameterValue(getattr(p, pick), getattr(p, pick), getattr(p, pick))
            for p in model.parameters
        }
        for horizon in (model.horizon.minimum, model.horizon.maximum):
            results = engine.run(model, values, horizon)
            for case in results.cases:
                for points in case.series.values():
                    assert len(points) == horizon + 1
                    assert all(math.isfinite(v) for v in points)


def test_cases_use_the_unfavourable_end_for_worst() -> None:
    inputs = {
        "shock_pct": ParameterValue(50, 20, 90),
        "inventory_weeks": ParameterValue(2, 1, 4),
    }
    oil = engine.case_values(
        OIL_PRICE_SHOCK, engine.resolve_inputs(OIL_PRICE_SHOCK, _sub(inputs, "shock_pct"))
    )
    assert (oil["best"]["shock_pct"], oil["worst"]["shock_pct"]) == (20, 90)
    ship = engine.case_values(
        SHIPPING_DISRUPTION,
        engine.resolve_inputs(SHIPPING_DISRUPTION, _sub(inputs, "inventory_weeks")),
    )
    best_worst = (ship["best"]["inventory_weeks"], ship["worst"]["inventory_weeks"])
    assert best_worst == (4, 1)


def _sub(inputs: dict[str, ParameterValue], key: str) -> dict[str, ParameterValue]:
    return {key: inputs[key]}


def test_sensitivity_ranks_parameters_by_swing_and_skips_fixed_ones() -> None:
    inputs = _fixed(**{p.key: p.default for p in OIL_PRICE_SHOCK.parameters})
    inputs["shock_pct"] = ParameterValue(50, 40, 60)
    inputs["energy_cost_share_pct"] = ParameterValue(8, 4, 16)
    rows = engine.run(OIL_PRICE_SHOCK, inputs, 12).sensitivity
    assert [r.parameter for r in rows] == ["energy_cost_share_pct", "shock_pct"]
    top = rows[0]
    # 50 * 0.6 * 4% = 1.2; * 16% = 4.8.
    assert (top.headline_at_low, top.headline_at_high, top.swing) == (1.2, 4.8, 3.6)


@pytest.mark.parametrize(
    ("inputs", "message"),
    [
        ({"nope": ParameterValue(1, 1, 1)}, "unknown parameters"),
        ({"shock_pct": ParameterValue(400, 0, 400)}, "outside"),
        ({"shock_pct": ParameterValue(10, 20, 30)}, "between low and high"),
        ({"ramp_months": ParameterValue(1.5, 1, 2)}, "whole number"),
        ({"shock_pct": ParameterValue(math.nan, 0, 10)}, "finite"),
    ],
)
def test_bad_inputs_are_rejected(inputs: dict[str, ParameterValue], message: str) -> None:
    with pytest.raises(ScenarioInputError, match=message):
        engine.run(OIL_PRICE_SHOCK, inputs, 12)


@pytest.mark.parametrize("horizon", [0, 37])
def test_horizon_outside_the_model_range_is_rejected(horizon: int) -> None:
    with pytest.raises(ScenarioInputError, match="horizon"):
        engine.run(OIL_PRICE_SHOCK, {}, horizon)


def test_runs_are_reproducible_and_hashes_stable() -> None:
    inputs = engine.resolve_inputs(TRADE_RESTRICTION, {})
    first = engine.run(TRADE_RESTRICTION, inputs, 24)
    second = engine.run(TRADE_RESTRICTION, inputs, 24)
    assert first == second
    fingerprint = engine.input_fingerprint(TRADE_RESTRICTION, inputs, 24)
    assert engine.digest(fingerprint) == engine.digest(dict(reversed(fingerprint.items())))
    changed = {**inputs, "tariff_pct": ParameterValue(26, 10, 50)}
    assert engine.digest(engine.input_fingerprint(TRADE_RESTRICTION, changed, 24)) != (
        engine.digest(fingerprint)
    )


def test_results_have_no_negative_zero() -> None:
    results = engine.run(SHIPPING_DISRUPTION, {}, 26)
    for case in results.cases:
        for points in case.series.values():
            assert all(math.copysign(1, v) > 0 for v in points if v == 0)


def test_registry_finds_models_by_key_and_version() -> None:
    assert get_model("oil_price_shock") is OIL_PRICE_SHOCK
    assert get_model("oil_price_shock", 1) is OIL_PRICE_SHOCK
    assert get_model("oil_price_shock", 2) is None
    assert get_model("unknown") is None
    assert [m.key for m in latest_models()] == [m.key for m in MODELS]


@pytest.mark.parametrize("model", MODELS, ids=lambda m: m.key)
def test_specs_are_complete_and_self_consistent(model: engine.ScenarioModel) -> None:
    spec = model.spec()
    assert spec["headline_metric"] in {m.key for m in model.metrics}
    assert model.assumptions and model.formulas
    series = model.compute(_defaults(model), 1)
    assert set(series) == {m.key for m in model.metrics}


def test_parameter_defaults_must_lie_inside_bounds() -> None:
    with pytest.raises(ValueError, match="bounds"):
        engine.Parameter("x", "X", "%", "", 0, 10, 5, 6, 7, 1, "higher")
