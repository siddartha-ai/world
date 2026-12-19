"""The scenario models, version 1 (ADR-0032).

Each model is a small set of transparent formulas over percentages. Defaults are
placeholder assumptions chosen to make the mechanics visible, not estimates for
any real country, industry or market: WorldNexus holds no price, trade or cost
data to calibrate them with. Every saved run stores the model's key, version,
assumptions and formulas next to its inputs.

Adding or changing a formula means a new version (key, version + 1), never an
edit of a published one, so stored runs can still be recomputed.
"""

from collections.abc import Mapping
from typing import Final

from worldnexus.modules.scenarios.engine import (
    Horizon,
    Metric,
    Parameter,
    ScenarioModel,
    Series,
    shock_path,
)

PLACEHOLDER_NOTE: Final = (
    "Default values are placeholders that show how the model works, not estimates. "
    "Set every value and range for the situation you have in mind."
)
DIRECTION_NOTE: Final = (
    "Best and worst cases put every parameter at the favourable or unfavourable end of its "
    "range at once; they bound this model's output for those ranges and are not "
    "probabilities."
)


def _ints(v: Mapping[str, float], key: str) -> int:
    return int(v[key])


# --- crude oil price shock -------------------------------------------------------------


def _oil(v: Mapping[str, float], horizon: int) -> Series:
    crude = shock_path(v["shock_pct"], _ints(v, "ramp_months"), v["retention_pct"], horizon)
    fuel = [c * v["fuel_pass_through_pct"] / 100 for c in crude]
    return {
        "crude_price_pct": crude,
        "fuel_price_pct": fuel,
        "industry_input_cost_pct": [f * v["energy_cost_share_pct"] / 100 for f in fuel],
        "consumer_prices_pct": [f * v["fuel_cpi_weight_pct"] / 100 for f in fuel],
    }


OIL_PRICE_SHOCK: Final = ScenarioModel(
    key="oil_price_shock",
    version=1,
    title="Crude oil price shock",
    summary="A change in the crude oil price passes to fuel prices, then to an industry's "
    "input costs and to consumer prices.",
    parameters=(
        Parameter("shock_pct", "Crude price change at the peak", "%",
                  "Size of the crude price change against the baseline.",
                  -80, 300, 50, 30, 80, 1, "higher", "shock"),
        Parameter("ramp_months", "Months to reach the peak", "months",
                  "How long the price takes to reach the peak (0 or 1: at once).",
                  0, 12, 1, 0, 3, 1, "lower", "shock", integer=True),
        Parameter("retention_pct", "Shock kept each month after the peak", "%",
                  "Share of the price change still present one month later; 100 never eases.",
                  0, 100, 85, 70, 95, 1, "higher"),
        Parameter("fuel_pass_through_pct", "Pass-through to fuel prices", "%",
                  "Percent change in fuel prices per 100% change in crude.",
                  0, 150, 60, 40, 80, 1, "higher"),
        Parameter("energy_cost_share_pct", "Fuel share of the industry's costs", "%",
                  "Fuel and energy as a share of the selected industry's total costs.",
                  0, 100, 8, 5, 15, 0.5, "higher"),
        Parameter("fuel_cpi_weight_pct", "Fuel weight in consumer prices", "%",
                  "Fuel's weight in the consumer price basket.",
                  0, 30, 4, 3, 6, 0.1, "higher"),
    ),
    metrics=(
        Metric("crude_price_pct", "Crude price", "% vs baseline", "Crude oil price.", "higher"),
        Metric("fuel_price_pct", "Fuel prices", "% vs baseline", "Retail fuel prices.", "higher"),
        Metric("industry_input_cost_pct", "Industry input costs", "% vs baseline",
               "The selected industry's total input costs.", "higher"),
        Metric("consumer_prices_pct", "Consumer prices (fuel effect)", "% vs baseline",
               "Direct effect of fuel on consumer prices; no second-round effects.", "higher"),
    ),
    headline_metric="industry_input_cost_pct",
    horizon=Horizon("month", 1, 36, 12),
    assumptions=(
        "Pass-through is linear and immediate; no lags between crude, fuel and costs.",
        "No demand response, substitution, hedging, policy reaction or exchange-rate effect.",
        "Consumer prices include only the direct fuel effect, not knock-on price rises.",
        PLACEHOLDER_NOTE,
        DIRECTION_NOTE,
    ),
    formulas=(
        "crude(t) = shock * t / max(ramp, 1) until the peak, then shock * retention^(t - peak)",
        "fuel(t) = crude(t) * fuel_pass_through",
        "industry_input_cost(t) = fuel(t) * energy_cost_share",
        "consumer_prices(t) = fuel(t) * fuel_cpi_weight",
    ),
    related_categories=("energy", "geopolitics", "maritime"),
    compute=_oil,
)  # fmt: skip


