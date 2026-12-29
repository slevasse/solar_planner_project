"""The verdict in plain language."""

from .analysis import Analysis
from .words import money, number, percent, rounded, text


def verdict_lines(a: Analysis, language: str = "en") -> tuple[str, str, list[str]]:
    """Return the verdict, the sentence behind it, and the main reasons."""
    f, v = a.project.finance, a.verdict

    def amount(value, decimals=0):
        value = value if decimals else rounded(value)
        return money(value, f.currency, language, decimals)

    def say(key, **values):
        return text(key, language, **values)

    headline = say("headline", share=percent(v.share_positive, language),
                   count=number(len(v.outcomes), language))
    first_year = a.flow.purchase_saving[0, 1] + a.flow.export_income[0, 1]
    reasons = [say("reason_money", cost=amount(-a.flow.net[0, 0]), saving=amount(first_year))]
    payback = a.flow.payback_years()
    reasons.append(say("reason_no_payback", years=f.years) if payback is None
                   else say("reason_payback", years=number(payback, language)))
    value, rate = v.cases["base"], percent(f.discount_rate_pct / 100, language)
    reasons.append(say("reason_value" if value >= 0 else "reason_loss", years=f.years,
                       value=amount(abs(value)), rate=rate))

    self_price, export_price = unit_values(a)
    share = float(a.value.self_used_kwh[0] / a.value.produced_kwh[0])
    if export_price is None:
        reasons.append(say("reason_use_all", self_price=amount(self_price, 2)))
    else:
        reasons.append(say("reason_use", share=percent(share, language),
                           self_price=amount(self_price, 2),
                           export_price=amount(export_price, 2)))
    if a.battery_flow is not None:
        added = float(a.battery_flow.net_present_value[0])
        reasons.append(say("reason_battery_good" if added >= 0 else "reason_battery_bad",
                           value=amount(abs(added))))
    if v.break_even_cost is None:
        reasons.append(say("no_break_even"))
    else:
        reasons.append(say("break_even" if a.project.battery else "break_even_plain",
                           cost=amount(v.break_even_cost)))
    names = ", ".join(say(e.name) for e in v.effects[:3])
    reasons.append(say("matters_most", names=names))
    return say(v.kind), headline, reasons


def unit_values(a: Analysis) -> tuple[float, float | None]:
    """Return what a kWh is worth when it is used at home and when it is sold."""
    value = a.value
    used = float(value.self_used_kwh[0])
    self_price = float(value.purchase_saving[0]) / used if used else 0.0
    exported = float(value.exported_kwh[0])
    return self_price, float(value.export_income[0]) / exported if exported > 1 else None
