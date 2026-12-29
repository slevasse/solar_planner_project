"""Words in English and Swedish, and the verdict in plain language."""

from .analysis import Analysis

LANGUAGES = {"en": "English", "sv": "Svenska"}

TEXTS = {
    "en": {
        "worth_it": "Worth it",
        "marginal": "Marginal",
        "not_worth_it": "Not worth it",
        "headline": "In {share} of {count} simulated futures, the installation earns back more "
                    "than it costs.",
        "reason_money": "It costs {cost} after deductions and saves about {saving} in the first "
                        "year.",
        "reason_payback": "It has paid for itself after about {years} years.",
        "reason_no_payback": "It does not pay for itself within {years} years.",
        "reason_value": "Over {years} years it is worth {value}, counted in today's money with "
                        "{rate} yearly interest.",
        "reason_loss": "Over {years} years it falls {value} short, counted in today's money with "
                       "{rate} yearly interest.",
        "reason_use": "You use {share} of the solar power yourself. That saves about {self_price} "
                      "per kWh, while power sold to the grid earns about {export_price}.",
        "reason_use_all": "You use all of the solar power yourself. That saves about {self_price} "
                          "per kWh.",
        "reason_battery_good": "The battery adds {value} to the result.",
        "reason_battery_bad": "The battery lowers the result by {value}.",
        "break_even": "Without the battery cost, the installation may cost at most {cost} before "
                      "deductions to break even.",
        "break_even_plain": "The installation may cost at most {cost} before deductions to break "
                            "even.",
        "no_break_even": "It would not break even at any price.",
        "matters_most": "What matters most: {names}.",
        "cost": "the installation cost",
        "consumption": "your electricity use",
        "production": "the solar production",
        "price_growth": "how electricity prices develop",
        "disclaimer": "This is an estimate, not financial advice.",
    },
    "sv": {
        "worth_it": "Lönsamt",
        "marginal": "Osäkert",
        "not_worth_it": "Inte lönsamt",
        "headline": "I {share} av {count} simulerade framtider ger anläggningen mer än den "
                    "kostar.",
        "reason_money": "Den kostar {cost} efter avdrag och sparar omkring {saving} det första "
                        "året.",
        "reason_payback": "Den har betalat sig efter omkring {years} år.",
        "reason_no_payback": "Den betalar sig inte inom {years} år.",
        "reason_value": "Under {years} år är den värd {value}, räknat i dagens pengar med {rate} "
                        "årlig ränta.",
        "reason_loss": "Under {years} år saknas {value}, räknat i dagens pengar med {rate} årlig "
                       "ränta.",
        "reason_use": "Du använder {share} av solelen själv. Det sparar omkring {self_price} per "
                      "kWh, medan el som säljs till nätet ger omkring {export_price}.",
        "reason_use_all": "Du använder all solel själv. Det sparar omkring {self_price} per kWh.",
        "reason_battery_good": "Batteriet förbättrar resultatet med {value}.",
        "reason_battery_bad": "Batteriet försämrar resultatet med {value}.",
        "break_even": "Utan batteriet får anläggningen kosta högst {cost} före avdrag för att gå "
                      "jämnt ut.",
        "break_even_plain": "Anläggningen får kosta högst {cost} före avdrag för att gå jämnt ut.",
        "no_break_even": "Den går inte jämnt ut till något pris.",
        "matters_most": "Det här påverkar mest: {names}.",
        "cost": "vad anläggningen kostar",
        "consumption": "din elanvändning",
        "production": "solelproduktionen",
        "price_growth": "hur elpriset utvecklas",
        "disclaimer": "Det här är en uppskattning, inte ekonomisk rådgivning.",
    },
}


def text(key: str, language: str = "en", **values) -> str:
    return TEXTS[language][key].format(**values)


def number(value: float, language: str = "en", decimals: int = 0) -> str:
    """Write a number the way the language does: 1,234.5 or 1 234,5."""
    plain = f"{value:,.{decimals}f}"
    if float(plain.replace(",", "")) == 0:
        plain = plain.lstrip("-")
    if language == "sv":
        return plain.replace(",", "\u00a0").replace(".", ",").replace("-", "\u2212")
    return plain


def percent(share: float, language: str = "en", decimals: int = 0) -> str:
    space = "\u00a0" if language == "sv" else ""
    return f"{number(100 * share, language, decimals)}{space}%"


def money(value: float, currency: str, language: str = "en", decimals: int = 0) -> str:
    amount = number(value, language, decimals)
    if currency == "SEK":
        return f"{amount}\u00a0kr" if language == "sv" else f"SEK\u00a0{amount}"
    return f"{amount}\u00a0{currency}"


def rounded(value: float) -> float:
    """Round an estimate to three digits, so that it does not look more exact than it is."""
    return float(f"{value:.3g}")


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


