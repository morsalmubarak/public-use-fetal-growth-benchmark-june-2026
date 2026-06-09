#!/usr/bin/env python3
"""Verify headline manuscript claims against generated public-release data."""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "manuscript" / "main.tex"

FORBIDDEN_MANUSCRIPT_TEXT = [
    "Michaelson" + "/" + "BCA",
    "Michaelson" + "'s BCA",
    "up" + "loaded " + "Michaelson",
    "at" + "tached " + "Michaelson",
    "biologically " + "validated",
    "clinically " + "superior",
    "cell count " + "measured",
    "individual-level " + "likelihood",
]


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def comma_int(value: float | str) -> str:
    return f"{int(round(float(value))):,}"


def fmt3(value: float | str) -> str:
    return f"{float(value):.3f}"


def fmt1_percent(numerator: float, denominator: float) -> str:
    return f"{100.0 * numerator / denominator:.1f}"


def require_contains(errors: list[str], text: str, token: str, label: str) -> None:
    if token not in text:
        errors.append(f"missing manuscript token for {label}: {token}")


def row_by(rows: list[dict[str, str]], **criteria: str) -> dict[str, str]:
    for row in rows:
        if all(row.get(key) == value for key, value in criteria.items()):
            return row
    joined = ", ".join(f"{key}={value}" for key, value in criteria.items())
    raise KeyError(f"missing row with {joined}")


def load_optional_texts(paths: list[Path]) -> str:
    chunks = []
    for path in paths:
        if path.exists():
            chunks.append(read_text(path))
    return "\n".join(chunks)


def verify_formal_text(errors: list[str], main_text: str) -> None:
    require_contains(errors, main_text, r"\author[1]{Morsal Mubarak}", "author")
    require_contains(errors, main_text, "Binary Cellular Analysis", "BCA definition")
    require_contains(errors, main_text, "dimensionless biomass proxy", "BCA proxy boundary")
    require_contains(errors, main_text, "not evidence of cellular mechanism", "mechanism boundary")
    require_contains(errors, main_text, "not shown to replace conventional standards clinically", "clinical boundary")

    for phrase in FORBIDDEN_MANUSCRIPT_TEXT:
        if phrase in main_text:
            errors.append(f"forbidden manuscript phrase present: {phrase}")


def verify_count_claims(errors: list[str], main_text: str) -> None:
    count_flow = read_csv(ROOT / "app_data" / "count_flow.csv")
    raw = row_by(count_flow, stage="Raw source records")
    fetal_model_ready = row_by(count_flow, stage="Harmonized fetal model-ready cells")
    infant_model_ready = row_by(count_flow, stage="Harmonized infant model-ready cells")

    count_claims = [
        ("natality raw records", comma_int(raw["natality_records_or_births"])),
        ("period linked denominator records", comma_int(raw["linked_denominator_records_or_births"])),
        ("period linked infant numerator records", comma_int(raw["linked_infant_death_records_or_weighted"])),
        ("fetal-death source records", comma_int(raw["fetal_death_records_or_deaths"])),
        ("cohort infant model-ready denominator", comma_int(infant_model_ready["linked_denominator_records_or_births"])),
        ("cohort infant model-ready deaths", comma_int(infant_model_ready["linked_infant_death_records_or_weighted"])),
        ("fetal-period natality births", comma_int(fetal_model_ready["natality_records_or_births"])),
        ("fetal model-ready deaths", comma_int(fetal_model_ready["fetal_death_records_or_deaths"])),
        ("fetal denominator observations", comma_int(fetal_model_ready["fetal_denominator_observations"])),
    ]
    for label, token in count_claims:
        require_contains(errors, main_text, token, label)

    inventory_text = load_optional_texts(
        [
            ROOT / "outputs" / "expanded_tables" / "expanded_table_data_inventory.csv",
            ROOT / "manuscript" / "tables" / "table_data_inventory.tex",
            ROOT / "docs" / "provenance" / "expanded_data_authenticity_audit.md",
        ]
    )
    inventory_source_tokens = {
        "cohort denominator raw records": ("29950846", "29,950,846"),
        "cohort infant death numerator analysis rows": ("143079", "143,079"),
    }
    for label, (source_token, manuscript_token) in inventory_source_tokens.items():
        if source_token not in inventory_text and manuscript_token not in inventory_text:
            errors.append(f"missing generated source token for {label}: {source_token}")
        require_contains(errors, main_text, manuscript_token, label)


