"""Typer CLI entrypoint for EnergiQ synthetic generation, data auditing, and pipeline runs."""

import json
from dataclasses import asdict
from enum import StrEnum
from pathlib import Path

import typer
from pydantic import ValidationError

from energiq.audit.profiler import audit_raw_dataset
from energiq.config import EnergiQConfig
from energiq.pipeline import run_full_pipeline
from energiq.synthetic.generator import generate_synthetic_dataset


class DatasetMode(StrEnum):
    SYNTHETIC_DEMO = "synthetic_demo"
    EPM_REAL = "epm_real"


app = typer.Typer(
    name="energiq",
    help="EnergiQ CLI — Generacion sintetica, auditoria de datos y ejecucion reproducible.",
    no_args_is_help=True,
)


def _resolve_raw_dir(raw_dir: Path | None, dataset_mode: DatasetMode) -> Path:
    """Resolve raw dataset directory by dataset_mode while honoring explicit --raw-dir."""
    if raw_dir is not None:
        return raw_dir
    preferred = (
        Path("data/raw/epm") if dataset_mode == DatasetMode.EPM_REAL else Path("data/raw/synthetic")
    )
    if preferred.exists():
        return preferred
    return Path("data/raw")


@app.command("generate-synthetic")
def cmd_generate_synthetic(
    output_dir: Path = typer.Option(Path("data/raw/synthetic"), help="Directorio de salida."),
    n_households: int = typer.Option(120, min=4, help="Cantidad de hogares sinteticos."),
    days: int = typer.Option(60, min=4, help="Dias de lecturas horarias."),
    seed: int = typer.Option(42, help="Semilla determinista."),
) -> None:
    """Generate deterministic synthetic dataset clearly marked as synthetic_demo."""
    meta = generate_synthetic_dataset(
        output_dir=output_dir,
        n_households=n_households,
        days=days,
        seed=seed,
    )
    typer.echo(json.dumps(meta, indent=2, ensure_ascii=False))


@app.command("audit")
def cmd_audit(
    raw_dir: Path | None = typer.Option(
        None,
        help="Directorio con archivos crudos (por defecto data/raw/epm o data/raw/synthetic).",
    ),
    config_dir: Path = typer.Option(Path("configs"), help="Directorio de configuraciones YAML."),
    dataset_mode: DatasetMode = typer.Option(
        DatasetMode.EPM_REAL,
        help="Modo de datos para resolver la subcarpeta por defecto cuando no se pasa --raw-dir.",
    ),
    save_json: Path | None = typer.Option(
        Path("data/processed/raw_audit_report.json"),
        help="Ruta opcional para guardar el reporte JSON.",
    ),
) -> None:
    """Profile raw dataset quality, missing values, coverage, and optional AMI columns."""
    resolved_dir = _resolve_raw_dir(raw_dir, dataset_mode)
    try:
        cfg = EnergiQConfig.load(config_dir)
        report = audit_raw_dataset(raw_dir=resolved_dir, mapping=cfg.schema_mapping)
    except (FileNotFoundError, ValueError, ValidationError) as exc:
        typer.secho(f"Error al auditar el dataset: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(code=1) from exc

    payload = report.model_dump_json(indent=2)
    if save_json is not None:
        save_json.parent.mkdir(parents=True, exist_ok=True)
        save_json.write_text(payload + "\n", encoding="utf-8")
    typer.echo(payload)


@app.command("run")
def cmd_run(
    raw_dir: Path | None = typer.Option(
        None,
        help="Directorio de datos crudos (por defecto data/raw/epm o data/raw/synthetic).",
    ),
    config_dir: Path = typer.Option(Path("configs"), help="Directorio de configuraciones YAML."),
    processed_dir: Path = typer.Option(
        Path("data/processed"), help="Directorio de artefactos Parquet/JSON."
    ),
    outputs_dir: Path = typer.Option(Path("outputs"), help="Directorio de entregables CSV."),
    dataset_mode: DatasetMode = typer.Option(
        DatasetMode.SYNTHETIC_DEMO,
        help="Modo de datos: synthetic_demo o epm_real.",
    ),
) -> None:
    """Run full reproducible EnergiQ ETL, analytics, and CSV export pipeline."""
    resolved_dir = _resolve_raw_dir(raw_dir, dataset_mode)
    try:
        summary = run_full_pipeline(
            raw_dir=resolved_dir,
            config_dir=config_dir,
            processed_dir=processed_dir,
            outputs_dir=outputs_dir,
            dataset_mode=dataset_mode.value,
        )
    except (FileNotFoundError, ValueError, ValidationError) as exc:
        typer.secho(f"Error al ejecutar el pipeline: {exc}", err=True, fg=typer.colors.RED)
        raise typer.Exit(code=1) from exc

    typer.echo(json.dumps(asdict(summary), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    app()