# --- shipping route disruption --------------------------------------------------------


def _shipping(v: Mapping[str, float], horizon: int) -> Series:
    duration = _ints(v, "duration_weeks")
    recovery = _ints(v, "recovery_weeks")
    loss = v["capacity_loss_pct"] / 100
    route_share = v["route_trade_share_pct"] / 100
    stock = float(_ints(v, "inventory_weeks"))  # in weeks of the route's normal supply
    capacity, freight, landed, shortfall = [0.0], [0.0], [0.0], [0.0]
    for t in range(1, horizon + 1):
        if t <= duration:
            intensity = 1.0
        elif recovery > 0:
            intensity = max(0.0, 1 - (t - duration) / recovery)
        else:
            intensity = 0.0
        lost = loss * intensity  # share of the route's weekly supply that does not arrive
        uncovered = max(0.0, lost - stock)
        stock = max(0.0, stock - lost)
        rate = lost * 100 * v["freight_elasticity"]
        capacity.append(-lost * 100)
        freight.append(rate)
        landed.append(rate * v["freight_cost_share_pct"] / 100 * route_share)
        shortfall.append(-uncovered * route_share * 100)
    return {
        "route_capacity_pct": capacity,
        "freight_rate_pct": freight,
        "import_cost_pct": landed,
        "supply_shortfall_pct": shortfall,
    }


SHIPPING_DISRUPTION: Final = ScenarioModel(
    key="shipping_disruption",
    version=1,
    title="Shipping route disruption",
    summary="Lost capacity on a shipping route raises freight rates and, once inventories "
    "run out, leaves part of a region's imports undelivered.",
    parameters=(
        Parameter("capacity_loss_pct", "Route capacity lost", "%",
                  "Share of the route's normal capacity that is unavailable.",
                  0, 100, 30, 15, 50, 1, "higher", "shock"),
        Parameter("duration_weeks", "Weeks at full disruption", "weeks",
                  "How long the full loss lasts.", 1, 104, 8, 4, 16, 1, "higher", "shock",
                  integer=True),
        Parameter("recovery_weeks", "Weeks to recover", "weeks",
                  "Weeks for capacity to return linearly to normal afterwards.",
                  0, 52, 6, 3, 12, 1, "higher", integer=True),
        Parameter("route_trade_share_pct", "Imports using the route", "%",
                  "Share of the region's imports that normally use the route.",
                  0, 100, 20, 10, 30, 1, "higher"),
        Parameter("freight_elasticity", "Freight rate response", "ratio",
                  "Percent rise in freight rates per 1% of capacity lost.",
                  0, 10, 2, 1, 4, 0.1, "higher"),
        Parameter("freight_cost_share_pct", "Freight share of landed cost", "%",
                  "Freight as a share of the landed cost of goods on the route.",
                  0, 50, 6, 3, 10, 0.5, "higher"),
        Parameter("inventory_weeks", "Inventory buffer", "weeks",
                  "Weeks of the route's normal supply held in stock when it starts.",
                  0, 26, 2, 1, 4, 1, "lower", integer=True),
    ),
    metrics=(
        Metric("route_capacity_pct", "Route capacity", "% vs normal",
               "Capacity available on the route.", "lower"),
        Metric("freight_rate_pct", "Freight rates", "% vs baseline",
               "Freight rates on the route.", "higher"),
        Metric("import_cost_pct", "Import costs (region average)", "% vs baseline",
               "Freight effect on the region's average import costs.", "higher"),
        Metric("supply_shortfall_pct", "Imports not delivered", "% of region imports",
               "Imports neither delivered nor covered from inventory that week.", "lower"),
    ),
    headline_metric="supply_shortfall_pct",
    horizon=Horizon("week", 1, 104, 26),
    assumptions=(
        "No rerouting: lost capacity is not replaced by other routes or modes.",
        "Inventories cover lost supply until they run out and are not rebuilt in the horizon.",
        "Freight rates respond linearly to lost capacity and only while it is lost.",
        PLACEHOLDER_NOTE,
        DIRECTION_NOTE,
    ),
    formulas=(
        "intensity(t) = 1 during the disruption, then falls linearly to 0 over recovery weeks",
        "lost(t) = capacity_loss * intensity(t)",
        "freight_rate(t) = lost(t) * freight_elasticity",
        "import_cost(t) = freight_rate(t) * freight_cost_share * route_trade_share",
        "shortfall(t) = (lost(t) beyond the remaining inventory) * route_trade_share",
    ),
    related_categories=("maritime", "geopolitics", "weather"),
    compute=_shipping,
)  # fmt: skip


