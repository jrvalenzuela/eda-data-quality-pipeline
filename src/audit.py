"""Auditoría reproducible de calidad de datos (implementa la skill data-audit)."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import pandas as pd

from schemas import NATURAL_KEY, validate_raw_datasets

DEFAULT_RAW_DIR = Path("data/raw")
DEFAULT_REPORT_PATH = Path("reports/phase2_audit_report.md")


def profile_table(
    df: pd.DataFrame,
    name: str,
    key_cols: list[str] | None = None,
) -> dict[str, Any]:
    """Calcula perfil estructural, completitud, duplicados y validez de una tabla."""
    rows, cols = df.shape
    memory_mb = round(float(df.memory_usage(deep=True).sum()) / (1024**2), 3)

    nulls: dict[str, dict[str, float | int]] = {}
    for col in df.columns:
        null_count = int(df[col].isna().sum())
        null_pct = round((null_count / rows) * 100, 2) if rows > 0 else 0.0
        nulls[col] = {"count": null_count, "pct": null_pct}

    exact_duplicates = int(df.duplicated().sum())
    key_duplicates = int(df.duplicated(subset=key_cols).sum()) if key_cols else None

    numeric_summary: dict[str, dict[str, float]] = {}
    for col in df.select_dtypes(include="number").columns:
        series = df[col].dropna()
        if series.empty:
            continue
        quantiles = series.quantile([0.01, 0.5, 0.99])
        numeric_summary[col] = {
            "min": float(series.min()),
            "p01": float(quantiles.loc[0.01]),
            "median": float(quantiles.loc[0.5]),
            "p99": float(quantiles.loc[0.99]),
            "max": float(series.max()),
        }

    categorical_summary: dict[str, dict[str, Any]] = {}
    str_cols = df.select_dtypes(include=["string", "object"]).columns
    for col in str_cols:
        non_null = df[col].dropna().astype(str)
        whitespace_issues = int((non_null != non_null.str.strip()).sum())
        cardinality = int(non_null.nunique())
        lower_cardinality = int(non_null.str.lower().nunique())
        case_conflicts = cardinality - lower_cardinality
        top_values = [
            (str(val), int(cnt)) for val, cnt in non_null.value_counts().head(3).items()
        ]
        categorical_summary[col] = {
            "cardinality": cardinality,
            "whitespace_issues": whitespace_issues,
            "case_conflicts": case_conflicts,
            "top_values": top_values,
        }

    return {
        "name": name,
        "rows": rows,
        "cols": cols,
        "memory_mb": memory_mb,
        "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
        "nulls": nulls,
        "exact_duplicates": exact_duplicates,
        "key_duplicates": key_duplicates,
        "numeric_summary": numeric_summary,
        "categorical_summary": categorical_summary,
    }


def check_referential_integrity(
    results_df: pd.DataFrame,
    shootouts_df: pd.DataFrame,
    goalscorers_df: pd.DataFrame,
) -> dict[str, Any]:
    """Audita integridad entre tablas, anomalías relacionales y cobertura por década."""
    results_key_dups = results_df[
        results_df.duplicated(subset=NATURAL_KEY, keep=False)
    ][[*NATURAL_KEY, "home_score", "away_score", "tournament"]].to_dict("records")

    results_keys = set(
        results_df[NATURAL_KEY].itertuples(index=False, name=None),
    )

    shootout_missing_mask = [
        key not in results_keys
        for key in shootouts_df[NATURAL_KEY].itertuples(index=False, name=None)
    ]
    shootouts_orphans = shootouts_df.loc[shootout_missing_mask].to_dict("records")

    shootouts_merged = shootouts_df.merge(
        results_df[[*NATURAL_KEY, "home_score", "away_score"]].drop_duplicates(
            subset=NATURAL_KEY
        ),
        on=NATURAL_KEY,
        how="inner",
    )
    shootouts_non_draw_count = int(
        (shootouts_merged["home_score"] != shootouts_merged["away_score"]).sum()
    )

    goalscorers_unique_keys = goalscorers_df[NATURAL_KEY].drop_duplicates()
    goalscorers_orphan_keys = sum(
        key not in results_keys
        for key in goalscorers_unique_keys.itertuples(index=False, name=None)
    )

    goal_events_per_match = (
        goalscorers_df.groupby(NATURAL_KEY, as_index=False)
        .size()
        .rename(columns={"size": "n_goal_rows"})
    )
    goal_vs_results = goal_events_per_match.merge(
        results_df[
            [*NATURAL_KEY, "home_score", "away_score", "tournament"]
        ].drop_duplicates(subset=NATURAL_KEY),
        on=NATURAL_KEY,
        how="inner",
    )
    goal_vs_results["total_score"] = (
        goal_vs_results["home_score"] + goal_vs_results["away_score"]
    )
    goalscorers_score_mismatch_count = int(
        (goal_vs_results["n_goal_rows"] != goal_vs_results["total_score"]).sum()
    )
    goalscorers_friendly_matches = int(
        (goal_vs_results["tournament"] == "Friendly").sum()
    )

    goal_dup_rows = goalscorers_df[goalscorers_df.duplicated(keep=False)]
    goal_dup_breakdown = {
        "duplicate_rows_extra": int(goalscorers_df.duplicated().sum()),
        "involved_rows": len(goal_dup_rows),
        "minute_null_rows": int(goal_dup_rows["minute"].isna().sum()),
        "minute_non_null_rows": int(goal_dup_rows["minute"].notna().sum()),
    }
    goalscorers_minute_over_120 = int((goalscorers_df["minute"] > 120).sum())

    res_decades = results_df[NATURAL_KEY].copy()
    res_decades["decade"] = (
        pd.to_datetime(res_decades["date"], format="%Y-%m-%d").dt.year // 10
    ) * 10
    goa_flag = goalscorers_unique_keys.assign(has_goalscorers=True)
    sho_flag = shootouts_df[NATURAL_KEY].drop_duplicates().assign(has_shootout=True)

    cov = res_decades.merge(goa_flag, on=NATURAL_KEY, how="left").merge(
        sho_flag, on=NATURAL_KEY, how="left"
    )
    cov["has_goalscorers"] = cov["has_goalscorers"].fillna(False)
    cov["has_shootout"] = cov["has_shootout"].fillna(False)

    decade_coverage: list[dict[str, Any]] = []
    for decade, grp in cov.groupby("decade"):
        matches = len(grp)
        with_goals = int(grp["has_goalscorers"].sum())
        with_shootouts = int(grp["has_shootout"].sum())
        decade_coverage.append(
            {
                "decade": int(decade),
                "results_matches": matches,
                "goalscorers_matches": with_goals,
                "goalscorers_pct": round((with_goals / matches) * 100, 1)
                if matches > 0
                else 0.0,
                "shootouts_matches": with_shootouts,
            }
        )

    return {
        "results_key_duplicate_rows": results_key_dups,
        "shootouts_orphans": shootouts_orphans,
        "shootouts_non_draw_count": shootouts_non_draw_count,
        "goalscorers_orphan_keys": int(goalscorers_orphan_keys),
        "goalscorers_total_matches": len(goal_vs_results),
        "goalscorers_friendly_matches": goalscorers_friendly_matches,
        "goalscorers_score_mismatch_count": goalscorers_score_mismatch_count,
        "goalscorers_dup_breakdown": goal_dup_breakdown,
        "goalscorers_minute_over_120": goalscorers_minute_over_120,
        "decade_coverage": decade_coverage,
    }


def build_audit_report(
    profiles: list[dict[str, Any]],
    integrity: dict[str, Any],
    schema_status: dict[str, str],
) -> str:
    """Construye el reporte Markdown siguiendo los 5 pasos de la skill data-audit."""
    lines: list[str] = [
        "# Reporte de Auditoría de Calidad de Datos (Fase 2)",
        "",
        "Generado automáticamente por `src/audit.py` sobre los archivos inmutables de `data/raw/`.",
        "",
        "## 1. Inspección estructural y contratos Pandera",
        "",
        "| Tabla | Filas | Columnas | Memoria (MB) | Contrato Pandera |",
        "| :--- | ---: | ---: | ---: | :---: |",
    ]
    for p in profiles:
        status = schema_status.get(p["name"], "N/A")
        lines.append(
            f"| `{p['name']}` | {p['rows']:,} | {p['cols']} | "
            f"{p['memory_mb']:.2f} | {status} |"
        )

    lines.extend(["", "## 2. Completitud y duplicados", ""])
    for p in profiles:
        null_items = [
            f"`{col}`: {info['count']:,} ({info['pct']}%)"
            for col, info in p["nulls"].items()
            if info["count"] > 0
        ]
        null_summary = ", ".join(null_items) if null_items else "Sin nulos (0%)"
        key_dup_text = (
            str(p["key_duplicates"]) if p["key_duplicates"] is not None else "N/A"
        )
        lines.append(
            f"- **`{p['name']}`:** nulos = {null_summary} · "
            f"duplicados exactos = `{p['exact_duplicates']}` · "
            f"duplicados por clave natural = `{key_dup_text}`."
        )

    lines.extend(["", "## 3. Validez, anomalías e integridad referencial", ""])
    lines.extend(
        [
            "### 3.1 Resumen numérico",
            "",
            "| Tabla | Columna | Min | P1 | Mediana | P99 | Max |",
            "| :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for p in profiles:
        for col, stats in p["numeric_summary"].items():
            lines.append(
                f"| `{p['name']}` | `{col}` | {stats['min']:.1f} | "
                f"{stats['p01']:.1f} | {stats['median']:.1f} | "
                f"{stats['p99']:.1f} | {stats['max']:.1f} |"
            )

    lines.extend(
        [
            "",
            "### 3.2 Calidad en columnas de texto",
            "",
            "| Tabla | Columna | Cardinalidad | Espacios borde | Conflictos mayús/minús |",
            "| :--- | :--- | ---: | ---: | ---: |",
        ]
    )
    for p in profiles:
        for col, stats in p["categorical_summary"].items():
            lines.append(
                f"| `{p['name']}` | `{col}` | {stats['cardinality']:,} | "
                f"{stats['whitespace_issues']} | {stats['case_conflicts']} |"
            )

    dup_b = integrity["goalscorers_dup_breakdown"]
    lines.extend(
        [
            "",
            "### 3.3 Integridad relacional entre tablas",
            "",
            (
                f"- **Llaves duplicadas en `results.csv`:** "
                f"`{len(integrity['results_key_duplicate_rows'])}` filas involucradas "
                f"(`{integrity['results_key_duplicate_rows']}`)."
            ),
            (
                f"- **Shootouts huérfanos (sin match en `results.csv`):** "
                f"`{len(integrity['shootouts_orphans'])}` "
                f"(`{integrity['shootouts_orphans']}`)."
            ),
            (
                f"- **Shootouts cuyo partido no terminó en empate:** "
                f"`{integrity['shootouts_non_draw_count']}` (típico de llaves ida/vuelta)."
            ),
            (
                f"- **Goleadores huérfanos (sin match en `results.csv`):** "
                f"`{integrity['goalscorers_orphan_keys']}`."
            ),
            (
                f"- **Amistosos en `goalscorers.csv`:** "
                f"`{integrity['goalscorers_friendly_matches']}` de "
                f"`{integrity['goalscorers_total_matches']:,}` partidos cubiertos."
            ),
            (
                f"- **Descalces entre conteo de filas en `goalscorers.csv` y marcador:** "
                f"`{integrity['goalscorers_score_mismatch_count']}` partidos."
            ),
            (
                f"- **Duplicados exactos en `goalscorers.csv`:** "
                f"`{dup_b['duplicate_rows_extra']}` filas extra "
                f"(`{dup_b['involved_rows']}` involucradas: "
                f"`{dup_b['minute_null_rows']}` con `minute` nulo —dobletes históricos sin minuto— y "
                f"`{dup_b['minute_non_null_rows']}` con `minute` registrado)."
            ),
            (
                f"- **Goles con `minute > 120`:** `{integrity['goalscorers_minute_over_120']}` "
                "(desempate histórico Copa América 1919 con doble prórroga)."
            ),
            "",
            "### 3.4 Cobertura por década (guía para definir la ventana moderna)",
            "",
            "| Década | Partidos (`results`) | Con `goalscorers` | % Cobertura | Con `shootouts` |",
            "| ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for row in integrity["decade_coverage"]:
        lines.append(
            f"| {row['decade']}s | {row['results_matches']:,} | "
            f"{row['goalscorers_matches']:,} | {row['goalscorers_pct']:.1f}% | "
            f"{row['shootouts_matches']:,} |"
        )

    lines.extend(
        [
            "",
            "## 4. Riesgos analíticos y prevención de *target leakage*",
            "",
            "- **Sesgo de cobertura en Q2 (`goalscorers.csv`):** no contiene partidos amistosos (`Friendly`) y su cobertura varía por década; toda conclusión sobre minutos/penales/autogoles debe acotarse explícitamente a torneos oficiales.",
            "- **Muestra reducida en Q3 (`shootouts.csv`):** `first_shooter` tiene ~63.5% de nulos; el análisis del primer pateador debe reportar el `n` efectivo y validar que los nulos no sesguen por década o torneo.",
            "- **Identidades históricas en Q4 (`results.csv`):** selecciones disueltas o renombradas (URSS, Yugoslavia, Alemania Occidental, etc.) alteran rankings históricos si no se documenta explícitamente si se preservan o mapean.",
            "- **Anti-leakage para Fase 5 (`match_outcome`):** prohibido usar `home_score`, `away_score`, `goalscorers` o `shootouts` como *features* del mismo partido, y prohibido calcular promedios/rankings globales usando partidos futuros (split estrictamente cronológico).",
            "",
            "## 5. Propuesta accionable priorizada para la Fase 3",
            "",
            "1. **Resolver trazablemente la clave duplicada en `results.csv`** (`1974-02-17 Tahiti vs New Caledonia`) antes de guardar `data/processed/results.parquet` y activar unicidad estricta en el esquema limpio.",
            "2. **NO aplicar `drop_duplicates()` a ciegas sobre `goalscorers.csv`:** preservar dobletes con `minute` nulo y auditar los pocos duplicados con minuto no nulo y los 7 partidos con descalce de marcador.",
            "3. **Marcar explícitamente en `data/processed/`:** la bandera `is_friendly`, el flag de `shootout` huérfano/no-empate y el corte elegido para la ventana moderna.",
            "4. **Descartar o documentar `assist` (95.7% nulos)** para evitar conclusiones espurias sobre asistencias históricas.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audita los CSVs crudos en data/raw/ y genera un reporte Markdown."
    )
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=DEFAULT_RAW_DIR,
        help="Carpeta con los CSVs crudos (por defecto: data/raw).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_REPORT_PATH,
        help="Ruta del reporte Markdown (por defecto: reports/phase2_audit_report.md).",
    )
    args = parser.parse_args()

    results_df = pd.read_csv(args.raw_dir / "results.csv")
    shootouts_df = pd.read_csv(args.raw_dir / "shootouts.csv")
    goalscorers_df = pd.read_csv(args.raw_dir / "goalscorers.csv")

    validate_raw_datasets(results_df, shootouts_df, goalscorers_df)
    schema_status = {
        "results.csv": "PASS",
        "shootouts.csv": "PASS",
        "goalscorers.csv": "PASS",
    }

    profiles = [
        profile_table(results_df, "results.csv", key_cols=NATURAL_KEY),
        profile_table(shootouts_df, "shootouts.csv", key_cols=NATURAL_KEY),
        profile_table(goalscorers_df, "goalscorers.csv", key_cols=None),
    ]
    integrity = check_referential_integrity(results_df, shootouts_df, goalscorers_df)
    report_md = build_audit_report(profiles, integrity, schema_status)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report_md, encoding="utf-8")
    print(f"[OK] Contratos Pandera: PASS | Reporte generado en {args.output}")


if __name__ == "__main__":
    main()
