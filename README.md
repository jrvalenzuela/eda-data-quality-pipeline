# EDA & Data Quality Pipeline (Laboratorio Agéntico)

Proyecto práctico para aprender **Ciencia de Datos / Análisis de Datos** y **desarrollo agéntico** en paralelo usando Antigravity.

## Objetivo
Construir un pipeline reproducible en Python que tome el dataset **International Football Results (1872–presente)**, valide su calidad de datos automáticamente con `pandera`, realice limpieza trazable y genere un reporte visual interactivo — respaldado por tests automatizados (`pytest`), `ruff`, `pre-commit` y CI en GitHub Actions.

## Dataset elegido y alcance (Fase 1)

- **Fuente:** [martj42/international_results](https://github.com/martj42/international_results) (`results.csv`, `shootouts.csv` y `goalscorers.csv`), descargados de forma reproducible en `data/raw/` (inmutables e ignorados por Git).
- **Horizonte temporal:** Historia completa (`1872–2026`) sobre `results.csv`, más una **ventana moderna** (definida con evidencia de cobertura en Fase 2) al cruzar con `shootouts.csv` y `goalscorers.csv`.
- **Segmentación transversal:** Se incluyen todos los partidos, separando explícitamente **Amistosos (`Friendly`) vs. Oficiales**.
- **Puerta abierta a Fase 5 (ML baseline):** Variable objetivo candidata `match_outcome` (`home_win`, `draw`, `away_win`) con **split cronológico estricto** para evitar *temporal leakage*.

### Preguntas de análisis (Q1–Q4)

| # | Pregunta | Tablas | Métricas clave | Riesgos de calidad a auditar |
| :-: | :--- | :--- | :--- | :--- |
| **Q1** | **Ventaja de localía:** ¿Cuánto pesa jugar en casa vs. sede neutral, cómo cambió en el tiempo y difiere entre amistosos y oficiales? | `results.csv` | % victoria local / empate / visita y diferencia de gol por década y tipo de partido | Llaves duplicadas, inconsistencias en `neutral`, puntajes imposibles |
| **Q2** | **Evolución de goles y minutos:** ¿Bajó el promedio de goles por partido y en qué minutos se anota más (penales y autogoles)? | `results.csv` + `goalscorers.csv` | Goles totales por partido por década; distribución por minuto y % de `penalty` / `own_goal` | Sesgo de cobertura (`goalscorers.csv` solo cubre torneos oficiales), minutos nulos o > 120, dobletes sin minuto |
| **Q3** | **Tandas de penales:** ¿El equipo que patea primero (`first_shooter`) gana significativamente más del 50%? | `shootouts.csv` (+ `results.csv`) | Tasa de victoria cuando `first_shooter == winner`, tamaño muestral útil e intervalo de confianza / test binomial | Alto % de nulos en `first_shooter` (~63.5%), registros huérfanos y tandas en llaves ida/vuelta |
| **Q4** | **Dominio por era e identidades históricas:** ¿Qué selecciones dominan por década y cuánto cambia el ranking según cómo tratemos países históricos? | `results.csv` | Tasa de victoria, diferencia de gol y partidos jugados por década (con umbral mínimo) | Cambios de nombre y disoluciones históricas (URSS, Yugoslavia, Alemania Occidental, etc.) |

## Estructura del proyecto

```text
eda-data-quality-pipeline/
├── AGENTS.md                        # Reglas del proyecto (cargadas automáticamente por el agente)
├── ROADMAP.md                       # Ruta de aprendizaje paso a paso (Fases 1 a 5)
├── pyproject.toml                   # Dependencias (uv) y configuración de ruff / pytest
├── .pre-commit-config.yaml          # Hooks locales (higiene + ruff)
├── .github/workflows/ci.yml         # CI en GitHub Actions (ruff + pytest)
├── .agents/skills/data-audit/       # Skill personalizada de auditoría de datos
├── data/
│   ├── raw/                         # Datos originales (inmutables, ignorados por Git)
│   └── processed/                   # Datos limpios generados por el pipeline
├── src/
│   ├── ingest.py                    # Descarga reproducible de los 3 CSVs
│   ├── schemas.py                   # Contratos de esquema con Pandera (Fase 2)
│   └── audit.py                     # Auditoría de calidad y perfilado (Fase 2)
├── tests/                           # Tests unitarios y de contrato (pytest)
└── reports/                         # Reportes generados localmente (ignorados por Git)
```

## Comandos rápidos

```powershell
# Instalar dependencias reproducibles con uv
uv sync --extra dev

# Descargar los 3 CSVs crudos en data/raw/
uv run python src/ingest.py

# Ejecutar auditoría de calidad y generar reports/phase2_audit_report.md
uv run python src/audit.py

# Verificaciones de calidad de código y tests
uv run ruff check .
uv run ruff format --check .
uv run pytest -v
```