# --- electricity price increase -------------------------------------------------------


def _electricity(v: Mapping[str, float], horizon: int) -> Series:
    price = shock_path(v["increase_pct"], _ints(v, "phase_in_months"), v["retention_pct"], horizon)
    demand = [max(-100.0, p * v["demand_elasticity"]) for p in price]
    bill = [((1 + p / 100) * (1 + d / 100) - 1) * 100 for p, d in zip(price, demand, strict=True)]
    cost = [b * v["electricity_cost_share_pct"] / 100 for b in bill]
    passed = v["pass_through_pct"] / 100
    return {
        "electricity_price_pct": price,
        "electricity_use_pct": demand,
        "industry_cost_pct": cost,
        "output_price_pct": [c * passed for c in cost],
        "absorbed_cost_pct": [c * (1 - passed) for c in cost],
    }


ELECTRICITY_PRICE_INCREASE: Final = ScenarioModel(
    key="electricity_price_increase",
    version=1,
    title="Electricity price increase",
    summary="Higher electricity prices raise an industry's costs; part is passed on to its "
    "prices and the rest squeezes its margins.",
    parameters=(
        Parameter("increase_pct", "Electricity price increase", "%",
                  "Size of the price increase at full effect.",
                  0, 300, 40, 20, 60, 1, "higher", "shock"),
        Parameter("phase_in_months", "Months to full effect", "months",
                  "How long the increase takes to apply fully (0 or 1: at once).",
                  0, 24, 3, 1, 6, 1, "lower", "shock", integer=True),
        Parameter("retention_pct", "Increase kept each month after", "%",
                  "Share of the increase still present one month later; 100 is permanent.",
                  0, 100, 97, 90, 100, 0.5, "higher"),
        Parameter("electricity_cost_share_pct", "Electricity share of costs", "%",
                  "Electricity as a share of the selected industry's total costs.",
                  0, 60, 5, 3, 12, 0.5, "higher"),
        Parameter("demand_elasticity", "Demand response", "ratio",
                  "Percent change in electricity use per 1% price change (negative).",
                  -1, 0, -0.1, -0.2, -0.05, 0.01, "higher"),
        Parameter("pass_through_pct", "Cost passed to output prices", "%",
                  "Share of the cost increase the industry passes on to its prices.",
                  0, 100, 50, 30, 70, 1, "higher"),
    ),
    metrics=(
        Metric("electricity_price_pct", "Electricity price", "% vs baseline",
               "Electricity price paid.", "higher"),
        Metric("electricity_use_pct", "Electricity use", "% vs baseline",
               "Electricity used by the industry after its response to price.", "lower"),
        Metric("industry_cost_pct", "Industry total costs", "% vs baseline",
               "The industry's total costs from its higher electricity bill.", "higher"),
        Metric("output_price_pct", "Industry output prices", "% vs baseline",
               "Share of the cost rise passed on to the industry's prices.", "higher"),
        Metric("absorbed_cost_pct", "Cost absorbed (margin pressure)", "% of costs",
               "Share of the cost rise the industry absorbs.", "higher"),
    ),
    headline_metric="industry_cost_pct",
    horizon=Horizon("month", 1, 60, 24),
    assumptions=(
        "Electricity use responds to price with a constant elasticity, linearly "
        "(never below -100%).",
        "No change in output volume, fuel switching, subsidies or contract hedging.",
        "Directions for best and worst cases follow the headline metric and, for "
        "pass-through, downstream prices.",
        PLACEHOLDER_NOTE,
        DIRECTION_NOTE,
    ),
    formulas=(
        "price(t) = increase * t / max(phase_in, 1) until full, "
        "then increase * retention^(t - full)",
        "use(t) = max(-100%, price(t) * demand_elasticity)",
        "bill(t) = (1 + price(t)) * (1 + use(t)) - 1",
        "industry_cost(t) = bill(t) * electricity_cost_share",
        "output_price(t) = industry_cost(t) * pass_through; absorbed(t) = the rest",
    ),
    related_categories=("energy", "infrastructure", "weather"),
    compute=_electricity,
)  # fmt: skip