def verify_growth_zone_claims(errors: list[str], main_text: str) -> None:
    rows = read_csv(ROOT / "app_data" / "growth_zone_rate_ratios.csv")
    checks = [
        ("cohort infant below-p10 RR", row_by(rows, outcome="Cohort infant death", growth_zone="Below empirical p10"), "rate_ratio_vs_p10_p90"),
        ("fetal below-p10 RR", row_by(rows, outcome="Fetal death", growth_zone="Below empirical p10"), "rate_ratio_vs_p10_p90"),
        ("cohort infant above-p90 RR", row_by(rows, outcome="Cohort infant death", growth_zone="Above empirical p90"), "rate_ratio_vs_p10_p90"),
        ("fetal above-p90 RR", row_by(rows, outcome="Fetal death", growth_zone="Above empirical p90"), "rate_ratio_vs_p10_p90"),
    ]
    for label, row, field in checks:
        require_contains(errors, main_text, fmt3(row[field]), label)

    infant_below = row_by(rows, outcome="Cohort infant death", growth_zone="Below empirical p10")
    fetal_below = row_by(rows, outcome="Fetal death", growth_zone="Below empirical p10")
    require_contains(errors, main_text, f"{fmt3(infant_below['rr_95ci_lower'])}--{fmt3(infant_below['rr_95ci_upper'])}", "cohort infant below-p10 CI")
    require_contains(errors, main_text, f"{fmt3(fetal_below['rr_95ci_lower'])}--{fmt3(fetal_below['rr_95ci_upper'])}", "fetal below-p10 CI")


def verify_temporal_validation_claims(errors: list[str], main_text: str) -> None:
    rows = read_csv(ROOT / "app_data" / "temporal_validation.csv")
    for outcome in ["Cohort infant death", "Fetal death"]:
        log_row = row_by(
            rows,
            validation_design="Primary all-year expected-size curves",
            outcome=outcome,
            model="GA + log residual",
        )
        bca_row = row_by(
            rows,
            validation_design="Primary all-year expected-size curves",
            outcome=outcome,
            model="GA + BCA residual",
        )
        require_contains(errors, main_text, fmt3(log_row["validation_weighted_auc"]), f"{outcome} log residual temporal AUC")
        require_contains(errors, main_text, fmt3(bca_row["validation_weighted_auc"]), f"{outcome} BCA residual temporal AUC")


def verify_descriptive_stratification_claims(errors: list[str], main_text: str) -> None:
    rows = read_csv(ROOT / "app_data" / "descriptive_race_ethnicity_rates.csv")
    checks = [
        ("cohort NH Black rate", row_by(rows, outcome="Cohort infant death", covariate="race_hisp", level="NH Black"), "rate_per_1000"),
        ("cohort NH White rate", row_by(rows, outcome="Cohort infant death", covariate="race_hisp", level="NH White"), "rate_per_1000"),
        ("cohort NH Black vs White RR", row_by(rows, outcome="Cohort infant death", covariate="race_hisp", level="NH Black"), "rate_ratio_vs_reference"),
        ("fetal NH Black rate", row_by(rows, outcome="Fetal death", covariate="race_hisp", level="NH Black"), "rate_per_1000"),
        ("fetal NH White rate", row_by(rows, outcome="Fetal death", covariate="race_hisp", level="NH White"), "rate_per_1000"),
        ("fetal NH Black vs White RR", row_by(rows, outcome="Fetal death", covariate="race_hisp", level="NH Black"), "rate_ratio_vs_reference"),
    ]
    for label, row, field in checks:
        require_contains(errors, main_text, fmt3(row[field]), label)


def verify_calibration_claims(errors: list[str], main_text: str) -> None:
    candidates = [
        ROOT / "outputs" / "expanded_tables" / "expanded_table_temporal_calibration_deciles.csv",
        ROOT / "manuscript" / "tables" / "table_temporal_calibration_deciles.tex",
    ]
    csv_path = candidates[0]
    if not csv_path.exists():
        return
    rows = read_csv(csv_path)
    for outcome, expected_token in [
        ("Cohort infant death", None),
        ("Fetal death", None),
    ]:
        total = sum(
            float(row["observed_events"])
            for row in rows
            if row["outcome"] == outcome and row["model"] == "GA + BCA residual"
        )
        high = float(
            row_by(
                rows,
                outcome=outcome,
                model="GA + BCA residual",
                calibration_decile="10.0",
            )["observed_events"]
        )
        token = fmt1_percent(high, total)
        label = f"{outcome} highest BCA validation decile capture"
        require_contains(errors, main_text, token, label)


def collect_errors() -> list[str]:
    errors: list[str] = []
    if not MAIN.exists():
        return [f"missing manuscript file: {MAIN.relative_to(ROOT)}"]

    main_text = read_text(MAIN)
    main_text_for_numbers = re.sub(r"\s+", " ", main_text)

    verify_formal_text(errors, main_text)
    verify_count_claims(errors, main_text)
    verify_growth_zone_claims(errors, main_text)
    verify_temporal_validation_claims(errors, main_text)
    verify_descriptive_stratification_claims(errors, main_text)
    verify_calibration_claims(errors, main_text_for_numbers)
    return errors


def main() -> int:
    errors = collect_errors()

    if errors:
        print("Manuscript claim verification failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print("Manuscript claim verification passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
