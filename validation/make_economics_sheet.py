"""Write validation/economics_cases.xlsx: three worked cases for VA-8, as formulas.

It shares no code with the tool. Open and save it in LibreOffice or Excel to calculate it, or run:
    python validation/make_economics_sheet.py build
    soffice --headless --convert-to xlsx --outdir validation build/economics_cases.xlsx
"""

import sys
from pathlib import Path

from openpyxl import Workbook

CASES = {
    "Solar": dict(cost=150000, battery=0, other=0, persons=1, years=25, rate=0.04, gp=0.02, ge=0.0,
                  gc=0.02, maint=0.01, yearly=0, inv_year=15, inv=14667, bat_life=0, bat_again=0,
                  removal=0, saving=9000, export=5000, kwh=8800),
    "Solar and battery": dict(cost=160000, battery=70000, other=12000, persons=2, years=20,
                              rate=0.05, gp=0.03, ge=-0.01, gc=0.02, maint=0.01, yearly=300,
                              inv_year=12, inv=16000, bat_life=8, bat_again=40000, removal=10000,
                              saving=16000, export=2500, kwh=9500),
    "Large export": dict(cost=400000, battery=0, other=0, persons=1, years=30, rate=0.03, gp=0.0,
                         ge=0.04, gc=0.01, maint=0.005, yearly=0, inv_year=15, inv=30000,
                         bat_life=0, bat_again=0, removal=0, saving=3000, export=30000, kwh=40000)}
LABELS = dict(
    cost="Installed cost", battery="Battery cost", other="Other costs", persons="Persons",
    years="Years", rate="Discount rate", gp="Purchase growth", ge="Export growth",
    gc="Cost growth", maint="Maintenance share", yearly="Yearly costs", inv_year="Inverter year",
    inv="Inverter cost", bat_life="Battery life", bat_again="Battery replacement",
    removal="Removal", saving="Purchase saving, year 1", export="Export income, year 1",
    kwh="Production, every year")
HEAD = ["Year", "Purchase saving", "Export income", "Maintenance and yearly", "Replacements",
        "Removal", "Tax", "Investment", "Net", "Discounted", "Sum", "Discounted sum",
        "Payback here", "Discounted payback here", "Costs discounted", "kWh discounted"]

book = Workbook()
book.remove(book.active)
for name, case in CASES.items():
    sheet = book.create_sheet(name)
    cell = {}
    for row, (key, value) in enumerate(case.items(), start=1):
        sheet.cell(row, 1, LABELS[key])
        sheet.cell(row, 2, value)
        cell[key] = f"$B${row}"
    c = cell
    top = 30
    for column, text in enumerate(HEAD, start=1):
        sheet.cell(top, column, text)
    first, last = top + 1, top + 1 + case["years"]
    for r in range(first, last + 1):
        n = f"$A{r}"
        sheet.cell(r, 1, r - first)
        sheet.cell(r, 2, f"=IF({n}=0,0,{c['saving']}*(1+{c['gp']})^({n}-1))")
        sheet.cell(r, 3, f"=IF({n}=0,0,{c['export']}*(1+{c['ge']})^({n}-1))")
        sheet.cell(r, 4, f"=IF({n}=0,0,-({c['maint']}*({c['cost']}+{c['battery']})+{c['yearly']})"
                         f"*(1+{c['gc']})^({n}-1))")
        battery = (f"IF(AND({n}>0,{n}<{c['years']},MOD({n},{c['bat_life']})=0),"
                   f"{c['bat_again']},0)" if case["bat_life"] else "0")
        sheet.cell(r, 5, f"=IF({n}=0,0,-(IF({n}={c['inv_year']},{c['inv']},0)+{battery})"
                         f"*(1+{c['gc']})^({n}-1))")
        sheet.cell(r, 6, f"=IF({n}={c['years']},-{c['removal']}*(1+{c['gc']})^({n}-1),0)")
        sheet.cell(r, 7, f"=-0.3*MAX(0,C{r}-40000)")
        sheet.cell(r, 8, f"=IF({n}=0,-({c['cost']}+{c['battery']}+{c['other']}-MIN(50000*"
                         f"{c['persons']},0.97*(0.15*{c['cost']}+0.5*{c['battery']}))),0)")
        sheet.cell(r, 9, f"=SUM(B{r}:H{r})")
        sheet.cell(r, 10, f"=I{r}/(1+{c['rate']})^{n}")
        for source, total, payback in (("I", "K", 13), ("J", "L", 14)):
            sheet[f"{total}{r}"] = f"=SUM({source}${first}:{source}{r})"
            sheet.cell(r, payback, "" if r == first else
                       f'=IF(AND({total}{r - 1}<0,{total}{r}>=0),{n}-1-{total}{r - 1}/{source}{r},"")')
        sheet.cell(r, 15, f"=(D{r}+E{r}+F{r}+G{r}+H{r})/(1+{c['rate']})^{n}")
        sheet.cell(r, 16, f"=IF({n}=0,0,{c['kwh']}/(1+{c['rate']})^{n})")
    block = {k: f"{k}{first}:{k}{last}" for k in "IJKLMNOP"}
    results = {
        "net_present_value": f"=I{first}+NPV({c['rate']},I{first + 1}:I{last})",
        "internal_rate_of_return": f"=IRR({block['I']},0.05)",
        "payback": f"=MAX({block['M']})", "discounted_payback": f"=MAX({block['N']})",
        "last_sum": f"=K{last}", "last_discounted_sum": f"=L{last}",
        "cost_per_kwh": f"=-SUM({block['O']})/SUM({block['P']})"}
    for row, (key, formula) in enumerate(results.items(), start=21):
        sheet.cell(row, 1, key)
        sheet.cell(row, 2, formula)
folder = Path(sys.argv[1])
folder.mkdir(exist_ok=True)
book.save(folder / "economics_cases.xlsx")