# --- natural disaster in an industrial region -----------------------------------------


def _disaster(v: Mapping[str, float], horizon: int) -> Series:
    recovery = _ints(v, "recovery_months")
    lag = _ints(v, "substitution_lag_months")
    regional, supply, price = [0.0], [0.0], [0.0]
    for t in range(1, horizon + 1):
        lost = v["capacity_lost_pct"] * max(0.0, 1 - (t - 1) / recovery)
        output_lost = lost * v["region_output_share_pct"] / 100
        replaced = output_lost * v["substitution_pct"] / 100 if t >= 1 + lag else 0.0
        net = -(output_lost - replaced)
        regional.append(-lost)
        supply.append(net)
        price.append(-net * v["price_response"])
    return {
        "regional_capacity_pct": regional,
        "industry_supply_pct": supply,
        "industry_price_pct": price,
    }


INDUSTRIAL_DISASTER: Final = ScenarioModel(
    key="industrial_disaster",
    version=1,
    title="Natural disaster in an industrial region",
    summary="A disaster knocks out part of a region's production capacity; the industry "
    "loses supply until capacity recovers or output is replaced from elsewhere.",
    parameters=(
        Parameter("capacity_lost_pct", "Regional capacity lost", "%",
                  "Share of the region's production capacity out of action at first.",
                  0, 100, 40, 20, 60, 1, "higher", "shock"),
        Parameter("region_output_share_pct", "Region's share of the industry", "%",
                  "The affected region's share of the industry's total output.",
                  0, 100, 15, 10, 25, 1, "higher", "shock"),
        Parameter("recovery_months", "Months to full recovery", "months",
                  "Months for capacity to return linearly to normal.",
                  1, 60, 9, 6, 18, 1, "higher", integer=True),
        Parameter("substitution_pct", "Output replaced elsewhere", "%",
                  "Share of lost output replaced by other producers once they respond.",
                  0, 100, 30, 10, 50, 1, "lower"),
        Parameter("substitution_lag_months", "Months before replacement starts", "months",
                  "Delay before other producers replace lost output.",
                  0, 12, 2, 1, 4, 1, "higher", integer=True),
        Parameter("price_response", "Price response", "ratio",
                  "Percent price rise per 1% fall in the industry's supply.",
                  0, 10, 1.5, 1, 3, 0.1, "higher"),
    ),
    metrics=(
        Metric("regional_capacity_pct", "Regional capacity", "% vs normal",
               "Production capacity in the affected region.", "lower"),
        Metric("industry_supply_pct", "Industry supply", "% vs baseline",
               "The industry's total supply after replacement.", "lower"),
        Metric("industry_price_pct", "Industry prices", "% vs baseline",
               "Prices for the industry's output.", "higher"),
    ),
    headline_metric="industry_supply_pct",
    horizon=Horizon("month", 1, 60, 18),
    assumptions=(
        "The disaster strikes in period 1 and capacity recovers linearly.",
        "Replacement output is a fixed share of what is lost, available after the lag.",
        "Prices respond linearly to the supply shortfall; demand is unchanged.",
        PLACEHOLDER_NOTE,
        DIRECTION_NOTE,
    ),
    formulas=(
        "lost(t) = capacity_lost * max(0, 1 - (t - 1) / recovery_months)",
        "output_lost(t) = lost(t) * region_output_share",
        "replaced(t) = output_lost(t) * substitution once t >= 1 + lag, else 0",
        "supply(t) = -(output_lost(t) - replaced(t)); price(t) = -supply(t) * price_response",
    ),
    related_categories=("natural-disaster", "weather", "infrastructure"),
    compute=_disaster,
)  # fmt: skip


# --- trade restriction ---------------------------------------------------------------


