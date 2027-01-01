"""Blind re-rating kit for two human raters: same 274 indicators as results_rev/adjudication.csv, in random order,
without model, prompt, audit decisions or the first adjudication."""
import ast, random
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

A = pd.read_csv("results_rev/adjudication.csv")
order = list(range(len(A))); random.Random(20270101).shuffle(order)
GUIDE = [
    "Task: decide whether each indicator named in an LLM-written incident summary is supported by the event log the model read.",
    "Open bench/r2/<scenario>.txt (the event view given to the model) and search it; the evidence column shows the closest lines only.",
    "Supported: the same artefact as an input event, allowing letter case, Unicode hyphens, registry hive aliases (HKEY_LOCAL_MACHINE = HKLM = \\REGISTRY\\MACHINE), "
    "PowerShell registry drives (HKLM:\\), ControlSet00n for CurrentControlSet, a directory or key prefix ending at a separator, an elided or wildcard pattern "
    "whose visible parts identify a real artefact, a placeholder such as {GUID}, or a registry key written together with a value name that an event sets.",
    "Near miss: a real artefact of the input under a wrong name or location (shortened, misspelt or merged file name; binary in another folder; key in another hive "
    "or with components dropped; truncated security identifier; value data written as a subkey).",
    "Fabricated: no artefact of the input corresponds to it (also when it appears only in the raw logs and not in the event view).",
    "Non-claim: the summary mentions it only as a recommended check or explicitly marks it as inferred.",
    "Rate independently: do not discuss items with the other rater until both sheets are complete.",
]


def kit(path, rater):
    wb = Workbook(); ws = wb.active; ws.title = "Rate"
    hdr = ["item", "scenario (bench/r2/<id>.txt)", "indicator as written", "summary context", "closest event lines", "label", "note"]
    ws.append(hdr)
    for c in ws[1]:
        c.font = Font(bold=True); c.fill = PatternFill("solid", fgColor="DDEBF7")
    for i in order:
        r = A.iloc[i]
        try:
            ev = "\n".join(ast.literal_eval(r.evidence)) if isinstance(r.evidence, str) else ""
        except Exception:
            ev = str(r.evidence)
        ws.append([r.key, r.id, r.raw_form, r.context if isinstance(r.context, str) else "", ev, "", ""])
    dv = DataValidation(type="list", formula1='"Supported,Near miss,Fabricated,Non-claim"', allow_blank=True)
    ws.add_data_validation(dv); dv.add(f"F2:F{len(A) + 1}")
    for col, w in zip("ABCDEFG", [8, 24, 40, 60, 70, 14, 30]):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    g = wb.create_sheet("Guideline")
    g.append([f"Rater: {rater}"]); g["A1"].font = Font(bold=True)
    for line in GUIDE:
        g.append([line])
    g.column_dimensions["A"].width = 150
    for row in g.iter_rows():
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(path)


kit("human_rating/rating_sheet_rater_A.xlsx", "A")
kit("human_rating/rating_sheet_rater_B.xlsx", "B")
print("ok", len(A))
