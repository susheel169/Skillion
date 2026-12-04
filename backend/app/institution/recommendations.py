from app.intelligence.recommendations import RESOURCES


def priorities(rows, minimum, names):
    """Derive only from already-released cells so explanations cannot unmask counts."""
    rules = {
        "Needs diagnostics": (1, "Easy", "Diagnostic assessment"),
        "Significant gap": (2, "Medium", "Guided revision workshop"),
        "Eliminations": (3, "Mixed", "Timed simulated practice"),
        "Benchmark met": (6, "Hard", "Maintenance practice"),
    }
    suggestions = []
    for row in rows:
        if row["metric"] in rules and row["value"] is not None and row["value"] >= minimum:
            rank, difficulty, format_ = rules[row["metric"]]
            n, total = row["value"], row["denominator"]
            suggestions.append(dict(
                topic=row["group"], role=row["role"], version=row["version"], category=row["category"],
                priority=rank, difficulty=difficulty, format=format_,
                evidence=f"{int(n)} of {total} in the published sample · {row['metric'].lower()}.",
                objective=f"Practise one mapped competency for {row['group']} and check the result using scored questions.",
                limitation="A descriptive preparation signal. Participation and preparation evidence vary across learners.",
            ))
        if row["section"] == "difficulty" and row["value"] < 50:
            suggestions.append(dict(topic=row["group"], role=None, version=None, category=row["category"],
                                    priority=4, difficulty="Easy", format="Foundation practice",
                                    evidence=f"{row['value']}% mean accuracy from {row['denominator']} eligible learners.",
                                    objective="Review prerequisite concepts, then try an easier question set.",
                                    limitation="Difficulty-gated evidence, with no causal explanation for missed questions."))
    topics_by_name = {name: topic for topic, name in names.items()}
    marked = set()
    for row in tuple(suggestions):
        resource = RESOURCES.get(topics_by_name.get(row["topic"]))
        if row["priority"] != 2 or resource is None:
            continue
        for topic in resource.prerequisites:
            label = names.get(topic)
            source = next((r for r in rows if r["group"] == label and r["role"] == row["role"]
                           and r["metric"] in {"Needs diagnostics", "Significant gap"}
                           and (r["value"] or 0) >= minimum), None)
            key = (label, row["role"])
            if source and key not in marked:
                marked.add(key)
                suggestions.append(dict(
                    topic=label, role=row["role"], version=row["version"], category=source["category"],
                    priority=5, difficulty="Easy", format="Prerequisite revision",
                    evidence=f"{int(source['value'])} of {source['denominator']} in the published sample need evidence or revision.",
                    objective=f"Review {label} before the {row['topic']} workshop.",
                    limitation="Mapped prerequisite from the Phase 5 learning catalogue.",
                ))
    return sorted(suggestions, key=lambda row: (row["priority"], row["topic"], row["role"] or ""))[:12]
