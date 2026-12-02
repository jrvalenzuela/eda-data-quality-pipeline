"""Contratos de esquema Pandera para validar las tablas crudas en data/raw/."""

from __future__ import annotations

import pandas as pd
import pandera.pandas as pa

NATURAL_KEY: list[str] = ["date", "home_team", "away_team"]
ISO_DATE_REGEX = r"^\d{4}-\d{2}-\d{2}$"


def _is_valid_iso_date(series: pd.Series) -> pd.Series:
    """Verifica que todas las fechas existan en el calendario (YYYY-MM-DD)."""
    return pd.to_datetime(series, format="%Y-%m-%d", errors="coerce").notna()


def _no_edge_whitespace(series: pd.Series) -> pd.Series:
    """Verifica que no existan espacios ocultos al inicio o final."""
    return series.isna() | (series == series.str.strip())


def _date_column() -> pa.Column:
    return pa.Column(
        str,
        nullable=False,
        checks=[
            pa.Check.str_matches(ISO_DATE_REGEX, name="iso_date_format"),
            pa.Check(_is_valid_iso_date, name="valid_calendar_date"),
        ],
    )


def _required_text_column() -> pa.Column:
    return pa.Column(
        str,
        nullable=False,
        checks=[
            pa.Check.str_length(min_value=1, name="non_empty_text"),
            pa.Check(_no_edge_whitespace, name="no_edge_whitespace"),
        ],
    )


RESULTS_SCHEMA = pa.DataFrameSchema(
    columns={
        "date": _date_column(),
        "home_team": _required_text_column(),
        "away_team": _required_text_column(),
        "home_score": pa.Column(
            int,
            nullable=False,
            checks=[pa.Check.ge(0), pa.Check.le(50)],
        ),
        "away_score": pa.Column(
            int,
            nullable=False,
            checks=[pa.Check.ge(0), pa.Check.le(50)],
        ),
        "tournament": _required_text_column(),
        "city": _required_text_column(),
        "country": _required_text_column(),
        "neutral": pa.Column(bool, nullable=False),
    },
    checks=[
        pa.Check(
            lambda df: df["home_team"] != df["away_team"],
            name="distinct_teams",
        ),
    ],
    strict=True,
    coerce=False,
)

SHOOTOUTS_SCHEMA = pa.DataFrameSchema(
    columns={
        "date": _date_column(),
        "home_team": _required_text_column(),
        "away_team": _required_text_column(),
        "winner": _required_text_column(),
        "first_shooter": pa.Column(
            str,
            nullable=True,
            checks=[
                pa.Check.str_length(min_value=1, name="non_empty_if_present"),
                pa.Check(_no_edge_whitespace, name="no_edge_whitespace"),
            ],
        ),
    },
    checks=[
        pa.Check(
            lambda df: df["home_team"] != df["away_team"],
            name="distinct_teams",
        ),
        pa.Check(
            lambda df: (
                (df["winner"] == df["home_team"]) | (df["winner"] == df["away_team"])
            ),
            name="winner_in_match",
        ),
        pa.Check(
            lambda df: (
                df["first_shooter"].isna()
                | (df["first_shooter"] == df["home_team"])
                | (df["first_shooter"] == df["away_team"])
            ),
            name="first_shooter_in_match",
        ),
    ],
    strict=True,
    coerce=False,
)

GOALSCORERS_SCHEMA = pa.DataFrameSchema(
    columns={
        "date": _date_column(),
        "home_team": _required_text_column(),
        "away_team": _required_text_column(),
        "team": _required_text_column(),
        "scorer": pa.Column(
            str,
            nullable=True,
            checks=pa.Check(_no_edge_whitespace, name="no_edge_whitespace"),
        ),
        "minute": pa.Column(
            float,
            nullable=True,
            checks=pa.Check.in_range(1.0, 150.0),
        ),
        "own_goal": pa.Column(bool, nullable=False),
        "penalty": pa.Column(bool, nullable=False),
        "assist": pa.Column(
            str,
            nullable=True,
            checks=pa.Check(_no_edge_whitespace, name="no_edge_whitespace"),
        ),
    },
    checks=[
        pa.Check(
            lambda df: df["home_team"] != df["away_team"],
            name="distinct_teams",
        ),
        pa.Check(
            lambda df: (
                (df["team"] == df["home_team"]) | (df["team"] == df["away_team"])
            ),
            name="team_in_match",
        ),
    ],
    strict=True,
    coerce=False,
)


def validate_raw_datasets(
    results_df: pd.DataFrame,
    shootouts_df: pd.DataFrame,
    goalscorers_df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Valida los 3 DataFrames crudos con lazy=True para reportar todos los errores."""
    validated_results = RESULTS_SCHEMA.validate(results_df, lazy=True)
    validated_shootouts = SHOOTOUTS_SCHEMA.validate(shootouts_df, lazy=True)
    validated_goalscorers = GOALSCORERS_SCHEMA.validate(goalscorers_df, lazy=True)
    return validated_results, validated_shootouts, validated_goalscorers
