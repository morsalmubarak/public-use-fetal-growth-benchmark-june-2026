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


def fmt2(value: float | str) -> str:
    return f"{float(value):.2f}"


def fmt1(value: float | str) -> str:
    return f"{float(value):.1f}"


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


def verify_cause_specific_claims(errors: list[str], main_text: str) -> None:
    path = ROOT / "app_data" / "cause_excess_decomposition.csv"
    if not path.exists():
        return
    rows = read_csv(path)

    def cell(endpoint: str, zone: str, group: str) -> dict[str, str]:
        return row_by(rows, endpoint=endpoint, growth_zone=zone, cause_group=group)

    inf_below_cong = cell("Cohort infant death", "Below empirical p10", "Congenital anomalies")
    fet_below_cong = cell("Fetal death", "Below empirical p10", "Congenital anomalies")
    fet_below_plac = cell("Fetal death", "Below empirical p10", "Placental/cord/membrane")
    fet_above_hyd = cell("Fetal death", "Above empirical p90", "Haematologic/hydrops/IDM")
    inf_above_hyd = cell("Cohort infant death", "Above empirical p90", "Haematologic/hydrops/IDM")

    checks = [
        ("below-p10 infant congenital share", fmt1(inf_below_cong["pct_of_zone_excess"])),
        ("below-p10 infant congenital RR", fmt2(inf_below_cong["rate_ratio_vs_reference"])),
        ("below-p10 fetal congenital RR", fmt2(fet_below_cong["rate_ratio_vs_reference"])),
        ("below-p10 fetal placental share", fmt1(fet_below_plac["pct_of_zone_excess"])),
        ("above-p90 fetal hydrops RR", fmt2(fet_above_hyd["rate_ratio_vs_reference"])),
        ("above-p90 fetal hydrops share", fmt1(fet_above_hyd["pct_of_zone_excess"])),
        ("above-p90 infant hydrops RR", fmt2(inf_above_hyd["rate_ratio_vs_reference"])),
    ]
    for label, token in checks:
        require_contains(errors, main_text, token, label)


def verify_disparity_claims(errors: list[str], main_text: str) -> None:
    path = ROOT / "app_data" / "disparity_kitagawa_summary.csv"
    if not path.exists():
        return
    rows = read_csv(path)
    for endpoint, prefix in [("Cohort infant death", "infant"), ("Fetal death", "fetal")]:
        row = row_by(rows, endpoint=endpoint)
        for field, fmt, label in [
            ("rate_ratio_black_white", fmt2, f"{prefix} disparity rate ratio"),
            ("absolute_gap_per_1000", fmt2, f"{prefix} disparity gap"),
            ("rate_pct_of_gap", fmt1, f"{prefix} disparity within-zone share"),
            ("distribution_pct_of_gap", fmt1, f"{prefix} disparity distribution share"),
        ]:
            require_contains(errors, main_text, fmt(row[field]), label)


def verify_covid_claims(errors: list[str], main_text: str) -> None:
    path = ROOT / "app_data" / "covid_shift_tests.csv"
    if not path.exists():
        return
    rows = read_csv(path)

    def ror(outcome: str, zone: str) -> dict[str, str]:
        for row in rows:
            if (
                row["outcome"] == outcome
                and row["growth_zone"] == zone
                and row["comparison"].startswith("Pandemic")
            ):
                return row
        raise KeyError(f"missing pandemic shift row for {outcome} {zone}")

    require_contains(
        errors, main_text, fmt3(ror("Cohort infant death", "Below empirical p10")["ror"]),
        "covid infant below-p10 pandemic RoR",
    )
    require_contains(
        errors, main_text, fmt3(ror("Fetal death", "Below empirical p10")["ror"]),
        "covid fetal below-p10 pandemic RoR",
    )


def verify_standards_claims(errors: list[str], main_text: str) -> None:
    path = ROOT / "app_data" / "standards_adjudication.csv"
    if not path.exists():
        return
    rows = read_csv(path)

    def auc(outcome: str, standard: str) -> str:
        return fmt3(row_by(rows, outcome=outcome, standard=standard)["validation_weighted_auc"])

    checks = [
        ("infant population standard AUC", auc("Cohort infant death", "Population (empirical, sex-specific)")),
        ("infant WHO standard AUC", auc("Cohort infant death", "WHO fetal growth (EFW)")),
        ("infant INTERGROWTH standard AUC", auc("Cohort infant death", "INTERGROWTH-21st (EFW)")),
        ("fetal population standard AUC", auc("Fetal death", "Population (empirical, sex-specific)")),
        ("fetal INTERGROWTH standard AUC", auc("Fetal death", "INTERGROWTH-21st (EFW)")),
        ("infant customized standard AUC", auc("Cohort infant death", "Customized (sex + maternal race)")),
        ("infant population (race cells) AUC", auc("Cohort infant death", "Population (sex-specific)")),
        ("fetal customized standard AUC", auc("Fetal death", "Customized (sex + maternal race)")),
    ]
    for label, token in checks:
        require_contains(errors, main_text, token, label)


def verify_robustness_claims(errors: list[str], main_text: str) -> None:
    path = ROOT / "app_data" / "robustness_multiverse_summary.csv"
    if not path.exists():
        return
    rows = read_csv(path)
    n_spec = rows[0]["n_specifications"] if rows else "0"
    require_contains(errors, main_text, str(int(float(n_spec))), "multiverse specification count")
    c4 = next((r for r in rows if r["conclusion"].startswith("C4")), None)
    if c4 is not None:
        require_contains(
            errors, main_text, fmt1(100.0 * float(c4["fraction_specs_supporting"])),
            "multiverse C4 support",
        )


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
    verify_cause_specific_claims(errors, main_text_for_numbers)
    verify_disparity_claims(errors, main_text_for_numbers)
    verify_covid_claims(errors, main_text_for_numbers)
    verify_standards_claims(errors, main_text_for_numbers)
    verify_robustness_claims(errors, main_text_for_numbers)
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
