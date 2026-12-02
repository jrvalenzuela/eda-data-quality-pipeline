"""Tests unitarios y de contrato para los esquemas Pandera en src/schemas.py."""

from pathlib import Path

import pandas as pd
import pandera.errors
import pytest

from schemas import (
    GOALSCORERS_SCHEMA,
    RESULTS_SCHEMA,
    SHOOTOUTS_SCHEMA,
    validate_raw_datasets,
)

RAW_DIR = Path("data/raw")
RAW_FILES_PRESENT = all(
    (RAW_DIR / name).exists()
    for name in ("results.csv", "shootouts.csv", "goalscorers.csv")
)


def _sample_results() -> pd.DataFrame:
    return pd.DataFrame(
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


def _sample_shootouts() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": ["2022-12-18", "1976-06-20"],
            "home_team": ["Argentina", "Czechoslovakia"],
            "away_team": ["France", "Germany"],
            "winner": ["Argentina", "Czechoslovakia"],
            "first_shooter": ["France", None],
        }
    )


def _sample_goalscorers() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": ["1919-05-29", "1963-11-26"],
            "home_team": ["Brazil", "Ghana"],
            "away_team": ["Uruguay", "Ethiopia"],
            "team": ["Brazil", "Ghana"],
            "scorer": ["Arthur Friedenreich", None],
            "minute": [122.0, None],
            "own_goal": [False, False],
            "penalty": [False, False],
            "assist": [None, None],
        }
    )


def test_valid_synthetic_datasets_pass_all_schemas() -> None:
    res, sho, goa = validate_raw_datasets(
        _sample_results(),
        _sample_shootouts(),
        _sample_goalscorers(),
    )
    assert len(res) == 1
    assert len(sho) == 2
    assert len(goa) == 2


@pytest.mark.parametrize(
    ("column", "bad_value"),
    [
        ("home_score", -1),
        ("away_score", 99),
        ("home_team", "France"),
        ("date", "2022-02-30"),
        ("date", "18/12/2022"),
        ("city", " Lusail"),
    ],
)
def test_results_schema_rejects_invalid_values(
    column: str,
    bad_value: object,
) -> None:
    df = _sample_results()
    df[column] = [bad_value]
    with pytest.raises(pandera.errors.SchemaErrors):
        RESULTS_SCHEMA.validate(df, lazy=True)


def test_results_schema_rejects_extra_column() -> None:
    df = _sample_results().assign(unexpected_col="x")
    with pytest.raises(pandera.errors.SchemaErrors):
        RESULTS_SCHEMA.validate(df, lazy=True)


@pytest.mark.parametrize(
    ("column", "bad_value"),
    [
        ("winner", "Brazil"),
        ("first_shooter", "Spain"),
        ("home_team", "France"),
    ],
)
def test_shootouts_schema_rejects_inconsistent_teams(
    column: str,
    bad_value: str,
) -> None:
    df = _sample_shootouts().iloc[[0]].copy()
    df[column] = [bad_value]
    with pytest.raises(pandera.errors.SchemaErrors):
        SHOOTOUTS_SCHEMA.validate(df, lazy=True)


@pytest.mark.parametrize(
    ("column", "bad_value"),
    [
        ("minute", 0.0),
        ("minute", -5.0),
        ("minute", 151.0),
        ("team", "Argentina"),
    ],
)
def test_goalscorers_schema_rejects_invalid_values(
    column: str,
    bad_value: object,
) -> None:
    df = _sample_goalscorers().iloc[[0]].copy()
    df[column] = [bad_value]
    with pytest.raises(pandera.errors.SchemaErrors):
        GOALSCORERS_SCHEMA.validate(df, lazy=True)


@pytest.mark.skipif(
    not RAW_FILES_PRESENT,
    reason="Los CSVs crudos en data/raw/ no se versionan en CI.",
)
def test_real_raw_csvs_satisfy_pandera_contracts() -> None:
    res = pd.read_csv(RAW_DIR / "results.csv")
    sho = pd.read_csv(RAW_DIR / "shootouts.csv")
    goa = pd.read_csv(RAW_DIR / "goalscorers.csv")
    validated_res, validated_sho, validated_goa = validate_raw_datasets(res, sho, goa)
    assert len(validated_res) == len(res)
    assert len(validated_sho) == len(sho)
    assert len(validated_goa) == len(goa)