def _trade(v: Mapping[str, float], horizon: int) -> Series:
    share = v["import_share_pct"] / 100
    months = _ints(v, "substitution_months")
    # Buyers only move away from the origin while a restriction applies.
    restricted = v["tariff_pct"] > 0 or v["quota_cut_pct"] > 0
    cost, dependence, supply = [0.0], [share * 100], [0.0]
    for t in range(1, horizon + 1):
        shifted = v["substitution_max_pct"] / 100 * min(1.0, t / months) if restricted else 0.0
        remaining = share * (1 - shifted)
        cost.append(
            remaining * v["tariff_pct"] * v["tariff_incidence_pct"] / 100
            + share * shifted * v["substitute_premium_pct"]
        )
        dependence.append(remaining * 100)
        supply.append(-remaining * v["quota_cut_pct"])
    return {
        "input_cost_pct": cost,
        "restricted_dependence_pct": dependence,
        "input_supply_pct": supply,
    }


TRADE_RESTRICTION: Final = ScenarioModel(
    key="trade_restriction",
    version=1,
    title="Trade restriction on an industry",
    summary="A tariff or quota on imports from one origin raises an industry's input costs "
    "until it shifts part of its sourcing to dearer alternatives.",
    parameters=(
        Parameter("tariff_pct", "Tariff", "%", "Tariff on imports from the restricted origin.",
                  0, 200, 25, 10, 50, 1, "higher", "shock"),
        Parameter("quota_cut_pct", "Quota cut", "%",
                  "Reduction in import volume allowed from the origin (0: tariff only).",
                  0, 100, 0, 0, 20, 1, "higher", "shock"),
        Parameter("import_share_pct", "Inputs from the origin", "%",
                  "Share of the industry's inputs imported from the restricted origin.",
                  0, 100, 20, 10, 35, 1, "higher"),
        Parameter("tariff_incidence_pct", "Tariff paid by buyers", "%",
                  "Share of the tariff paid by the industry rather than the exporters.",
                  0, 100, 70, 50, 90, 1, "higher"),
        Parameter("substitution_max_pct", "Sourcing that can shift", "%",
                  "Share of the origin's inputs that can move to other suppliers in time.",
                  0, 100, 60, 40, 80, 1, "lower"),
        Parameter("substitution_months", "Months to shift sourcing", "months",
                  "Months for that shift to complete, linearly.",
                  1, 60, 12, 6, 24, 1, "higher", integer=True),
        Parameter("substitute_premium_pct", "Alternative suppliers' premium", "%",
                  "How much more the alternative suppliers cost.",
                  0, 100, 8, 4, 15, 0.5, "higher"),
    ),
    metrics=(
        Metric("input_cost_pct", "Industry input costs", "% vs baseline",
               "The industry's total input costs.", "higher"),
        Metric("restricted_dependence_pct", "Inputs still from the origin", "% of inputs",
               "Share of inputs still bought from the restricted origin (a level).", "higher"),
        Metric("input_supply_pct", "Input supply (quota effect)", "% vs baseline",
               "Inputs lost to the quota, after sourcing shifts.", "lower"),
    ),
    headline_metric="input_cost_pct",
    horizon=Horizon("month", 1, 60, 24),
    assumptions=(
        "The restriction starts in period 1 and stays for the whole horizon.",
        "Sourcing shifts linearly up to its maximum; alternatives cost a fixed premium.",
        "No retaliation, exchange-rate, demand or exporter price response beyond incidence.",
        PLACEHOLDER_NOTE,
        DIRECTION_NOTE,
    ),
    formulas=(
        "shifted(t) = substitution_max * min(1, t / substitution_months) "
        "(0 with no tariff and no quota)",
        "remaining(t) = import_share * (1 - shifted(t))",
        "input_cost(t) = remaining(t) * tariff * incidence + import_share * shifted(t) * premium",
        "input_supply(t) = -remaining(t) * quota_cut",
    ),
    related_categories=("geopolitics", "finance", "maritime"),
    compute=_trade,
)  # fmt: skip


MODELS: Final[tuple[ScenarioModel, ...]] = (
    OIL_PRICE_SHOCK,
    SHIPPING_DISRUPTION,
    ELECTRICITY_PRICE_INCREASE,
    INDUSTRIAL_DISASTER,
    TRADE_RESTRICTION,
)
_REGISTRY: Final = {(m.key, m.version): m for m in MODELS}


def get_model(key: str, version: int | None = None) -> ScenarioModel | None:
    """A model by key and version; without a version, its latest."""
    if version is not None:
        return _REGISTRY.get((key, version))
    versions = [m for m in MODELS if m.key == key]
    return max(versions, key=lambda m: m.version) if versions else None


def latest_models() -> list[ScenarioModel]:
    keys = dict.fromkeys(m.key for m in MODELS)
    return [model for key in keys if (model := get_model(key)) is not None]
