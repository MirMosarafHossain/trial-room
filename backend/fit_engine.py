def calculate_fit(height_cm: float, weight_kg: float, fit_pref: str, category: str, size_chart: list) -> dict:
    pref_offset = -0.9 if fit_pref == "slim" else (1.4 if fit_pref == "relaxed" else 0.2)

    if category == "lower_body":
        est_measure = 25.0 + (weight_kg * 0.145) - ((height_cm - 170) * 0.05)
        target = est_measure + pref_offset
        key = "waistIn"
        label = "waist"
    else:
        est_measure = 27.5 + (weight_kg * 0.21) - ((height_cm - 165) * 0.09)
        target = est_measure + pref_offset
        key = "chestIn"
        label = "chest"

    best_idx = 0
    best_diff = float("inf")
    evaluated = []
    for idx, row in enumerate(size_chart):
        diff = float(row[key]) - target
        if abs(diff) < best_diff:
            best_diff = abs(diff)
            best_idx = idx
        evaluated.append({**row, "diff": round(diff, 2)})

    best = evaluated[best_idx]
    risk_pct = int(min(72, max(8, 10 + best_diff * 16)))
    confidence_pct = int(max(62, min(97, 96 - best_diff * 10)))

    risk_label = "Low" if risk_pct < 25 else ("Medium" if risk_pct < 42 else "High")
    advice = "Stay True to Size"
    if best["diff"] < -0.7 and best_idx < len(evaluated) - 1:
        advice = f"Consider Size Up ({evaluated[best_idx + 1]['size']})"
    elif best["diff"] > 1.3 and best_idx > 0:
        advice = f"Consider Size Down ({evaluated[best_idx - 1]['size']})"

    return {
        "recommended_size": best["size"],
        "estimated_measurement_in": round(est_measure, 1),
        "measurement_type": label,
        "advice": advice,
        "return_risk_pct": risk_pct,
        "return_risk_label": risk_label,
        "confidence_pct": confidence_pct,
        "evaluated_sizes": evaluated,
    }
