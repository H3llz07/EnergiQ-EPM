"""Local reproducible exporter for the EnergiQ 9-phase jury notebook."""

from __future__ import annotations

import argparse
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import nbformat
from nbconvert import HTMLExporter
from nbconvert.preprocessors import ExecutePreprocessor

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_NOTEBOOK = ROOT / "notebooks" / "energiq_reproducible.ipynb"
DEFAULT_RAW_DIR = ROOT / "data" / "raw" / "epm"
DEFAULT_PROCESSED_DIR = ROOT / "data" / "processed"
DEFAULT_OUTPUTS_DIR = ROOT / "outputs"


@contextmanager
def _scoped_env(updates: dict[str, str | None]) -> Iterator[None]:
    """Temporarily apply environment overrides without leaking state across runs."""
    previous: dict[str, str | None] = {key: os.environ.get(key) for key in updates}
    try:
        for key, value in updates.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        yield
    finally:
        for key, old_value in previous.items():
            if old_value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old_value


def export_jury_notebook(
    *,
    notebook_path: Path = DEFAULT_NOTEBOOK,
    raw_dir: Path = DEFAULT_RAW_DIR,
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    outputs_dir: Path = DEFAULT_OUTPUTS_DIR,
    allow_demo: bool = False,
    no_input: bool = False,
    smoke_households: int | None = None,
    smoke_days: int | None = None,
    timeout: int = 300,
) -> dict[str, str]:
    """Execute the 9-phase notebook without mutating the source file and export ipynb + html."""
    nb_path = Path(notebook_path).resolve()
    out_dir = Path(outputs_dir).resolve()
    proc_dir = Path(processed_dir).resolve()
    raw_path = Path(raw_dir).resolve()

    if not nb_path.exists():
        raise FileNotFoundError(f"Notebook no encontrado: {nb_path}")

    out_dir.mkdir(parents=True, exist_ok=True)
    proc_dir.mkdir(parents=True, exist_ok=True)

    nb = nbformat.read(nb_path, as_version=4)

    env_updates: dict[str, str | None] = {
        "MPLBACKEND": "Agg",
        "ENERGIQ_RAW_DIR": str(raw_path),
        "ENERGIQ_PROCESSED_DIR": str(proc_dir),
        "ENERGIQ_OUTPUTS_DIR": str(out_dir),
        "ENERGIQ_ALLOW_DEMO": "1" if allow_demo else None,
        "ENERGIQ_SMOKE_HOUSEHOLDS": str(smoke_households) if smoke_households is not None else None,
        "ENERGIQ_SMOKE_DAYS": str(smoke_days) if smoke_days is not None else None,
    }

    ep = ExecutePreprocessor(timeout=timeout, kernel_name="python3")
    with _scoped_env(env_updates):
        ep.preprocess(nb, {"metadata": {"path": str(nb_path.parent)}})

    executed_nb_path = out_dir / "energiq_epm_ejecutado.ipynb"
    nbformat.write(nb, executed_nb_path)

    exporter = HTMLExporter(exclude_input=no_input, embed_images=True)
    exporter.template_name = "lab"
    html_body, _ = exporter.from_notebook_node(nb)

    html_report_path = out_dir / "reporte_epm_jurados.html"
    html_report_path.write_text(html_body, encoding="utf-8")

    return {
        "executed_notebook": str(executed_nb_path),
        "html_report": str(html_report_path),
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Ejecuta localmente el notebook narrativo de 9 fases sobre data/raw/epm/ "
            "y exporta los entregables gitignoreados en outputs/."
        )
    )
    parser.add_argument(
        "--notebook",
        type=Path,
        default=DEFAULT_NOTEBOOK,
        help="Ruta al notebook fuente limpio (por defecto notebooks/energiq_reproducible.ipynb).",
    )
    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=DEFAULT_RAW_DIR,
        help="Directorio con CSV reales de EPM (por defecto data/raw/epm).",
    )
    parser.add_argument(
        "--processed-dir",
        type=Path,
        default=DEFAULT_PROCESSED_DIR,
        help="Directorio para artefactos procesados Parquet/JSON.",
    )
    parser.add_argument(
        "--outputs-dir",
        type=Path,
        default=DEFAULT_OUTPUTS_DIR,
        help="Directorio de salida gitignoreado (por defecto outputs).",
    )
    parser.add_argument(
        "--no-input",
        action="store_true",
        help="Oculta las celdas de código en reporte_epm_jurados.html para lectura ejecutiva.",
    )
    parser.add_argument(
        "--allow-demo",
        action="store_true",
        help="Permite dataset sintético solo para smoke tests (desactivado por defecto).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=300,
        help="Tiempo máximo de ejecución por celda en segundos (por defecto 300).",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    result = export_jury_notebook(
        notebook_path=args.notebook,
        raw_dir=args.raw_dir,
        processed_dir=args.processed_dir,
        outputs_dir=args.outputs_dir,
        allow_demo=args.allow_demo,
        no_input=args.no_input,
        timeout=args.timeout,
    )
    print(f"Notebook ejecutado: {result['executed_notebook']}")
    print(f"Reporte HTML jurados: {result['html_report']}")


if __name__ == "__main__":
    main()
