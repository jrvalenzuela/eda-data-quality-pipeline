"""Tests unitarios para las funciones de auditoría en src/audit.py."""

import pandas as pd

from audit import build_audit_report, check_referential_integrity, profile_table
from schemas import NATURAL_KEY


def test_profile_table_detects_nulls_duplicates_whitespace_and_stats() -> None:
    df = pd.DataFrame(
        {
            "date": ["2020-01-01", "2020-01-01", "2020-01-02"],
            "home_team": ["Chile", "Chile", " chile "],
            "away_team": ["Peru", "Peru", "Bolivia"],
            "home_score": [2, 2, 0],
            "away_score": [1, 1, None],
        }
    )

    profile = profile_table(df, "results_sample", key_cols=NATURAL_KEY)

    assert profile["rows"] == 3
    assert profile["cols"] == 5
    assert profile["exact_duplicates"] == 1
    assert profile["key_duplicates"] == 1
    assert profile["nulls"]["away_score"]["count"] == 1
    assert profile["numeric_summary"]["home_score"]["min"] == 0.0
    assert profile["numeric_summary"]["home_score"]["max"] == 2.0
    assert profile["categorical_summary"]["home_team"]["whitespace_issues"] == 1


def test_check_referential_integrity_detects_orphans_non_draws_and_mismatches() -> None:
    results = pd.DataFrame(
        {
            "date": ["1974-02-17", "1974-02-17", "2022-12-18", "2023-05-01"],
            "home_team": ["Tahiti", "Tahiti", "Argentina", "Brazil"],
            "away_team": ["New Caledonia", "New Caledonia", "France", "Uruguay"],
            "home_score": [2, 1, 3, 2],
            "away_score": [1, 2, 3, 0],
            "tournament": ["Friendly", "Friendly", "FIFA World Cup", "Copa America"],
        }
    )
    shootouts = pd.DataFrame(
        {
            "date": ["2022-12-18", "2023-05-01", "2011-06-29"],
            "home_team": ["Argentina", "Brazil", "Saare County"],
            "away_team": ["France", "Uruguay", "Åland Islands"],
            "winner": ["Argentina", "Brazil", "Åland Islands"],
            "first_shooter": ["France", None, None],
        }
    )
    goalscorers = pd.DataFrame(
        {
            "date": ["2023-05-01", "2023-05-01", "2023-05-01"],
            "home_team": ["Brazil", "Brazil", "Brazil"],
            "away_team": ["Uruguay", "Uruguay", "Uruguay"],
            "team": ["Brazil", "Brazil", "Brazil"],
            "scorer": ["Player A", "Player A", "Player B"],
            "minute": [None, None, 122.0],
            "own_goal": [False, False, False],
            "penalty": [False, False, False],
            "assist": [None, None, None],
        }
    )

    integrity = check_referential_integrity(results, shootouts, goalscorers)

    assert len(integrity["results_key_duplicate_rows"]) == 2
    assert len(integrity["shootouts_orphans"]) == 1
    assert integrity["shootouts_non_draw_count"] == 1
    assert integrity["goalscorers_orphan_keys"] == 0
    assert integrity["goalscorers_friendly_matches"] == 0
    assert integrity["goalscorers_score_mismatch_count"] == 1
    assert integrity["goalscorers_dup_breakdown"]["duplicate_rows_extra"] == 1
    assert integrity["goalscorers_dup_breakdown"]["minute_null_rows"] == 2
    assert integrity["goalscorers_minute_over_120"] == 1


def test_build_audit_report_contains_all_five_data_audit_sections() -> None:
    sample_res = pd.DataFrame(
        {
            "date": ["2022-12-18"],
            "home_team": ["Argentina"],
            "away_team": ["France"],
            "home_score": [3],
            "away_score": [3],
            "tournament": ["FIFA World Cup"],
            "city": ["Lusail"],
            "country": ["Qatar"],
            "neutral": [True],
        }
    )
    sample_sho = pd.DataFrame(
        {
            "date": ["2022-12-18"],
            "home_team": ["Argentina"],
            "away_team": ["France"],
            "winner": ["Argentina"],
            "first_shooter": ["France"],
        }
    )
    sample_goa = pd.DataFrame(
        {
            "date": ["2022-12-18"],
            "home_team": ["Argentina"],
            "away_team": ["France"],
            "team": ["Argentina"],
            "scorer": ["Lionel Messi"],
            "minute": [23.0],
            "own_goal": [False],
            "penalty": [True],
            "assist": [None],
        }
    )

    profiles = [profile_table(sample_res, "results.csv", key_cols=NATURAL_KEY)]
    integrity = check_referential_integrity(sample_res, sample_sho, sample_goa)
    md = build_audit_report(profiles, integrity, {"results.csv": "PASS"})

    for heading in (
        "## 1. Inspección estructural",
        "## 2. Completitud y duplicados",
        "## 3. Validez, anomalías e integridad referencial",
        "## 4. Riesgos analíticos",
        "## 5. Propuesta accionable",
    ):
        assert heading in md
