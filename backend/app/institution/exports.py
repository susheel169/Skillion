from csv import QUOTE_ALL, writer
from io import StringIO
from unicodedata import normalize


def safe_cell(value):
    if value is None:
        return ""
    if not isinstance(value, str):
        return value
    cleaned = "".join(" " if (ord(char) < 32 or ord(char) == 127) else char for char in value)
    canonical = normalize("NFKC", cleaned).lstrip(" \ufeff\u200b\u200c\u200d")
    return "'" + cleaned if canonical.startswith(("=", "+", "-", "@")) else cleaned


def csv_report(report, generated, section, role, category, template, sufficiency):
    stream = StringIO(newline="")
    output = writer(stream, quoting=QUOTE_ALL)
    output.writerow(["Skillion institutional preparation report"])
    output.writerow(["Cohort", report["cohort_id"], "Period", report["period"], "Through UTC", report["through"],
                     "Generated UTC", generated.isoformat(), "Policy", report["algorithm"], "Status", report["state"]])
    fields = ("section", "group", "metric", "value", "unit", "denominator", "definition", "role", "version", "category", "template", "sufficiency")
    output.writerow(fields)
    for row in report["rows"]:
        if any(choice and row.get(key) != choice for key, choice in (
            ("section", section), ("role", role), ("category", category), ("template", template), ("sufficiency", sufficiency),
        )):
            continue
        output.writerow([safe_cell(row.get(key)) for key in fields])
    return "\ufeff" + stream.getvalue()


def csv_training(result, generated):
    stream = StringIO(newline="")
    output = writer(stream, quoting=QUOTE_ALL)
    output.writerow(["Skillion training participation report", safe_cell(result["title"])])
    output.writerow(["Start", result["starts"], "Due", result["due"], "Generated UTC", generated.isoformat()])
    output.writerow(["Measure", "Value", "Definition"])
    definitions = {
        "state": "Availability under the cohort privacy rule.",
        "assigned": "Verified membership assignments retained for the initiative.",
        "started": "Assignments which opened a linked assessment, including verified ones.",
        "verified": "Linked scored assessments finalized within the activity window.",
        "self_reported": "Manual attendance declarations by assigned students.",
        "completion_rate": "100 × (verified + self-reported) / assignments.",
    }
    for key, definition in definitions.items():
        output.writerow([key, safe_cell(result["participation"].get(key)), definition])
    output.writerow(["Comparison", result["comparison"]["state"], "Paired descriptive change on matched evidence."])
    for key in ("sample", "before", "after", "questions", "algorithm", "baseline", "followup_end"):
        if result["comparison"].get(key) is not None:
            output.writerow([key, safe_cell(result["comparison"][key])])
    return "\ufeff" + stream.getvalue()
