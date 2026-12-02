import json
from pathlib import Path

import nbformat
import pytest
from nbconvert.preprocessors import CellExecutionError

from scripts.export_jury_notebook import export_jury_notebook

ROOT = Path(__file__).resolve().parent.parent
NOTEBOOK_PATH = ROOT / "notebooks" / "energiq_reproducible.ipynb"


def test_notebook_structure_nine_phases_and_clean_git_state() -> None:
    assert NOTEBOOK_PATH.exists(), f"Missing notebook at {NOTEBOOK_PATH}"
    raw = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    nb = nbformat.reads(json.dumps(raw), as_version=4)

    markdown_text = "\n".join(cell.source for cell in nb.cells if cell.cell_type == "markdown")
    for phase_idx in range(10):
        assert f"Fase {phase_idx}" in markdown_text, f"Missing Fase {phase_idx} heading"

    code_cells = [cell for cell in nb.cells if cell.cell_type == "code"]
    assert len(code_cells) >= 10

    for idx, cell in enumerate(code_cells):
        assert cell.get("outputs", []) == [], f"Code cell {idx} must have empty outputs in Git"
        assert cell.get("execution_count") is None, (
            f"Code cell {idx} must have execution_count=None in Git"
        )

    all_code = "\n".join(cell.source for cell in code_cells)
    assert "ENERGIQ_ALLOW_DEMO" in all_code
    assert "data" in all_code and "epm" in all_code
    assert "isotónica" not in markdown_text.lower()
    assert all_code.count("load_raw_tables(") == 1
    assert "billing_df.select(bill_cols).head(" not in all_code
    assert "billing_df.head(" not in all_code


def test_notebook_strict_epm_mode_fails_without_allow_demo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty_raw = tmp_path / "raw_empty"
    empty_raw.mkdir()
    processed_dir = tmp_path / "processed"
    outputs_dir = tmp_path / "outputs"
    monkeypatch.delenv("ENERGIQ_ALLOW_DEMO", raising=False)

    with pytest.raises((CellExecutionError, FileNotFoundError, RuntimeError)):
        export_jury_notebook(
            notebook_path=NOTEBOOK_PATH,
            raw_dir=empty_raw,
            processed_dir=processed_dir,
            outputs_dir=outputs_dir,
            allow_demo=False,
            no_input=False,
            timeout=120,
        )


def test_notebook_smoke_execution_produces_eight_charts_and_html_export(
    tmp_path: Path,
) -> None:
    raw_smoke = tmp_path / "raw_smoke"
    processed_dir = tmp_path / "processed"
    outputs_dir = tmp_path / "outputs"

    res = export_jury_notebook(
        notebook_path=NOTEBOOK_PATH,
        raw_dir=raw_smoke,
        processed_dir=processed_dir,
        outputs_dir=outputs_dir,
        allow_demo=True,
        no_input=True,
        smoke_households=15,
        smoke_days=14,
        timeout=180,
    )

    executed_nb_path = Path(res["executed_notebook"])
    html_report_path = Path(res["html_report"])
    assert executed_nb_path.exists()
    assert html_report_path.exists()

    executed_nb = nbformat.read(executed_nb_path, as_version=4)
    png_count = sum(
        1
        for cell in executed_nb.cells
        if cell.cell_type == "code"
        for out in cell.get("outputs", [])
        if "data" in out and "image/png" in out["data"]
    )
    assert png_count >= 8, f"Expected at least 8 rendered PNG charts, got {png_count}"

    for csv_name in ("tabla_ice_hogares.csv", "escenarios_el_nino.csv", "portafolio.csv"):
        csv_path = outputs_dir / csv_name
        assert csv_path.exists(), f"Missing expected pipeline CSV output: {csv_path}"
        assert csv_path.stat().st_size > 0

    html_text = html_report_path.read_text(encoding="utf-8")
    assert "data:image/png;base64," in html_text
    assert "Fase 9" in html_text
    assert "IPMVP" in html_text
    assert "Paridad BH-FDR Notebook vs. audit_metrics.json: OK (100%)" in html_text

    # Ensure source notebook in repo remained untouched (zero outputs)
    source_nb = nbformat.read(NOTEBOOK_PATH, as_version=4)
    for cell in source_nb.cells:
        if cell.cell_type == "code":
            assert cell.get("outputs", []) == []
            assert cell.get("execution_count") is None
