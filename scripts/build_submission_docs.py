"""Build the 5 official EPM Hackathon 2026 submission documents and deliverables ZIP.

Generates exclusively into ``outputs/entrega_epm/`` (gitignored & dockerignored):
1. 01_EnergiQ_Presentacion_Ejecutiva_Tecnica.pdf (16:9, 12 slides)
2. 02_EnergiQ_Declaracion_IA_Privacidad_y_Licencias.pdf (A4, Sec. 13 & Sec. 15)
3. 03_EnergiQ_Dossier_Metodologico_Resultados_y_Fase2.pdf (A4, full methodology + results)
4. 04_EnergiQ_Manual_Arquitectura_y_Guia_Evaluacion.pdf (A4, architecture + jury runbook)
5. 05_EnergiQ_Entregables_Ejecutados_EPM.zip (CSVs, multi-sheet Excel, JSON, HTML & PDFs)
Bonus: descripcion_plataforma.txt (<= 3000 chars for the submission form).

Run with ephemeral PDF/Excel tooling (without altering pyproject.toml):
    uv run --with playwright --with openpyxl --with pypdfium2 python scripts/build_submission_docs.py
"""

# ruff: noqa: E501
from __future__ import annotations

import argparse
import base64
import csv
import html
import importlib.metadata as importlib_md
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import tomllib
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import polars as pl

from energiq.analytics.campaigns import build_app_campaign_payload, build_campaign_csv_text

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_PROCESSED = REPO_ROOT / "data" / "processed"
OUTPUTS_DIR = REPO_ROOT / "outputs"
WEB_DIR = REPO_ROOT / "apps" / "web"
FONT_FILES_DIR = WEB_DIR / "node_modules" / "@fontsource" / "plus-jakarta-sans" / "files"
EPM_LOGO_PATH = WEB_DIR / "public" / "logo-epm.svg"
OPENAPI_PATH = REPO_ROOT / "apps" / "api" / "openapi.json"
PYPROJECT_PATH = REPO_ROOT / "pyproject.toml"
PACKAGE_JSON_PATH = WEB_DIR / "package.json"

AUTHORS_DISPLAY = "Julián Santiago Pico Pinzón · Jhonatan Alexander Mendez Roa"
INSTITUTION_DISPLAY = "Institución Universitaria Pascual Bravo"
TEAM_HEADER = f"Equipo EnergiQ · {INSTITUTION_DISPLAY}"
HACKATHON_TITLE = "Hackatón Innóvate Grupo EPM 2026"
SUBMISSION_DATE = "2026-12-03"
LIVE_WEB_URL = "https://energiq-epm.vercel.app/"
LIVE_API_BASE_URL = "https://energiq-api.onrender.com"
LIVE_API_DOCS_URL = "https://energiq-api.onrender.com/docs"
REPO_URL = "https://github.com/H3llz07/EnergiQ-EPM"
YOUTUBE_PITCH_URL = "https://youtu.be/vI7FTlnk6cM"

FONT_WEIGHTS: tuple[int, ...] = (400, 500, 600, 700, 800)

PYTHON_LICENSE_LABELS: dict[str, str] = {
    "fastapi": "MIT",
    "numpy": "BSD-3-Clause",
    "polars": "MIT",
    "pydantic": "MIT",
    "pydantic-settings": "MIT",
    "pyyaml": "MIT",
    "scikit-learn": "BSD-3-Clause",
    "scipy": "BSD-3-Clause",
    "typer": "MIT",
    "uvicorn": "BSD-3-Clause",
    "httpx": "BSD-3-Clause",
    "jupyter": "BSD-3-Clause",
    "matplotlib": "PSF-based (BSD-compatible)",
    "nbconvert": "BSD-3-Clause",
    "pytest": "MIT",
    "ruff": "MIT",
}

PYTHON_ROLES: dict[str, str] = {
    "fastapi": "API REST y generación OpenAPI",
    "numpy": "Cálculo vectorial e inferencia ML pura",
    "polars": "Motor tabular columnar en un solo pase",
    "pydantic": "Validación estricta de esquemas y contratos",
    "pydantic-settings": "Configuración y guardias de privacidad",
    "pyyaml": "Lectura de catálogos y mapeos declarativos",
    "scikit-learn": "K-Means, GroupKFold y regresión monotónica",
    "scipy": "Correlación Spearman, pruebas estadísticas y BH-FDR",
    "typer": "Interfaz CLI reproducible (audit / run)",
    "uvicorn": "Servidor ASGI local",
    "httpx": "Pruebas de integración sobre API FastAPI",
    "jupyter": "Ejecución reproducible del notebook de 9 fases",
    "matplotlib": "Gráficas técnicas del reporte del jurado",
    "nbconvert": "Exportación del notebook a HTML autocontenido",
    "pytest": "Suite automatizada de verificación",
    "ruff": "Linting y formato estricto Python 3.12",
}

WEB_ROLES: dict[str, str] = {
    "@fontsource/plus-jakarta-sans": "Tipografía local 100 % offline",
    "lenis": "Desplazamiento suave en escritorio",
    "lucide-react": "Iconografía vectorial de interfaz",
    "motion": "Transiciones controladas y micro-interacciones",
    "openapi-fetch": "Cliente HTTP tipado desde OpenAPI",
    "react": "Biblioteca de interfaz de usuario",
    "react-dom": "Renderizado DOM de la SPA",
    "react-router": "Enrutamiento framework SPA (ssr: false)",
    "recharts": "Visualización interactiva 24h y simuladores",
    "openapi-typescript": "Generación automática de tipos schema.d.ts",
    "tailwindcss": "Sistema visual y hojas de impresión @media print",
    "typescript": "Tipado estático estricto del frontend",
    "vite": "Empaquetador y servidor local de desarrollo",
    "vitest": "Pruebas unitarias y de componentes web",
}


@dataclass
class SubmissionContext:
    """In-memory snapshot of verified epm_real outputs, metadata, charts, and screenshots."""

    audit_metrics: dict[str, Any]
    audit_epm: dict[str, Any]
    households_df: pl.DataFrame
    recs_df: pl.DataFrame
    el_nino_rows: list[dict[str, str]]
    campaign_payload: dict[str, Any]
    campaign_csv_text: str
    python_deps: list[dict[str, str]]
    web_deps: list[dict[str, str]]
    openapi_endpoints: list[dict[str, str]]
    font_css: str
    epm_logo_svg: str
    charts_svg: dict[str, str]
    screenshots_b64: dict[str, str]


def esc(value: Any) -> str:
    """Escape dynamic text safely for HTML output."""
    return html.escape("" if value is None else str(value), quote=True)


def fmt_num(value: float | int | None, decimals: int = 0) -> str:
    """Format numbers cleanly using Spanish dot-thousands and comma-decimals."""
    if value is None:
        return "—"
    raw = f"{float(value):,.{decimals}f}"
    return raw.replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_cop(value: float | int | None) -> str:
    """Format Colombian Pesos concisely."""
    if value is None:
        return "—"
    return f"${fmt_num(round(float(value)), 0)} COP"


def _parse_req_name(spec: str) -> str:
    return re.split(r"[<>=!~\[\s]", spec.strip(), maxsplit=1)[0].lower()


def _resolve_python_license(pkg_name: str) -> str:
    if pkg_name in PYTHON_LICENSE_LABELS:
        return PYTHON_LICENSE_LABELS[pkg_name]
    try:
        meta = importlib_md.metadata(pkg_name)
        lic = meta.get("License-Expression") or meta.get("License") or "Permisiva (verificada)"
        return lic.splitlines()[0][:40]
    except importlib_md.PackageNotFoundError:
        return "Permisiva"


def _resolve_web_license(pkg_name: str) -> str:
    pkg_file = WEB_DIR / "node_modules" / pkg_name / "package.json"
    if pkg_file.exists():
        data = json.loads(pkg_file.read_text(encoding="utf-8"))
        return str(data.get("license") or "MIT")
    return "MIT"


def load_font_face_css() -> str:
    """Embed local Plus Jakarta Sans woff2 files as offline base64 @font-face rules."""
    rules: list[str] = []
    for weight in FONT_WEIGHTS:
        font_file = FONT_FILES_DIR / f"plus-jakarta-sans-latin-{weight}-normal.woff2"
        if not font_file.exists():
            continue
        b64 = base64.b64encode(font_file.read_bytes()).decode("ascii")
        rules.append(
            "@font-face {"
            " font-family: 'Plus Jakarta Sans';"
            f" font-weight: {weight};"
            " font-style: normal;"
            " font-display: block;"
            f" src: url('data:font/woff2;base64,{b64}') format('woff2');"
            "}"
        )
    return "\n".join(rules)


def load_epm_logo_svg() -> str:
    """Load official EPM SVG logo with accessible sizing class."""
    raw = EPM_LOGO_PATH.read_text(encoding="utf-8").strip()
    return raw.replace("<svg ", '<svg class="epm-logo-svg" ', 1)


def load_context() -> SubmissionContext:
    """Read verified artifacts from data/processed and outputs/ without inventing values."""
    audit_metrics_path = DATA_PROCESSED / "audit_metrics.json"
    audit_epm_path = OUTPUTS_DIR / "audit_epm.json"
    hh_path = DATA_PROCESSED / "households_ice.parquet"
    rec_path = DATA_PROCESSED / "recommendations.parquet"
    el_nino_csv = OUTPUTS_DIR / "escenarios_el_nino.csv"

    for required in (audit_metrics_path, audit_epm_path, hh_path, rec_path, el_nino_csv):
        if not required.exists():
            raise FileNotFoundError(f"Required artifact missing: {required}")

    audit_metrics = json.loads(audit_metrics_path.read_text(encoding="utf-8"))
    if audit_metrics.get("dataset_mode") != "epm_real":
        raise RuntimeError(
            "data/processed/audit_metrics.json is not in 'epm_real' mode. "
            "Run `uv run energiq run --raw-dir data/raw/epm --dataset-mode epm_real` first."
        )

    audit_epm = json.loads(audit_epm_path.read_text(encoding="utf-8"))
    households_df = pl.read_parquet(hh_path).sort("household_id")
    recs_df = pl.read_parquet(rec_path).sort(["household_id", "priority_rank"])

    with el_nino_csv.open(encoding="utf-8-sig") as fh:
        el_nino_rows = list(csv.DictReader(fh))

    campaign_payload = build_app_campaign_payload(households_df, recs_df)
    campaign_csv_text = build_campaign_csv_text(campaign_payload["items"])

    pyproject = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    py_specs = list(pyproject["project"]["dependencies"]) + list(
        pyproject["dependency-groups"]["dev"]
    )
    python_deps: list[dict[str, str]] = []
    for spec in py_specs:
        name = _parse_req_name(spec)
        python_deps.append(
            {
                "name": name,
                "spec": spec,
                "license": _resolve_python_license(name),
                "role": PYTHON_ROLES.get(name, "Soporte analítico / desarrollo"),
            }
        )

    pkg_json = json.loads(PACKAGE_JSON_PATH.read_text(encoding="utf-8"))
    web_deps: list[dict[str, str]] = []
    for name, ver in list(pkg_json["dependencies"].items()) + list(
        pkg_json["devDependencies"].items()
    ):
        if name.startswith("@types/") or name.startswith("@testing-library/"):
            continue
        web_deps.append(
            {
                "name": name,
                "spec": ver,
                "license": _resolve_web_license(name),
                "role": WEB_ROLES.get(name, "Soporte de compilación y pruebas"),
            }
        )

    openapi = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    openapi_endpoints: list[dict[str, str]] = []
    for path, methods in sorted(openapi["paths"].items()):
        for method, details in methods.items():
            openapi_endpoints.append(
                {
                    "method": method.upper(),
                    "path": path,
                    "tag": ", ".join(details.get("tags", ["core"])),
                    "summary": details.get("summary") or details.get("operationId") or "",
                }
            )

    return SubmissionContext(
        audit_metrics=audit_metrics,
        audit_epm=audit_epm,
        households_df=households_df,
        recs_df=recs_df,
        el_nino_rows=el_nino_rows,
        campaign_payload=campaign_payload,
        campaign_csv_text=campaign_csv_text,
        python_deps=python_deps,
        web_deps=web_deps,
        openapi_endpoints=openapi_endpoints,
        font_css=load_font_face_css(),
        epm_logo_svg=load_epm_logo_svg(),
        charts_svg={},
        screenshots_b64={},
    )


def _fig_to_clean_svg(fig: plt.Figure) -> str:
    buf = io.StringIO()
    fig.savefig(buf, format="svg", bbox_inches="tight", transparent=True)
    plt.close(fig)
    svg = buf.getvalue()
    idx = svg.find("<svg")
    if idx != -1:
        svg = svg[idx:]
    svg = svg.replace("<svg ", '<svg style="width:100%;height:auto;display:block;" ', 1)
    return svg


def build_charts_svg(ctx: SubmissionContext) -> dict[str, str]:
    """Generate crisp vector SVG charts directly from epm_real artifacts."""
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Plus Jakarta Sans", "Segoe UI", "DejaVu Sans"],
            "axes.edgecolor": "#CBD5E1",
            "axes.linewidth": 0.8,
            "xtick.color": "#334155",
            "ytick.color": "#334155",
            "text.color": "#0F172A",
        }
    )

    df = ctx.households_df

    # 1. Personal 24h peak hour distribution vs SIN peak window (18:00-22:00)
    hour_counts = {h: 0 for h in range(24)}
    for val in df["personal_peak_hour"].to_list():
        if val is not None:
            hour_counts[int(val)] += 1

    hours = list(range(24))
    counts = [hour_counts[h] for h in hours]
    colors = ["#006B2E" if h in (18, 19, 20, 21) else "#0EA5E9" for h in hours]

    fig1, ax1 = plt.subplots(figsize=(6.4, 2.85))
    ax1.axvspan(
        17.5, 21.5, color="#FEF3C7", alpha=0.85, zorder=0, label="Ventana punta SIN (18–22h)"
    )
    ax1.bar(hours, counts, color=colors, width=0.72, zorder=3, edgecolor="none")
    ax1.set_xticks(range(0, 24, 2))
    ax1.set_xticklabels([f"{h:02d}h" for h in range(0, 24, 2)], fontsize=8)
    ax1.set_yticks(range(0, max(counts) + 2, 2))
    ax1.tick_params(axis="y", labelsize=8)
    ax1.set_ylabel("N.º hogares", fontsize=8.5, fontweight="bold")
    ax1.set_title(
        "Hora pico personal 24h (H01–H22): 10/22 fuera de punta SIN",
        fontsize=9.5,
        fontweight="bold",
        loc="left",
        pad=8,
    )
    ax1.grid(axis="y", linestyle="--", alpha=0.35, zorder=1)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    for h, c in zip(hours, counts):
        if c > 0:
            ax1.text(h, c + 0.18, str(c), ha="center", va="bottom", fontsize=7.5, fontweight="bold")
    ax1.legend(frameon=False, fontsize=8, loc="upper left")
    charts = {"peak_24h": _fig_to_clean_svg(fig1)}

    # 2. ICE vs Tariff Risk scatter colored by CREG 101 120 band
    band_styles = {
        "recargo_gt_110": ("#DC2626", "Recargo CREG >110 % (6)"),
        "neutral_90_110": ("#006B2E", "Banda neutral 90–110 % (14)"),
        "credito_lt_90": ("#0D9488", "Crédito <90 % (1)"),
        "baja_ocupacion": ("#64748B", "Baja ocupación (1)"),
    }
    fig2, ax2 = plt.subplots(figsize=(5.6, 3.2))
    ax2.axvline(60, color="#94A3B8", linestyle="--", linewidth=0.9, zorder=1)
    ax2.axhline(55, color="#DC2626", linestyle=":", linewidth=1.0, zorder=1)
    for band, (color, label) in band_styles.items():
        sub = df.filter(pl.col("creg_band") == band)
        if sub.is_empty():
            continue
        xs = sub["ice_score"].to_list()
        ys = sub["tariff_risk_score"].to_list()
        ax2.scatter(
            xs,
            ys,
            c=color,
            s=62,
            alpha=0.9,
            edgecolors="#FFFFFF",
            linewidths=0.8,
            label=label,
            zorder=3,
        )
        for row in sub.iter_rows(named=True):
            if row["household_id"] in {"H16", "H02", "H06", "H15", "H14", "H11", "H07", "H19"}:
                ax2.annotate(
                    row["household_id"],
                    (row["ice_score"], row["tariff_risk_score"]),
                    textcoords="offset points",
                    xytext=(5, 4),
                    fontsize=7.5,
                    fontweight="bold",
                    color="#0F172A",
                )
    ax2.set_xlim(34, 78)
    ax2.set_ylim(10, 82)
    ax2.set_xlabel("Índice ICE (0–100 · eficiencia por pares)", fontsize=8.5, fontweight="bold")
    ax2.set_ylabel("Riesgo tarifario (0–100 · eje separado)", fontsize=8.5, fontweight="bold")
    ax2.set_title(
        "Separación estricta de ejes: Eficiencia vs. Mora",
        fontsize=9.5,
        fontweight="bold",
        loc="left",
        pad=28,
    )
    ax2.grid(True, linestyle="--", alpha=0.3, zorder=0)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(
        frameon=False,
        fontsize=7.1,
        ncol=2,
        loc="lower left",
        bbox_to_anchor=(-0.02, 1.01),
    )
    charts["ice_vs_risk"] = _fig_to_clean_svg(fig2)

    # 3. El Nino scenarios with 90% CI error bars
    labels = [r["escenario"] for r in ctx.el_nino_rows]
    mw_vals = [float(r["cohorte_mw_evitados_punta"]) for r in ctx.el_nino_rows]
    mw_lo = [v - float(r["cohorte_mw_ci90_inf"]) for v, r in zip(mw_vals, ctx.el_nino_rows)]
    mw_hi = [float(r["cohorte_mw_ci90_sup"]) - v for v, r in zip(mw_vals, ctx.el_nino_rows)]
    bar_colors = ["#64748B", "#006B2E", "#16A34A"]

    fig3, ax3 = plt.subplots(figsize=(5.5, 2.7))
    y_pos = list(range(len(labels)))
    ax3.barh(
        y_pos,
        mw_vals,
        xerr=[mw_lo, mw_hi],
        color=bar_colors,
        height=0.52,
        capsize=4,
        error_kw={"elinewidth": 1.3, "ecolor": "#0F172A"},
        zorder=3,
    )
    ax3.set_yticks(y_pos)
    ax3.set_yticklabels(labels, fontsize=8.5, fontweight="bold")
    ax3.invert_yaxis()
    ax3.set_xlabel(
        "MW evitados en punta SIN (cohorte 250.000 hogares, IC 90 %)",
        fontsize=8.2,
        fontweight="bold",
    )
    ax3.set_title(
        "Potencial de alivio en punta e impacto hídrico",
        fontsize=9.5,
        fontweight="bold",
        loc="left",
        pad=8,
    )
    ax3.set_xlim(0, max(mw_vals) * 1.36)
    ax3.grid(axis="x", linestyle="--", alpha=0.35, zorder=0)
    ax3.spines["top"].set_visible(False)
    ax3.spines["right"].set_visible(False)
    for idx, (val, row) in enumerate(zip(mw_vals, ctx.el_nino_rows)):
        agua = float(row["agua_preservada_m3_guatape"])
        ax3.text(
            val + mw_hi[idx] + 0.25,
            idx,
            f"{fmt_num(val, 2)} MW  ·  {fmt_num(agua, 0)} m³",
            va="center",
            fontsize=7.8,
            fontweight="bold",
            color="#0F172A",
        )
    charts["el_nino_ci"] = _fig_to_clean_svg(fig3)

    # 4. Supervised delinquency model benchmark (OOF GroupKFold)
    bench = ctx.audit_metrics["payment_model"]["model_benchmark"]
    m_labels = [
        "LogisticRegression\n(L2 monotónica · ganadora)",
        "HistGradientBoosting\n(monotónico)",
    ]
    roc_vals = [float(b["roc_auc"]) for b in bench]
    pr_vals = [float(b["pr_auc"]) for b in bench]
    brier_vals = [float(b["brier_score"]) for b in bench]

    x = [0, 1]
    width = 0.24
    fig4, ax4 = plt.subplots(figsize=(5.3, 2.7))
    b1 = ax4.bar(
        [i - width for i in x], roc_vals, width=width, color="#006B2E", label="ROC-AUC (↑)"
    )
    b2 = ax4.bar(x, pr_vals, width=width, color="#64DC00", label="PR-AUC (↑)")
    b3 = ax4.bar(
        [i + width for i in x], brier_vals, width=width, color="#94A3B8", label="Brier Score (↓)"
    )
    ax4.set_xticks(x)
    ax4.set_xticklabels(m_labels, fontsize=8, fontweight="bold")
    ax4.set_ylim(0, 0.86)
    ax4.set_title(
        "Benchmark OOF GroupKFold (5 folds sin fuga)",
        fontsize=9.5,
        fontweight="bold",
        loc="left",
        pad=8,
    )
    ax4.grid(axis="y", linestyle="--", alpha=0.35)
    ax4.spines["top"].set_visible(False)
    ax4.spines["right"].set_visible(False)
    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax4.text(
                bar.get_x() + bar.get_width() / 2,
                h + 0.015,
                f"{h:.3f}".replace(".", ","),
                ha="center",
                va="bottom",
                fontsize=7.2,
                fontweight="bold",
            )
    ax4.legend(frameon=False, fontsize=7.6, ncol=3, loc="upper right")
    charts["model_benchmark"] = _fig_to_clean_svg(fig4)

    return charts


def _is_port_open(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def _wait_http_ok(url: str, timeout_s: float = 45.0) -> None:
    deadline = time.time() + timeout_s
    last_err: Exception | None = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=8.0) as resp:
                if resp.status < 500:
                    return
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        time.sleep(0.6)
    raise TimeoutError(f"Service did not respond at {url}: {last_err}")


def _launch_chrome_browser(playwright_ctx: Any) -> Any:
    try:
        return playwright_ctx.chromium.launch(channel="chrome", headless=True)
    except Exception:  # noqa: BLE001
        return playwright_ctx.chromium.launch(channel="msedge", headless=True)


def capture_live_app_assets(
    assets_dir: Path,
    fichas_dir: Path,
    *,
    capture_app: bool = True,
) -> dict[str, str]:
    """Capture live UI screenshots and @media print household PDFs in epm_real mode."""
    screenshots_dir = assets_dir / "screenshots"
    screenshots_dir.mkdir(parents=True, exist_ok=True)
    fichas_dir.mkdir(parents=True, exist_ok=True)

    if not capture_app:
        return {}

    from playwright.sync_api import sync_playwright

    procs: list[subprocess.Popen[str]] = []
    api_base = "http://127.0.0.1:8000"
    web_base = "http://127.0.0.1:5173"

    try:
        if not _is_port_open("127.0.0.1", 8000):
            env = os.environ.copy()
            env["DATASET_MODE"] = "epm_real"
            procs.append(
                subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "apps.api.main:app",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        "8000",
                    ],
                    cwd=REPO_ROOT,
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    text=True,
                )
            )
        _wait_http_ok(f"{api_base}/health", timeout_s=30.0)
        with urllib.request.urlopen(f"{api_base}/api/diagnostics/data-status", timeout=3.0) as resp:
            status_data = json.loads(resp.read().decode("utf-8"))
        if status_data.get("dataset_mode") != "epm_real":
            raise RuntimeError(
                f"API on :8000 is running in mode {status_data.get('dataset_mode')!r}, "
                "expected 'epm_real'."
            )

        if not _is_port_open("127.0.0.1", 5173):
            pnpm_cmd = "pnpm.cmd" if os.name == "nt" else "pnpm"
            procs.append(
                subprocess.Popen(
                    [
                        pnpm_cmd,
                        "--dir",
                        str(WEB_DIR),
                        "exec",
                        "react-router",
                        "dev",
                        "--port",
                        "5173",
                        "--host",
                        "127.0.0.1",
                    ],
                    cwd=REPO_ROOT,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    text=True,
                )
            )
        _wait_http_ok(f"{web_base}/epm", timeout_s=90.0)

        shots: dict[str, str] = {}
        with sync_playwright() as p:
            browser = _launch_chrome_browser(p)
            context = browser.new_context(
                viewport={"width": 1440, "height": 900},
                device_scale_factor=2,
            )
            page = context.new_page()

            def goto_settled(route: str, wait_text: str | None = None) -> None:
                page.goto(f"{web_base}{route}", wait_until="networkidle")
                skip_btn = page.get_by_role("button", name=re.compile("Saltar", re.IGNORECASE))
                if skip_btn.count() > 0 and skip_btn.first.is_visible():
                    skip_btn.first.click()
                    page.wait_for_timeout(500)
                if wait_text:
                    page.get_by_text(wait_text).first.wait_for(timeout=15000)
                page.evaluate("() => document.fonts.ready")
                page.wait_for_timeout(850)

            # 1. /epm executive overview
            goto_settled("/epm", "Resumen Ejecutivo")
            p_overview = screenshots_dir / "epm_overview.png"
            page.screenshot(path=str(p_overview), full_page=False)
            shots["epm_overview"] = base64.b64encode(p_overview.read_bytes()).decode("ascii")

            # 2. /epm/el-nino
            goto_settled("/epm/el-nino", "Simulador El Niño")
            p_nino = screenshots_dir / "epm_el_nino.png"
            page.screenshot(path=str(p_nino), full_page=False)
            shots["epm_el_nino"] = base64.b64encode(p_nino.read_bytes()).decode("ascii")

            # 3. /epm/clientes + Campaign Studio modal
            goto_settled("/epm/clientes", "Cartera Prioritaria")
            btn = page.get_by_role("button", name=re.compile("Campaña", re.IGNORECASE)).first
            btn.click()
            page.wait_for_timeout(900)
            p_camp = screenshots_dir / "epm_clientes_campaign.png"
            page.screenshot(path=str(p_camp), full_page=False)
            shots["epm_clientes_campaign"] = base64.b64encode(p_camp.read_bytes()).decode("ascii")

            # 4. /hogar/H16 (screen shot + @media print A4 PDF)
            goto_settled("/hogar/H16", "H16")
            p_h16 = screenshots_dir / "hogar_h16.png"
            page.screenshot(path=str(p_h16), full_page=False)
            shots["hogar_h16"] = base64.b64encode(p_h16.read_bytes()).decode("ascii")

            page.emulate_media(media="print")
            page.wait_for_timeout(400)
            page.pdf(
                path=str(fichas_dir / "Ficha_Hogar_H16_RiesgoAlto_CREG.pdf"),
                format="A4",
                print_background=True,
                prefer_css_page_size=True,
            )
            page.emulate_media(media="screen")

            # 5. /hogar/H14 (@media print A4 PDF)
            goto_settled("/hogar/H14", "H14")
            page.emulate_media(media="print")
            page.wait_for_timeout(400)
            page.pdf(
                path=str(fichas_dir / "Ficha_Hogar_H14_Eficiente_Estable.pdf"),
                format="A4",
                print_background=True,
                prefer_css_page_size=True,
            )
            page.emulate_media(media="screen")

            # 6. /epm/auditoria
            goto_settled("/epm/auditoria", "Auditoría Metodológica")
            p_aud = screenshots_dir / "epm_auditoria.png"
            page.screenshot(path=str(p_aud), full_page=False)
            shots["epm_auditoria"] = base64.b64encode(p_aud.read_bytes()).decode("ascii")

            browser.close()
        return shots
    finally:
        for proc in procs:
            proc.terminate()
        for proc in procs:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def _shared_css(*, is_slides: bool) -> str:
    page_rule = (
        "@page { size: 338.67mm 190.5mm; margin: 0; }"
        if is_slides
        else "@page { size: A4; margin: 16mm 14mm 16mm 14mm; }"
    )
    return f"""
    {page_rule}
    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      font-family: 'Plus Jakarta Sans', 'Segoe UI', sans-serif;
      color: #0F172A;
      background: #FFFFFF;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }}
    :root {{
      --epm-forest: #006B2E;
      --epm-deep: #0A3622;
      --epm-lime: #64DC00;
      --epm-tint: #EFF8F2;
      --surface: #F7F9F8;
      --border: #DCE6E0;
      --muted: #475569;
    }}
    .epm-logo-pill {{
      display: inline-flex;
      align-items: center;
      background: #FFFFFF;
      padding: 5px 11px;
      border-radius: 9px;
      border: 1px solid rgba(0, 107, 46, 0.16);
    }}
    .epm-logo-svg {{
      height: 24px;
      width: auto;
      display: block;
    }}
    .badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 9.5px;
      font-weight: 700;
      letter-spacing: 0.02em;
    }}
    .badge-green {{ background: #DCFCE7; color: #166534; border: 1px solid #BBF7D0; }}
    .badge-red {{ background: #FEE2E2; color: #991B1B; border: 1px solid #FECACA; }}
    .badge-amber {{ background: #FEF3C7; color: #92400E; border: 1px solid #FDE68A; }}
    .badge-slate {{ background: #F1F5F9; color: #334155; border: 1px solid #CBD5E1; }}
    .badge-lime {{ background: rgba(100, 220, 0, 0.22); color: #DCFCE7; border: 1px solid rgba(100, 220, 0, 0.55); }}
    .browser-frame {{
      border: 1px solid #CBD5E1;
      border-radius: 10px;
      overflow: hidden;
      background: #FFFFFF;
      box-shadow: 0 8px 22px rgba(15, 23, 42, 0.08);
    }}
    .browser-bar {{
      height: 20px;
      background: #F1F5F9;
      border-bottom: 1px solid #E2E8F0;
      display: flex;
      align-items: center;
      padding: 0 10px;
      gap: 5px;
      font-size: 9px;
      color: #64748B;
      font-weight: 600;
    }}
    .dot {{ width: 6px; height: 6px; border-radius: 50%; display: inline-block; }}
    .browser-frame img {{ width: 100%; height: auto; display: block; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ text-align: left; vertical-align: middle; }}
    """


def _render_slide_header(ctx: SubmissionContext, tag: str, title: str, slide_num: int) -> str:
    return f"""
    <div class="slide-header">
      <div>
        <span class="slide-tag">{esc(tag)}</span>
        <h2 class="slide-title">{esc(title)}</h2>
      </div>
      <div class="slide-brand-right">
        <span class="epm-logo-pill">{ctx.epm_logo_svg}</span>
        <span class="slide-counter">{slide_num:02d} / 12</span>
      </div>
    </div>
    """


def _render_slide_footer(
    note: str = "EnergiQ · Datos reales epm_real (22 hogares, 543 días AMI)",
) -> str:
    return f"""
    <div class="slide-footer">
      <span>{esc(note)}</span>
      <span>{esc(AUTHORS_DISPLAY)} · {esc(INSTITUTION_DISPLAY)}</span>
    </div>
    """


def _screenshot_box(ctx: SubmissionContext, key: str, url_label: str, max_h_mm: int = 108) -> str:
    b64 = ctx.screenshots_b64.get(key)
    if not b64:
        return (
            f'<div class="card" style="padding:18px;text-align:center;color:#64748B;">'
            f"Vista en vivo: {esc(url_label)}</div>"
        )
    return f"""
    <div class="browser-frame">
      <div class="browser-bar">
        <span class="dot" style="background:#EF4444"></span>
        <span class="dot" style="background:#F59E0B"></span>
        <span class="dot" style="background:#22C55E"></span>
        <span style="margin-left:6px;">{esc(url_label)}</span>
      </div>
      <img src="data:image/png;base64,{b64}" style="max-height:{max_h_mm}mm;object-fit:cover;object-position:top;" />
    </div>
    """


def build_doc1_html(ctx: SubmissionContext) -> str:
    """Slot 1: 12-slide 16:9 Executive-Technical Deck (BalancIA-inspired, upgraded with real data & UI)."""
    am = ctx.audit_metrics
    pm = am["payment_model"]
    base_row = next(r for r in ctx.el_nino_rows if r["escenario"] == "Base")
    outside_sin = sum(
        1 for h in ctx.households_df["personal_peak_hour"].to_list() if h not in (18, 19, 20, 21)
    )
    creg_gt110 = sum(1 for b in ctx.households_df["creg_band"].to_list() if b == "recargo_gt_110")
    high_risk = sum(1 for r in ctx.households_df["tariff_risk_level"].to_list() if r == "alto")
    total_kwh_opt = sum(ctx.households_df["potential_saving_kwh"].to_list())
    total_cop_opt = sum(ctx.households_df["potential_saving_cop"].to_list())

    # Split 22 households into two 11-row compact tables for Slide 9
    top_offers_by_hh: dict[str, str] = {}
    for row in ctx.recs_df.iter_rows(named=True):
        hid = str(row["household_id"])
        if hid not in top_offers_by_hh:
            top_offers_by_hh[hid] = str(row["title"])

    def hh_table_rows(sub_df: pl.DataFrame) -> str:
        out: list[str] = []
        for r in sub_df.iter_rows(named=True):
            hid = r["household_id"]
            band = r["creg_band"]
            band_lbl = {
                "recargo_gt_110": '<span class="badge badge-red">&gt;110 %</span>',
                "neutral_90_110": '<span class="badge badge-slate">90–110 %</span>',
                "credito_lt_90": '<span class="badge badge-green">&lt;90 %</span>',
                "baja_ocupacion": '<span class="badge badge-slate">Baja ocup.</span>',
            }.get(band, esc(band))
            risk = r["tariff_risk_level"]
            risk_cls = {"alto": "badge-red", "medio": "badge-amber", "bajo": "badge-green"}.get(
                risk, "badge-slate"
            )
            offer = top_offers_by_hh.get(hid, "—")
            if len(offer) > 22:
                offer = offer[:21] + "…"
            out.append(
                f"<tr>"
                f"<td><strong>{esc(hid)}</strong></td>"
                f"<td>{fmt_num(r['ice_score'], 1)}</td>"
                f"<td>{esc(r['segment_label'])}</td>"
                f"<td>{int(r['personal_peak_hour']):02d}:00</td>"
                f"<td>{band_lbl}</td>"
                f"<td><span class='badge {risk_cls}'>{esc(risk.title())}</span></td>"
                f"<td>{esc(offer)}</td>"
                f"</tr>"
            )
        return "\n".join(out)

    hh_left = hh_table_rows(ctx.households_df.slice(0, 11))
    hh_right = hh_table_rows(ctx.households_df.slice(11, 11))

    el_nino_table_rows = "\n".join(
        f"<tr>"
        f"<td><strong>{esc(r['escenario'])}</strong></td>"
        f"<td>{int(float(r['tasa_adopcion']) * 100)} % / {int(float(r['desplazamiento_punta']) * 100)} % / +{int(float(r['alza_tarifaria']) * 100)} %</td>"
        f"<td><strong>{fmt_num(float(r['cohorte_mw_evitados_punta']), 3)} MW</strong> "
        f"<span class='muted'>[{fmt_num(float(r['cohorte_mw_ci90_inf']), 2)}–{fmt_num(float(r['cohorte_mw_ci90_sup']), 2)}]</span></td>"
        f"<td>{fmt_num(float(r['cohorte_gwh_ahorrados']), 3)} GWh</td>"
        f"<td>{fmt_cop(float(r['cohorte_cop_ahorrados']))}</td>"
        f"<td>{fmt_cop(float(r['cohorte_recargo_creg_evitado_cop']))}</td>"
        f"<td>{fmt_num(float(r['agua_preservada_m3_guatape']), 0)} m³ ({fmt_num(float(r['piscinas_olimpicas_equiv']), 1)} pisc.)</td>"
        f"<td>{fmt_num(float(r['co2_evitado_ton_margen_upme']), 1)} t</td>"
        f"<td>{fmt_num(float(r['hogares_protegidos_mora']), 0)}</td>"
        f"</tr>"
        for r in ctx.el_nino_rows
    )

    pillar_rows = "\n".join(
        f"<tr>"
        f"<td><strong>{esc(row['pillar'])}</strong></td>"
        f"<td>{esc(row['finding'])}</td>"
        f"<td>{esc(row['decision'])}</td>"
        f"<td><span class='badge badge-green'>{esc(row['energy_impact'])}</span></td>"
        f"<td><strong>{esc(row['money_impact_cop'])}</strong></td>"
        f"</tr>"
        for row in am["pillar_impact_matrix"]
    )

    arch_svg = """
    <svg viewBox="0 0 980 210" style="width:100%;height:auto;display:block;" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <marker id="arr" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
          <path d="M0,1 L7,4 L0,7 Z" fill="#006B2E"/>
        </marker>
      </defs>
      <rect x="8" y="25" width="170" height="150" rx="12" fill="#FFFFFF" stroke="#006B2E" stroke-width="1.8"/>
      <text x="93" y="54" text-anchor="middle" font-size="13" font-weight="800" fill="#0A3622">1. Datos Locales</text>
      <text x="93" y="76" text-anchor="middle" font-size="11" fill="#475569">data/raw/epm/ (Sec. 13)</text>
      <text x="93" y="98" text-anchor="middle" font-size="10.5" fill="#334155">249.450 filas AMI</text>
      <text x="93" y="116" text-anchor="middle" font-size="10.5" fill="#334155">345 → 321 facturas</text>
      <text x="93" y="134" text-anchor="middle" font-size="10.5" fill="#334155">Mora abierta &amp; clientes</text>
      <rect x="28" y="148" width="130" height="18" rx="9" fill="#FEE2E2"/>
      <text x="93" y="160" text-anchor="middle" font-size="9.5" font-weight="700" fill="#991B1B">Gitignored &amp; 0 nube</text>

      <line x1="180" y1="100" x2="212" y2="100" stroke="#006B2E" stroke-width="2.2" marker-end="url(#arr)"/>

      <rect x="216" y="25" width="220" height="150" rx="12" fill="#EFF8F2" stroke="#006B2E" stroke-width="1.8"/>
      <text x="326" y="54" text-anchor="middle" font-size="13" font-weight="800" fill="#0A3622">2. Motor Polars + ML</text>
      <text x="326" y="76" text-anchor="middle" font-size="11" fill="#006B2E" font-weight="700">src/energiq/ (1 solo pase)</text>
      <text x="326" y="98" text-anchor="middle" font-size="10.5" fill="#334155">• Conciliación 0,995 &amp; MAD</text>
      <text x="326" y="116" text-anchor="middle" font-size="10.5" fill="#334155">• ICE 0–100 + K-Means 6D</text>
      <text x="326" y="134" text-anchor="middle" font-size="10.5" fill="#334155">• Mora OOF GroupKFold</text>
      <text x="326" y="152" text-anchor="middle" font-size="10.5" fill="#334155">• NILM 2 capas &amp; El Niño IC90</text>

      <line x1="438" y1="100" x2="470" y2="100" stroke="#006B2E" stroke-width="2.2" marker-end="url(#arr)"/>

      <rect x="474" y="25" width="160" height="150" rx="12" fill="#FFFFFF" stroke="#006B2E" stroke-width="1.8"/>
      <text x="554" y="54" text-anchor="middle" font-size="13" font-weight="800" fill="#0A3622">3. Artefactos</text>
      <text x="554" y="76" text-anchor="middle" font-size="11" fill="#475569">data/processed/</text>
      <text x="554" y="98" text-anchor="middle" font-size="10.5" fill="#334155">Parquet atómicos</text>
      <text x="554" y="116" text-anchor="middle" font-size="10.5" fill="#334155">payment_model.json</text>
      <text x="554" y="134" text-anchor="middle" font-size="10.5" fill="#334155">audit_metrics.json</text>
      <text x="554" y="152" text-anchor="middle" font-size="10.5" fill="#334155">CSVs &amp; Notebook 9f</text>

      <line x1="636" y1="100" x2="668" y2="100" stroke="#006B2E" stroke-width="2.2" marker-end="url(#arr)"/>

      <rect x="672" y="25" width="140" height="150" rx="12" fill="#FFFFFF" stroke="#006B2E" stroke-width="1.8"/>
      <text x="742" y="54" text-anchor="middle" font-size="13" font-weight="800" fill="#0A3622">4. FastAPI</text>
      <text x="742" y="76" text-anchor="middle" font-size="11" fill="#475569">apps/api/</text>
      <text x="742" y="98" text-anchor="middle" font-size="10.5" fill="#334155">Caché mtime</text>
      <text x="742" y="116" text-anchor="middle" font-size="10.5" fill="#334155">Guardia 403</text>
      <text x="742" y="134" text-anchor="middle" font-size="10.5" fill="#334155">OpenAPI tipado</text>
      <text x="742" y="152" text-anchor="middle" font-size="10.5" fill="#334155">Explicador local</text>

      <line x1="814" y1="100" x2="844" y2="100" stroke="#006B2E" stroke-width="2.2" marker-end="url(#arr)"/>

      <rect x="848" y="25" width="124" height="150" rx="12" fill="#0A3622"/>
      <text x="910" y="54" text-anchor="middle" font-size="13" font-weight="800" fill="#FFFFFF">5. SPA + PDF</text>
      <text x="910" y="76" text-anchor="middle" font-size="11" fill="#64DC00" font-weight="700">React Router 8</text>
      <text x="910" y="98" text-anchor="middle" font-size="10.5" fill="#E2E8F0">Modo EPM</text>
      <text x="910" y="116" text-anchor="middle" font-size="10.5" fill="#E2E8F0">Modo Hogar</text>
      <text x="910" y="134" text-anchor="middle" font-size="10.5" fill="#E2E8F0">Campaña App</text>
      <text x="910" y="152" text-anchor="middle" font-size="10.5" fill="#E2E8F0">Offline 100 %</text>
    </svg>
    """

    fase2_svg = """
    <svg viewBox="0 0 600 185" style="width:100%;height:auto;display:block;" xmlns="http://www.w3.org/2000/svg">
      <defs>
        <marker id="arr2" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto">
          <path d="M0,1 L6,3.5 L0,6 Z" fill="#006B2E"/>
        </marker>
      </defs>
      <rect x="8" y="18" width="145" height="58" rx="10" fill="#EFF8F2" stroke="#006B2E" stroke-width="1.5"/>
      <text x="80" y="42" text-anchor="middle" font-size="11" font-weight="800" fill="#0A3622">Gestor EPM</text>
      <text x="80" y="58" text-anchor="middle" font-size="9.5" fill="#475569">Consultas de cartera</text>

      <rect x="8" y="102" width="145" height="58" rx="10" fill="#EFF8F2" stroke="#006B2E" stroke-width="1.5"/>
      <text x="80" y="126" text-anchor="middle" font-size="11" font-weight="800" fill="#0A3622">Cliente Hogar</text>
      <text x="80" y="142" text-anchor="middle" font-size="9.5" fill="#475569">App EPM / canales oficiales</text>

      <line x1="155" y1="47" x2="195" y2="82" stroke="#006B2E" stroke-width="1.8" marker-end="url(#arr2)"/>
      <line x1="155" y1="131" x2="195" y2="98" stroke="#006B2E" stroke-width="1.8" marker-end="url(#arr2)"/>

      <rect x="198" y="34" width="175" height="114" rx="12" fill="#0A3622"/>
      <text x="285" y="62" text-anchor="middle" font-size="11.5" font-weight="800" fill="#64DC00">SLM On-Premise</text>
      <text x="285" y="80" text-anchor="middle" font-size="10" fill="#FFFFFF">7B–8B en VPC EPM</text>
      <text x="285" y="99" text-anchor="middle" font-size="9.5" fill="#CBD5E1">• Tool-calling JSON</text>
      <text x="285" y="114" text-anchor="middle" font-size="9.5" fill="#CBD5E1">• Cero cálculo libre</text>
      <text x="285" y="129" text-anchor="middle" font-size="9.5" fill="#CBD5E1">• Cero salida a internet</text>

      <line x1="375" y1="90" x2="412" y2="90" stroke="#006B2E" stroke-width="2" marker-end="url(#arr2)"/>

      <rect x="415" y="22" width="175" height="136" rx="12" fill="#FFFFFF" stroke="#006B2E" stroke-width="1.6"/>
      <text x="502" y="45" text-anchor="middle" font-size="11" font-weight="800" fill="#0A3622">FastAPI OpenAPI</text>
      <text x="502" y="65" text-anchor="middle" font-size="9.5" fill="#334155">1. query_portfolio</text>
      <text x="502" y="80" text-anchor="middle" font-size="9.5" fill="#334155">2. inspect_household</text>
      <text x="502" y="95" text-anchor="middle" font-size="9.5" fill="#334155">3. simulate_household_plan</text>
      <text x="502" y="110" text-anchor="middle" font-size="9.5" fill="#334155">4. simulate_el_nino</text>
      <text x="502" y="125" text-anchor="middle" font-size="9.5" fill="#334155">5. build_app_campaign</text>
      <text x="502" y="140" text-anchor="middle" font-size="9.5" fill="#334155">6. export_campaign_csv</text>
    </svg>
    """

    sources_cards = "\n".join(
        f'<div class="src-chip"><strong>{esc(ref["entity"])} ({esc(ref["year"])})</strong>'
        f"<span>{esc(ref['document'])}</span></div>"
        for ref in am["external_references"]
    )

    css = (
        _shared_css(is_slides=True)
        + """
    .slide {
      width: 338.67mm;
      height: 190.5mm;
      padding: 11mm 14mm 10mm 14mm;
      position: relative;
      overflow: hidden;
      background: var(--surface);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      break-after: page;
    }
    .slide:last-child { break-after: auto; }
    .slide-dark {
      background: linear-gradient(135deg, #062516 0%, #0A3622 52%, #006B2E 100%);
      color: #FFFFFF;
    }
    .slide-header {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      border-bottom: 1.5px solid #D5E2DA;
      padding-bottom: 6px;
      margin-bottom: 8px;
    }
    .slide-tag {
      display: inline-block;
      font-size: 9.5px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: #006B2E;
      margin-bottom: 2px;
    }
    .slide-title {
      margin: 0;
      font-size: 20px;
      font-weight: 800;
      letter-spacing: -0.02em;
      color: #0A3622;
    }
    .slide-brand-right {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .slide-counter {
      font-size: 11px;
      font-weight: 800;
      color: #006B2E;
      background: #E4F3EA;
      padding: 4px 10px;
      border-radius: 999px;
    }
    .slide-body {
      flex: 1;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 9px;
      min-height: 0;
    }
    .slide-footer {
      display: flex;
      justify-content: space-between;
      font-size: 9.5px;
      color: #64748B;
      border-top: 1px solid #E2E8F0;
      padding-top: 5px;
      margin-top: 6px;
      font-weight: 500;
    }
    .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; align-items: stretch; }
    .grid-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
    .grid-4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
    .grid-12-7 { display: grid; grid-template-columns: 1.15fr 1fr; gap: 12px; align-items: start; }
    .grid-7-12 { display: grid; grid-template-columns: 0.92fr 1.18fr; gap: 12px; align-items: start; }
    .card {
      background: #FFFFFF;
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 11px 13px;
    }
    .card-tint {
      background: #EFF8F2;
      border: 1px solid #C6E3D0;
      border-radius: 12px;
      padding: 11px 13px;
    }
    .card h3 {
      margin: 0 0 6px 0;
      font-size: 13px;
      font-weight: 800;
      color: #0A3622;
    }
    .card p, .card li { font-size: 11px; line-height: 1.45; color: #334155; margin: 0 0 5px 0; }
    .card ul { margin: 0; padding-left: 16px; }
    .kpi-num { font-size: 24px; font-weight: 800; color: #006B2E; letter-spacing: -0.02em; line-height: 1.1; }
    .kpi-lbl { font-size: 10px; font-weight: 700; color: #475569; margin-top: 3px; }
    .eq-box {
      background: #0A3622;
      color: #ECFDF5;
      border-radius: 9px;
      padding: 8px 12px;
      font-family: 'Cambria Math', 'Consolas', monospace;
      font-size: 11px;
      border-left: 4px solid #64DC00;
    }
    .tbl th {
      background: #006B2E;
      color: #FFFFFF;
      font-size: 10px;
      font-weight: 700;
      padding: 6px 8px;
      border-bottom: 1px solid #0A3622;
    }
    .tbl td {
      font-size: 10px;
      padding: 5px 8px;
      border-bottom: 1px solid #E2E8F0;
      color: #1E293B;
    }
    .tbl tr:nth-child(even) td { background: #F8FBF9; }
    .tbl-compact th { font-size: 9px; padding: 4px 5px; }
    .tbl-compact td { font-size: 8.8px; padding: 3.6px 5px; }
    .muted { color: #64748B; font-size: 9.5px; }
    .src-grid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 7px; }
    .src-chip {
      background: rgba(255,255,255,0.1);
      border: 1px solid rgba(255,255,255,0.22);
      border-radius: 8px;
      padding: 6px 8px;
      font-size: 8.8px;
      line-height: 1.3;
    }
    .src-chip strong { display: block; color: #64DC00; margin-bottom: 2px; font-size: 9px; }
    .src-chip span { color: #E2E8F0; }
    """
    )

    html_doc = f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<title>EnergiQ — Presentación Ejecutiva y Técnica (EPM 2026)</title>
<style>
{ctx.font_css}
{css}
</style>
</head>
<body>

<!-- SLIDE 1: PORTADA -->
<section class="slide slide-dark">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <span class="epm-logo-pill">{ctx.epm_logo_svg}</span>
    <span class="badge badge-lime" style="font-size:11px;padding:5px 14px;">{esc(HACKATHON_TITLE)} · Analítica del Comportamiento Energético</span>
  </div>

  <div style="my:auto;">
    <div style="font-size:12px;font-weight:800;letter-spacing:0.12em;text-transform:uppercase;color:#64DC00;margin-bottom:8px;">
      DEL MEDIDOR AMI A LA DECISIÓN COMERCIAL E HÍDRICA
    </div>
    <h1 style="margin:0;font-size:48px;font-weight:800;letter-spacing:-0.03em;line-height:1.05;">
      EnergiQ
    </h1>
    <p style="margin:10px 0 18px 0;font-size:18px;font-weight:500;color:#DCFCE7;max-width:78%;">
      Plataforma local reproducible que convierte telemetría AMI horaria y facturación residencial en perfilamiento 24h, gestión separada de mora, ofertas EPM cuantificadas y simulación de alivio ante El Niño.
    </p>
    <div class="grid-4">
      <div style="background:rgba(255,255,255,0.1);border:1px solid rgba(100,220,0,0.4);border-radius:12px;padding:12px 14px;">
        <div style="font-size:26px;font-weight:800;color:#64DC00;">0,995</div>
        <div style="font-size:11px;color:#ECFDF5;font-weight:600;">Mediana kWh Factura / AMI (321 ciclos reales)</div>
      </div>
      <div style="background:rgba(255,255,255,0.1);border:1px solid rgba(255,255,255,0.22);border-radius:12px;padding:12px 14px;">
        <div style="font-size:26px;font-weight:800;color:#FFFFFF;">{fmt_num(float(base_row["cohorte_mw_evitados_punta"]), 2)} MW</div>
        <div style="font-size:11px;color:#ECFDF5;font-weight:600;">Evitados en punta SIN (IC 90 % · escenario Base)</div>
      </div>
      <div style="background:rgba(255,255,255,0.1);border:1px solid rgba(255,255,255,0.22);border-radius:12px;padding:12px 14px;">
        <div style="font-size:26px;font-weight:800;color:#FFFFFF;">{fmt_num(float(base_row["agua_preservada_m3_guatape"]), 0)} m³</div>
        <div style="font-size:11px;color:#ECFDF5;font-weight:600;">Equivalencia Nare–Guatapé (~{fmt_num(float(base_row["piscinas_olimpicas_equiv"]), 0)} piscinas)</div>
      </div>
      <div style="background:rgba(255,255,255,0.1);border:1px solid rgba(255,255,255,0.22);border-radius:12px;padding:12px 14px;">
        <div style="font-size:26px;font-weight:800;color:#64DC00;">0 Bytes Crudos</div>
        <div style="font-size:11px;color:#ECFDF5;font-weight:600;">Privacidad Sec. 13 · Motor local + derivados en vivo</div>
      </div>
    </div>
    <div style="margin-top:12px;display:flex;gap:12px;flex-wrap:wrap;font-size:10px;color:#DCFCE7;">
      <span><strong style="color:#64DC00;">Pitch 3 min:</strong> <a href="{YOUTUBE_PITCH_URL}" style="color:#FFFFFF;text-decoration:none;">youtu.be/vI7FTlnk6cM</a></span>
      <span>·</span>
      <span><strong style="color:#64DC00;">Web en vivo:</strong> <a href="{LIVE_WEB_URL}" style="color:#FFFFFF;text-decoration:none;">energiq-epm.vercel.app</a></span>
      <span>·</span>
      <span><strong style="color:#64DC00;">API Swagger:</strong> <a href="{LIVE_API_DOCS_URL}" style="color:#FFFFFF;text-decoration:none;">energiq-api.onrender.com/docs</a></span>
      <span>·</span>
      <span><strong style="color:#64DC00;">GitHub:</strong> <a href="{REPO_URL}" style="color:#FFFFFF;text-decoration:none;">github.com/H3llz07/EnergiQ-EPM</a></span>
    </div>
  </div>

  <div style="display:flex;justify-content:space-between;align-items:flex-end;border-top:1px solid rgba(255,255,255,0.2);padding-top:10px;font-size:11.5px;">
    <div>
      <strong style="color:#FFFFFF;">Autores:</strong>
      <span style="color:#DCFCE7;">{esc(AUTHORS_DISPLAY)}</span>
    </div>
    <div style="text-align:right;color:#BBF7D0;font-weight:700;">
      {esc(INSTITUTION_DISPLAY)} · Medellín, Diciembre 2026
    </div>
  </div>
</section>

<!-- SLIDE 2: DIAGNÓSTICO REAL DEL PROBLEMA -->
<section class="slide">
  {_render_slide_header(ctx, "Diagnóstico empírico sobre datos reales EPM", "¿Qué revelaron los 22 hogares y 249.450 lecturas AMI?", 2)}
  <div class="slide-body">
    <div class="grid-3">
      <div class="card">
        <h3>1. Auditoría de facturación y regla híbrida</h3>
        <div class="kpi-num">345 → 321</div>
        <div class="kpi-lbl">Facturas retenidas · Mediana AMI 0,995</div>
        <p style="margin-top:6px;">Detectamos 27 filas <code>Cancelada</code>: 22 anuladas sin pago y 2 duplicadas se excluyen; <strong>3 pagadas sin reemplazo</strong> se conservan. Conciliación mensual: P25 0,923 – P75 1,065.</p>
      </div>
      <div class="card">
        <h3>2. Campañas nocturnas fallan casi a la mitad</h3>
        <div class="kpi-num">{outside_sin} / 22 hogares</div>
        <div class="kpi-lbl">Con hora pico personal fuera de 18:00–22:00</div>
        <p style="margin-top:6px;">El pico del SIN ocurre en periodos XM 19–22, pero el 45 % de los hogares tiene su pico en mañana, tarde o madrugada. Urge gestión por espectro 24h.</p>
      </div>
      <div class="card">
        <h3>3. Exposición CREG 101 120 y privacidad</h3>
        <div class="kpi-num">{creg_gt110} / 22 · {fmt_cop(total_cop_opt)}</div>
        <div class="kpi-lbl">Sobre meta &gt;110 % · Oportunidad mensual</div>
        <p style="margin-top:6px;">Faltan <code>estrato</code>, <code>ubicación</code> y <code>vivienda</code> por Sec. 13. EnergiQ no inventa columnas: opera en <strong>Portafolio global</strong> y prioriza VPP <code>$0</code> sin techo propio.</p>
      </div>
    </div>
    <div class="grid-12-7">
      <div class="card" style="padding:10px 12px;">
        {ctx.charts_svg["peak_24h"]}
      </div>
      <div class="card-tint">
        <h3>Hallazgo accionable de negocio para EPM</h3>
        <ul>
          <li><strong>Sin mezclar ejes:</strong> hogares eficientes pueden tener alta mora (y viceversa); el ICE no debe castigar tamaño familiar ni deudas.</li>
          <li><strong>Oportunidad inmediata:</strong> {fmt_num(total_kwh_opt, 1)} kWh/mes optimizables ({fmt_cop(total_cop_opt)}/mes) en apenas 22 hogares reales.</li>
          <li><strong>Meta CREG 101 120 / 126 / 142 (2026):</strong> 1 hogar en crédito (&lt;90 %), 14 neutrales, <strong>6 en riesgo de recargo +30 %</strong> (&gt;110 %) y 1 excluido por baja ocupación.</li>
          <li><strong>Cobertura temporal verificada:</strong> 543 días AMI (2025-04-04 a 2026-09-28) y corte efectivo de mora <code>2026-09-14</code>.</li>
        </ul>
      </div>
    </div>
  </div>
  {_render_slide_footer()}
</section>

<!-- SLIDE 3: ARQUITECTURA LOCAL REPRODUCIBLE -->
<section class="slide">
  {_render_slide_header(ctx, "Ingeniería y privacidad por diseño (Sec. 13)", "Arquitectura de un solo motor compartido y 100 % local", 3)}
  <div class="slide-body">
    <div class="card" style="padding:12px 14px;">
      {arch_svg}
    </div>
    <div class="grid-3">
      <div class="card">
        <h3>Cero duplicación (ADR-0002)</h3>
        <p>La API FastAPI, la CLI <code>energiq</code> y el Notebook de <strong>9 fases</strong> importan exactamente las mismas funciones puras en <code>src/energiq/</code>: paridad numérica del 100 %.</p>
      </div>
      <div class="card">
        <h3>Contratos estrictos OpenAPI → TS</h3>
        <p><code>scripts/export_openapi.py</code> genera <code>openapi.json</code> y <code>openapi-typescript</code> tipa el frontend React 19 + React Router v8 con verificación de deriva en CI.</p>
      </div>
      <div class="card">
        <h3>Blindaje Sec. 13 verificable</h3>
        <p>Cero datos crudos en Git/Docker/nube; explicador 100 % determinista; demo en vivo (Vercel + Render) solo con derivados anonimizados (~131 KB vía Secret File) y bloqueo <code>403 Forbidden</code> en <code>synthetic_demo</code>.</p>
      </div>
    </div>
  </div>
  {_render_slide_footer("Arquitectura validada con pytest, ruff, Vitest y Docker Compose multi-servicio")}
</section>

<!-- SLIDE 4: PILARES 1 Y 3 — ESPECTRO 24H, SEGMENTACIÓN E ICE -->
<section class="slide">
  {_render_slide_header(ctx, "Pilares 1 y 3 · Perfilamiento y desempeño", "ICE relativo a pares (0–100), invariante al tamaño y espectro 24h", 4)}
  <div class="slide-body">
    <div class="grid-7-12">
      <div style="display:flex;flex-direction:column;gap:8px;">
        <div class="card">
          <h3>Fórmula del Índice de Comportamiento Energético</h3>
          <div class="eq-box" style="margin:6px 0;">
            ICE = 0,35·CurvaPunta + 0,25·Estabilidad + 0,25·CargaBase + 0,15·Calidad
          </div>
          <ul>
            <li><strong>Normalización robusta P5–P95:</strong> mapeo suavizado a [2, 98]; hogares &lt;72 h reciben <code>null</code> (nunca 0 falso).</li>
            <li><strong>Invariante al tamaño del hogar:</strong> usa proporciones horarias, factor de carga y MAD estacional (correlación ICE vs. kWh/mes no significativa: ρ=0,354, p=0,106).</li>
            <li><strong>Sensibilidad auditada:</strong> Spearman ρ=<strong>0,894</strong> (pesos iguales) y <strong>0,791</strong> (entropía/varianza).</li>
          </ul>
        </div>
        <div class="card-tint">
          <h3>Segmentación K-Means 6D (active_k = 3)</h3>
          <ul>
            <li><strong>Eficiente estable:</strong> 14 hogares (Silhouette 0,242)</li>
            <li><strong>Carga base elevada:</strong> 5 hogares (Silhouette 0,274)</li>
            <li><strong>Pico nocturno marcado:</strong> 3 hogares (Silhouette 0,082)</li>
          </ul>
        </div>
      </div>
      <div>
        {_screenshot_box(ctx, "epm_overview", "https://energiq-epm.vercel.app/epm — Resumen Ejecutivo EPM (epm_real)", max_h_mm=124)}
      </div>
    </div>
  </div>
  {_render_slide_footer()}
</section>

<!-- SLIDE 5: PILAR 2 — SALUD DE PAGO SIN FUGA -->
<section class="slide">
  {_render_slide_header(ctx, "Pilar 2 · Eje separado de Salud de Pago y Riesgo Tarifario", "Modelado supervisado OOF GroupKFold libre de fuga temporal", 5)}
  <div class="slide-body">
    <div class="grid-2">
      <div class="card" style="padding:10px 12px;">
        {ctx.charts_svg["ice_vs_risk"]}
      </div>
      <div class="card" style="padding:10px 12px;">
        {ctx.charts_svg["model_benchmark"]}
      </div>
    </div>
    <div class="grid-4">
      <div class="card-tint">
        <div class="kpi-num">{fmt_num(pm["roc_auc"], 3)}</div>
        <div class="kpi-lbl">ROC-AUC OOF (5 folds por hogar)</div>
      </div>
      <div class="card-tint">
        <div class="kpi-num">{fmt_num(pm["pr_auc"], 3)}</div>
        <div class="kpi-lbl">PR-AUC OOF (tasa positiva 40,3 %)</div>
      </div>
      <div class="card-tint">
        <div class="kpi-num">{fmt_num(pm["brier_score"], 3)}</div>
        <div class="kpi-lbl">Brier Score calibrado (sigmoide)</div>
      </div>
      <div class="card-tint">
        <div class="kpi-num">{high_risk} / 22 · {fmt_cop(pm["mora_cop_at_risk"])}</div>
        <div class="kpi-lbl">Riesgo alto · Cartera bajo choque</div>
      </div>
    </div>
  </div>
  {_render_slide_footer("Modelo serializado en payment_model.json (NumPy puro, sin pickle) · Normalización bill_scale dentro de cada fold")}
</section>

<!-- SLIDE 6: PILAR 4 — USOS FINALES 2 CAPAS Y PORTAFOLIO 6+2 -->
<section class="slide">
  {_render_slide_header(ctx, "Pilar 4 · Desagregación prudente y ofertas accionables", "Usos finales en 2 capas conectados al Portafolio EPM (6+2)", 6)}
  <div class="slide-body">
    <div class="grid-7-12">
      <div style="display:flex;flex-direction:column;gap:8px;">
        <div class="card">
          <h3>Separación estricta de 2 capas</h3>
          <ul>
            <li><strong>Capa 1 (Medida AMI 24h = 100 %):</strong> Carga Base nocturna, Bloque Diurno, Pico Nocturno y Picos/Reactiva alimentan ICE y simulador El Niño.</li>
            <li><strong>Capa 2 (5 señales NILM orientativas):</strong> refrigeración/standby, ducha eléctrica (picos breves), motores, iluminación/entretenimiento y exportación solar.</li>
            <li><strong>Transparencia:</strong> coherencia promedio <strong>{fmt_num(am["avg_nilm_coherence"], 3)}</strong>, siempre etiquetada <em>«Estimación orientativa sin submedición»</em>.</li>
          </ul>
        </div>
        <div class="card-tint">
          <h3>Portafolio EPM 6 Oficiales + 2 Basadas en Datos</h3>
          <p><strong>66 recomendaciones</strong> (máx. 3 por hogar) trazadas 1 a 1 a señales NILM: <strong>{fmt_num(total_kwh_opt, 1)} kWh/mes</strong> ({fmt_cop(total_cop_opt)}/mes) sin doble conteo y con tarifa efectiva real post-subsidio.</p>
          <p style="margin-top:4px;"><strong>Nuevas propuestas:</strong> Control de Reactiva (CREG 015/2018) y Escudo Tarifario (CREG 101 120).</p>
        </div>
      </div>
      <div>
        {_screenshot_box(ctx, "hogar_h16", "https://energiq-epm.vercel.app/hogar/H16 — Ficha Individual con Modo Hogar y CREG >110 %", max_h_mm=124)}
      </div>
    </div>
  </div>
  {_render_slide_footer()}
</section>

<!-- SLIDE 7: OPERACIÓN COMERCIAL — LENTE FINANCIERO Y CAMPAÑA APP EPM -->
<section class="slide">
  {_render_slide_header(ctx, "De analítica a ejecución comercial en campo", "Lente financiero Inversión $0 y Estudio de Campaña App EPM", 7)}
  <div class="slide-body">
    <div class="grid-7-12">
      <div style="display:flex;flex-direction:column;gap:8px;">
        <div class="card">
          <h3>Lente financiero adaptado a capacidad de pago</h3>
          <ul>
            <li><strong>Filtro «Solo inversión $0 (Quick Wins)»:</strong> prioriza <code>PREPAGO</code> (exención legal de recargo CREG 101 120), <code>SOLAR_COMUNITARIA</code> (VPP CREG 101 072/2025 sin techo propio) y <code>ESCUDO_TARIFARIO</code>.</li>
            <li><strong>Payback en meses:</strong> calcula retorno explícito para <code>SOLAR</code> (&gt;130 kWh/mes), <code>SOLAR_BATERIAS</code> y <code>EPM_A_TU_PUERTA</code>.</li>
          </ul>
        </div>
        <div class="card-tint">
          <h3>Campaña App EPM sincronizada al pico 24h</h3>
          <div class="kpi-num">{ctx.campaign_payload["zero_cost_households"]} / {ctx.campaign_payload["total_households"]} hogares</div>
          <div class="kpi-lbl">Con acción prioritaria de inversión $0 o campaña programada</div>
          <p style="margin-top:6px;">En lugar de un envío masivo a las 18:00, cada notificación push se programa <strong>1 hora antes del pico personal 24h</strong> del hogar y se exporta en CSV sanitizado para CRM/App EPM.</p>
        </div>
      </div>
      <div>
        {_screenshot_box(ctx, "epm_clientes_campaign", "https://energiq-epm.vercel.app/epm/clientes — Estudio de Campaña App EPM", max_h_mm=124)}
      </div>
    </div>
  </div>
  {_render_slide_footer()}
</section>

<!-- SLIDE 8: PILAR 5 — SIMULADOR EL NIÑO, GUATAPÉ Y CO2 -->
<section class="slide">
  {_render_slide_header(ctx, "Pilar 5 · Estrategia contrafactual ante El Niño", "Alivio en punta SIN, equivalencia hídrica Nare–Guatapé y CO₂ UPME", 8)}
  <div class="slide-body">
    <div class="card" style="padding:8px 10px;">
      <table class="tbl tbl-compact">
        <thead>
          <tr>
            <th>Escenario</th>
            <th>Adop. / Despl. / Alza</th>
            <th>MW punta [IC 90 %]</th>
            <th>GWh (6m)</th>
            <th>Ahorro cohorte</th>
            <th>Recargo CREG evitado</th>
            <th>Agua Nare–Guatapé</th>
            <th>CO₂ margen</th>
            <th>Prot. mora</th>
          </tr>
        </thead>
        <tbody>
          {el_nino_table_rows}
        </tbody>
      </table>
    </div>
    <div class="grid-2">
      <div class="card" style="padding:10px 12px;">
        {ctx.charts_svg["el_nino_ci"]}
      </div>
      <div>
        {_screenshot_box(ctx, "epm_el_nino", "https://energiq-epm.vercel.app/epm/el-nino — Simulador El Niño (250.000 hogares)", max_h_mm=84)}
      </div>
    </div>
  </div>
  {_render_slide_footer("Física 65 % traslado a valle (06:00–17:00) / 35 % conservación neta (Brattle/LBNL) · Guatapé 3,83 GWh/Mm³ · UPME Res. 000085/2026")}
</section>

<!-- SLIDE 9: RESULTADOS COMPLETOS DE LA COHORTE REAL H01–H22 -->
<section class="slide">
  {_render_slide_header(ctx, "Evidencia cuantitativa completa (epm_real)", "Matriz de resultados derivados por hogar anonimizado (H01–H22)", 9)}
  <div class="slide-body">
    <div class="grid-2">
      <div class="card" style="padding:7px 8px;">
        <table class="tbl tbl-compact">
          <thead>
            <tr>
              <th>ID</th><th>ICE</th><th>Segmento</th><th>Pico</th><th>CREG</th><th>Riesgo</th><th>Oferta #1 EPM</th>
            </tr>
          </thead>
          <tbody>{hh_left}</tbody>
        </table>
      </div>
      <div class="card" style="padding:7px 8px;">
        <table class="tbl tbl-compact">
          <thead>
            <tr>
              <th>ID</th><th>ICE</th><th>Segmento</th><th>Pico</th><th>CREG</th><th>Riesgo</th><th>Oferta #1 EPM</th>
            </tr>
          </thead>
          <tbody>{hh_right}</tbody>
        </table>
      </div>
    </div>
  </div>
  {_render_slide_footer("100 % hogares con cobertura suficiente (>=72 h válidas) · Sin exposición de consumos horarios ni montos de factura crudos")}
</section>

<!-- SLIDE 10: MATRIZ EJECUTIVA DE LOS 5 PILARES -->
<section class="slide">
  {_render_slide_header(ctx, "Trazabilidad negocio–analítica", "Matriz Ejecutiva de los 5 Pilares: Hallazgo → Decisión → Energía → COP", 10)}
  <div class="slide-body">
    <div class="card" style="padding:10px 12px;">
      <table class="tbl">
        <thead>
          <tr>
            <th style="width:18%;">Pilar del Reto</th>
            <th style="width:23%;">Hallazgo Empírico (epm_real)</th>
            <th style="width:23%;">Decisión Accionable</th>
            <th style="width:17%;">Impacto Energético</th>
            <th style="width:19%;">Impacto Económico (COP)</th>
          </tr>
        </thead>
        <tbody>
          {pillar_rows}
        </tbody>
      </table>
    </div>
    <div class="grid-3">
      <div class="card-tint">
        <h3>Sin doble conteo</h3>
        <p>Las simulaciones combinadas aplican techo físico del 35 % sobre el consumo del hogar y usan su tarifa neta efectiva post-subsidio.</p>
      </div>
      <div class="card-tint">
        <h3>Transparencia estadística</h3>
        <p>Pruebas entre grupos y correlaciones ajustadas por <strong>Benjamini–Hochberg (BH-FDR)</strong> para evitar falsos descubrimientos.</p>
      </div>
      <div class="card-tint">
        <h3>Entregables listos</h3>
        <p>Tablas CSV, libro Excel multi-hoja, reporte HTML de 9 fases y fichas PDF imprimibles directamente desde la interfaz web.</p>
      </div>
    </div>
  </div>
  {_render_slide_footer()}
</section>

<!-- SLIDE 11: RIGOR CAUSAL (M&V) Y FASE 2 ON-PREMISE -->
<section class="slide">
  {_render_slide_header(ctx, "Validación en campo y evolución de producto", "Diseño de Piloto Causal M&V (IPMVP Opción C) y Copiloto IA Fase 2", 11)}
  <div class="slide-body">
    <div class="grid-12-7">
      <div style="display:flex;flex-direction:column;gap:8px;">
        <div class="card">
          <h3>Piloto M&amp;V (RCT + Diferencias en Diferencias)</h3>
          <p>Distingue <em>potencial simulado</em> de <em>ahorro observado</em> midiendo en medidor principal AMI (3–6 meses, ajuste CDD/HDD, potencia 80 %, α=0,05, CV=0,17, +15 % atrición):</p>
          <table class="tbl tbl-compact" style="margin-top:6px;">
            <thead><tr><th>Efecto Mín. Detectable (MDE)</th><th>Por brazo</th><th>Total (Trat. + Ctrl.)</th></tr></thead>
            <tbody>
              <tr><td>MDE 5 % (alta sensibilidad)</td><td>216</td><td><strong>432 hogares</strong></td></tr>
              <tr><td>MDE 8 % (equilibrio operativo)</td><td>85</td><td><strong>170 hogares</strong></td></tr>
              <tr><td>MDE 10 % (piloto rápido)</td><td>55</td><td><strong>110 hogares</strong></td></tr>
            </tbody>
          </table>
        </div>
        <div class="card" style="padding:10px 12px;">
          <h3>Fase 2 habilitada: Copiloto SLM On-Premise sobre OpenAPI</h3>
          {fase2_svg}
        </div>
      </div>
      <div>
        {_screenshot_box(ctx, "epm_auditoria", "https://energiq-epm.vercel.app/epm/auditoria — Auditoría sin fuga y 10 fuentes", max_h_mm=124)}
      </div>
    </div>
  </div>
  {_render_slide_footer()}
</section>

<!-- SLIDE 12: CIERRE Y MARCO REGULATORIO -->
<section class="slide slide-dark">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <div>
      <span class="badge badge-lime" style="margin-bottom:6px;">RESUMEN DE VALOR Y REPRODUCIBILIDAD</span>
      <h2 style="margin:0;font-size:26px;font-weight:800;color:#FFFFFF;">EnergiQ está listo para operar, auditarse y escalar en Grupo EPM</h2>
    </div>
    <span class="epm-logo-pill">{ctx.epm_logo_svg}</span>
  </div>

  <div class="grid-3" style="margin:8px 0;">
    <div style="background:rgba(255,255,255,0.1);border:1px solid rgba(255,255,255,0.2);border-radius:12px;padding:12px;">
      <div style="font-size:13px;font-weight:800;color:#64DC00;margin-bottom:5px;">Para la Red y el Agua</div>
      <div style="font-size:11px;line-height:1.45;color:#ECFDF5;">Identifica flexibilidad horaria real 24h y cuantifica MW evitados en punta SIN, m³ preservados en Nare–Guatapé y tCO₂eq evitadas con IC 90 %.</div>
    </div>
    <div style="background:rgba(255,255,255,0.1);border:1px solid rgba(255,255,255,0.2);border-radius:12px;padding:12px;">
      <div style="font-size:13px;font-weight:800;color:#64DC00;margin-bottom:5px;">Para las Familias</div>
      <div style="font-size:11px;line-height:1.45;color:#ECFDF5;">Traduce el ICE y la meta CREG 101 120 a lenguaje ciudadano, priorizando soluciones de inversión $0 (Prepago y Solar VPP) y fichas PDF imprimibles.</div>
    </div>
    <div style="background:rgba(255,255,255,0.1);border:1px solid rgba(255,255,255,0.2);border-radius:12px;padding:12px;">
      <div style="font-size:13px;font-weight:800;color:#64DC00;margin-bottom:5px;">Para EPM (Escala 2,9 M)</div>
      <div style="font-size:11px;line-height:1.45;color:#ECFDF5;">Motor Polars de un solo pase, API OpenAPI tipada, 100 % offline/local (Sec. 13), campaña App exportable y ruta clara a SLM on-premise.</div>
    </div>
  </div>

  <div>
    <div style="font-size:10px;font-weight:800;color:#64DC00;text-transform:uppercase;letter-spacing:0.06em;margin-bottom:6px;">
      10 Fuentes Regulatorias y Sectoriales Verificadas (2022–2026 · Consulta: 2026-12-02)
    </div>
    <div class="src-grid">
      {sources_cards}
    </div>
  </div>

  <div style="display:flex;justify-content:space-between;align-items:center;border-top:1px solid rgba(255,255,255,0.2);padding-top:9px;font-size:9.3px;gap:10px;">
    <div style="white-space:nowrap;">
      <strong style="color:#64DC00;">En vivo:</strong>
      <a href="{LIVE_WEB_URL}" style="color:#FFFFFF;text-decoration:none;">energiq-epm.vercel.app</a>
      <span style="color:#CBD5E1;"> · </span>
      <a href="{LIVE_API_DOCS_URL}" style="color:#FFFFFF;text-decoration:none;">energiq-api.onrender.com/docs</a>
      <span style="color:#CBD5E1;"> · Local: <code style="background:rgba(0,0,0,0.35);padding:2px 6px;border-radius:5px;color:#FFFFFF;">wsl docker compose up --build</code></span>
    </div>
    <div style="text-align:right;color:#DCFCE7;font-weight:700;white-space:nowrap;">
      {esc(AUTHORS_DISPLAY)} · {esc(INSTITUTION_DISPLAY)}
    </div>
  </div>
</section>

</body>
</html>"""
    return html_doc


def _a4_base_css() -> str:
    return (
        _shared_css(is_slides=False)
        + """
    body { font-size: 10pt; line-height: 1.5; color: #1E293B; }
    .doc-cover {
      background: linear-gradient(135deg, #062516 0%, #0A3622 55%, #006B2E 100%);
      color: #FFFFFF;
      border-radius: 14px;
      padding: 22px 24px;
      margin-bottom: 18px;
    }
    .doc-cover h1 { margin: 8px 0 6px 0; font-size: 20pt; font-weight: 800; letter-spacing: -0.02em; line-height: 1.15; }
    .doc-cover p { margin: 0 0 12px 0; font-size: 10pt; color: #DCFCE7; }
    .meta-grid {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 10px;
      background: rgba(255,255,255,0.1);
      border: 1px solid rgba(255,255,255,0.2);
      border-radius: 10px;
      padding: 10px 12px;
      font-size: 8.5pt;
    }
    .meta-grid strong { display: block; color: #64DC00; font-size: 7.5pt; text-transform: uppercase; letter-spacing: 0.05em; }
    h2 {
      font-size: 13pt;
      font-weight: 800;
      color: #0A3622;
      border-bottom: 2px solid #006B2E;
      padding-bottom: 4px;
      margin: 18px 0 9px 0;
      break-after: avoid;
    }
    h3 { font-size: 10.5pt; font-weight: 800; color: #006B2E; margin: 12px 0 5px 0; break-after: avoid; }
    p, li { font-size: 9.4pt; line-height: 1.5; margin: 0 0 6px 0; }
    ul { margin: 4px 0 8px 0; padding-left: 18px; }
    code {
      font-family: 'Consolas', monospace;
      font-size: 8.5pt;
      background: #F1F5F9;
      padding: 1px 4px;
      border-radius: 4px;
      color: #0F172A;
    }
    pre {
      background: #0F172A;
      color: #E2E8F0;
      padding: 10px 12px;
      border-radius: 8px;
      font-size: 8.2pt;
      line-height: 1.45;
      overflow-x: hidden;
      white-space: pre-wrap;
      break-inside: avoid;
    }
    .callout {
      background: #EFF8F2;
      border: 1px solid #C6E3D0;
      border-left: 4px solid #006B2E;
      border-radius: 8px;
      padding: 10px 12px;
      margin: 10px 0;
      break-inside: avoid;
    }
    .tbl { width: 100%; border-collapse: collapse; margin: 8px 0 12px 0; }
    .tbl thead { display: table-header-group; }
    .tbl tr { break-inside: avoid; }
    .tbl th {
      background: #006B2E;
      color: #FFFFFF;
      font-size: 8.3pt;
      font-weight: 700;
      padding: 6px 7px;
    }
    .tbl td {
      font-size: 8.3pt;
      padding: 5.5px 7px;
      border-bottom: 1px solid #E2E8F0;
      vertical-align: top;
    }
    .tbl tr:nth-child(even) td { background: #F8FBF9; }
    .kpi-strip { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 10px 0; break-inside: avoid; }
    .kpi-box { background: #F7F9F8; border: 1px solid #DCE6E0; border-radius: 9px; padding: 9px 10px; }
    .kpi-box .v { font-size: 14pt; font-weight: 800; color: #006B2E; }
    .kpi-box .l { font-size: 7.8pt; color: #475569; font-weight: 600; margin-top: 2px; }
    .chart-card {
      border: 1px solid #DCE6E0;
      border-radius: 10px;
      padding: 10px;
      background: #FFFFFF;
      margin: 10px 0;
      break-inside: avoid;
    }
    .sig-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-top: 14px; break-inside: avoid; }
    .sig-box { border: 1px solid #CBD5E1; border-radius: 10px; padding: 12px; background: #F8FAFC; }
    .page-break { break-before: page; }
    """
    )


def build_doc2_html(ctx: SubmissionContext) -> str:
    """Slot 2: Formal AI Usage, Local Privacy (Sec. 13) & Open-Source Licenses (Sec. 15)."""
    py_rows = "\n".join(
        f"<tr><td><code>{esc(d['name'])}</code></td><td><code>{esc(d['spec'])}</code></td>"
        f"<td>{esc(d['role'])}</td><td><span class='badge badge-green'>{esc(d['license'])}</span></td></tr>"
        for d in ctx.python_deps
    )
    web_rows = "\n".join(
        f"<tr><td><code>{esc(d['name'])}</code></td><td><code>{esc(d['spec'])}</code></td>"
        f"<td>{esc(d['role'])}</td><td><span class='badge badge-green'>{esc(d['license'])}</span></td></tr>"
        for d in ctx.web_deps
    )

    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<title>EnergiQ — Declaración de Uso de IA, Privacidad y Licencias</title>
<style>
{ctx.font_css}
{_a4_base_css()}
</style>
</head>
<body>
<div class="doc-cover">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <span class="epm-logo-pill">{ctx.epm_logo_svg}</span>
    <span class="badge badge-lime">CUMPLIMIENTO SECCIÓN 13 Y SECCIÓN 15 · T&amp;C 2026</span>
  </div>
  <h1>Declaración de Uso de IA, Privacidad de Datos y Licencias de Terceros</h1>
  <p>Soporte formal de transparencia, gobernanza de datos reservados y compatibilidad de propiedad intelectual del proyecto <strong>EnergiQ</strong>.</p>
  <div class="meta-grid">
    <div><strong>Proyecto / Evento</strong>EnergiQ · {esc(HACKATHON_TITLE)}</div>
    <div><strong>Integrantes</strong>{esc(AUTHORS_DISPLAY)}</div>
    <div><strong>Institución / Fecha</strong>{esc(INSTITUTION_DISPLAY)} · {SUBMISSION_DATE}</div>
  </div>
</div>

<h2>1. Declaración de Uso de Herramientas de IA (Sección 13)</h2>
<p>De conformidad con la <strong>Sección 13 (Conducta y ética)</strong> de los Términos y Condiciones del {esc(HACKATHON_TITLE)}, declaramos de forma transparente que durante el desarrollo de EnergiQ se utilizaron herramientas de asistencia basadas en inteligencia artificial únicamente como <strong>soporte de productividad en ingeniería de software</strong>, agrupadas por categoría funcional y sin exposición alguna de datos reservados de EPM:</p>

<table class="tbl">
  <thead>
    <tr>
      <th style="width:24%;">Categoría Funcional</th>
      <th style="width:32%;">Uso Concreto en el Proyecto</th>
      <th style="width:28%;">Control y Validación Humana</th>
      <th style="width:16%;">Datos EPM Expuestos</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><strong>Asistentes de programación en IDE</strong></td>
      <td>Andamiaje de módulos en Python (Polars/FastAPI), componentes React/TypeScript y refactorizaciones estructurales.</td>
      <td>Diseño de arquitectura, contratos de datos, fórmulas analíticas y revisión línea a línea ejecutados por los autores.</td>
      <td><span class="badge badge-green">Ninguno (0 bytes)</span></td>
    </tr>
    <tr>
      <td><strong>Revisión estática y auditoría de código</strong></td>
      <td>Detección temprana de fugas temporales (<em>data leakage</em>), validaciones de tipos y revisión de reglas de calidad.</td>
      <td>Verificación empírica con <code>pytest</code>, <code>vitest</code>, <code>ruff</code> y ejecución local sobre artefactos agregados.</td>
      <td><span class="badge badge-green">Ninguno (0 bytes)</span></td>
    </tr>
    <tr>
      <td><strong>Generación de pruebas automatizadas</strong></td>
      <td>Borradores de casos de prueba unitarios, de integración API y mocks sobre datos sintéticos.</td>
      <td>Ajuste manual de aserciones analíticas, umbrales CREG y validación contra métricas reales locales.</td>
      <td><span class="badge badge-green">Ninguno (0 bytes)</span></td>
    </tr>
    <tr>
      <td><strong>Estructuración documental</strong></td>
      <td>Redacción y formato de documentación técnica, guías de evaluación y verificación de consistencia entre cifras.</td>
      <td>Cotejo 100 % humano frente a <code>audit_metrics.json</code>, fuentes CREG/XM/UPME y Términos del reto.</td>
      <td><span class="badge badge-green">Ninguno (0 bytes)</span></td>
    </tr>
  </tbody>
</table>

<div class="callout">
  <strong>Núcleo en producción sin LLMs externos:</strong> La plataforma <strong>EnergiQ v1</strong> no realiza ninguna llamada a APIs o modelos de lenguaje en la nube durante la ingesta, el cálculo del ICE, la inferencia de mora, la desagregación de usos finales, el simulador El Niño ni la generación de explicaciones en lenguaje natural (<code>explainer.py</code> y <code>campaigns.py</code> son 100 % deterministas y locales).
</div>

<h2>2. Autoría Intelectual y Defensa Técnica</h2>
<p>Los autores certifican la plena comprensión y capacidad de defensa técnica ante el comité evaluador de cada decisión metodológica, matemática y de ingeniería implementada en EnergiQ:</p>
<ul>
  <li><strong>Diseño del dominio y arquitectura:</strong> separación estricta entre el Índice de Comportamiento Energético (<code>ice.py</code>, invariante al tamaño) y el eje independiente de Salud de Pago (<code>tariff_risk.py</code>, validado con <code>GroupKFold</code> OOF por hogar).</li>
  <li><strong>Auditoría empírica de datos EPM:</strong> definición e implementación de la política híbrida sobre facturas <code>"Cancelada"</code> (345 → 321 filas), conciliación mensual <code>facturas ↔ AMI</code> (mediana <code>0,995</code>) y respeto por campos omitidos (<code>estrato</code>, <code>ubicación</code>, <code>vivienda</code>, <code>notificaciones</code>).</li>
  <li><strong>Alineación regulatoria colombiana (2022–2026):</strong> incorporación verificada de CREG 101 120 / 126 / 142 de 2026, CREG 101 072 de 2025, CREG 015 de 2018, Pliegos EPM 2026, cadena hídrica XM/EPM Nare–Guatapé y factores UPME Res. 000085 de 2026.</li>
</ul>

<h2>3. Garantías Técnicas Verificables de Privacidad Local (Sec. 13)</h2>
<table class="tbl">
  <thead>
    <tr>
      <th style="width:26%;">Riesgo / Requisito Sec. 13</th>
      <th style="width:46%;">Mecanismo Técnico Implementado</th>
      <th style="width:28%;">Evidencia Auditada en Repositorio</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td>No publicar datos crudos EPM</td>
      <td>Exclusión explícita de <code>data/raw/</code>, <code>data/interim/</code>, <code>data/processed/*.parquet|json</code> y <code>outputs/</code> en Git y Docker.</td>
      <td><code>.gitignore</code> · <code>.dockerignore</code></td>
    </tr>
    <tr>
      <td>Protección en despliegue nube</td>
      <td>Evaluación en vivo (<a href="{LIVE_WEB_URL}">Vercel</a> + <a href="{LIVE_API_DOCS_URL}">Render</a>) sirviendo <strong>solo indicadores derivados anonimizados</strong> (<code>H01–H22</code>, ~131 KB) desde Secret File (<strong>0 bytes</strong> de CSVs/lecturas crudas en Git o nube), más guardia <code>PrivacyModeError</code> (<code>403 Forbidden</code>) si <code>synthetic_demo</code> intenta leer <code>epm_real</code>.</td>
      <td><code>apps/api/bootstrap.py</code> · <code>apps/api/store.py</code> · <code>SECURITY.md</code> · <code>LICENSE</code></td>
    </tr>
    <tr>
      <td>Cero fugas vía notebook Jupyter</td>
      <td><code>notebooks/energiq_reproducible.ipynb</code> versionado con <strong>0 salidas guardadas</strong>; el HTML ejecutado solo se genera localmente en <code>outputs/</code>.</td>
      <td><code>.agents/hooks/</code> · <code>scripts/export_jury_notebook.py</code></td>
    </tr>
    <tr>
      <td>Cero peticiones de red en cliente</td>
      <td>Tipografía <code>Plus Jakarta Sans</code> empaquetada localmente; cero CDNs de fuentes, telemetría o analítica externa.</td>
      <td><code>@fontsource/plus-jakarta-sans</code> · <code>apps/web/</code></td>
    </tr>
    <tr>
      <td>No inventar variables ausentes</td>
      <td>Omisión documentada de estrato, ubicación, vivienda y notificaciones sin imputación sintética falsa.</td>
      <td><code>audit_metrics.json</code> · <code>/epm/auditoria</code></td>
    </tr>
  </tbody>
</table>

<h2 class="page-break">4. Inventario de Librerías de Terceros y Licencias (Sec. 13 y Sec. 15)</h2>
<p>Todas las dependencias utilizadas en Python y TypeScript/React cuentan con licencias <em>open-source</em> permisivas (<strong>MIT</strong>, <strong>BSD-3-Clause</strong>, <strong>Apache-2.0</strong>, <strong>ISC</strong> y <strong>OFL-1.1</strong>), libres de cláusulas <em>copyleft</em> restrictivas (sin GPL/AGPL) y plenamente compatibles con la cesión de derechos patrimoniales prevista en la <strong>Sección 15</strong>.</p>

<h3>4.1 Ecosistema Python (Core Analítico, API y Pruebas — <code>pyproject.toml</code>)</h3>
<table class="tbl">
  <thead>
    <tr><th style="width:22%;">Paquete</th><th style="width:24%;">Especificación</th><th style="width:38%;">Función en EnergiQ</th><th style="width:16%;">Licencia</th></tr>
  </thead>
  <tbody>{py_rows}</tbody>
</table>

<h3>4.2 Ecosistema Web (Frontend SPA — <code>apps/web/package.json</code>)</h3>
<table class="tbl">
  <thead>
    <tr><th style="width:28%;">Paquete</th><th style="width:16%;">Versión</th><th style="width:40%;">Función en EnergiQ</th><th style="width:16%;">Licencia</th></tr>
  </thead>
  <tbody>{web_rows}</tbody>
</table>

<h2>5. Declaración de Conformidad del Equipo</h2>
<p>Declaramos bajo nuestra responsabilidad académica y técnica que toda la información contenida en este documento es veraz, verificable sobre el repositorio entregado y conforme con las disposiciones de ética, privacidad y propiedad intelectual del <strong>{esc(HACKATHON_TITLE)}</strong>.</p>

<div class="sig-grid">
  <div class="sig-box">
    <strong style="color:#0A3622;font-size:10pt;">Julián Santiago Pico Pinzón</strong><br />
    <span style="color:#475569;font-size:8.8pt;">Usuario GitHub: <code>@H3llz07</code> · Bloque B (Analítica avanzada, Riesgo, El Niño, API/Deploy)</span><br />
    <span style="color:#006B2E;font-size:8.5pt;font-weight:700;">{esc(INSTITUTION_DISPLAY)}</span>
  </div>
  <div class="sig-box">
    <strong style="color:#0A3622;font-size:10pt;">Jhonatan Alexander Mendez Roa</strong><br />
    <span style="color:#475569;font-size:8.8pt;">Usuario GitHub: <code>@JhonatanM2005</code> · Bloque A (Ingesta, ICE, Segmentación, Shell Web)</span><br />
    <span style="color:#006B2E;font-size:8.5pt;font-weight:700;">{esc(INSTITUTION_DISPLAY)}</span>
  </div>
</div>
</body>
</html>"""


def build_doc3_html(ctx: SubmissionContext) -> str:
    """Slot 3: Full Methodological Dossier, epm_real Results, M&V Pilot & Phase 2 SLM."""
    am = ctx.audit_metrics
    epm = ctx.audit_epm
    pm = am["payment_model"]
    ba = epm["billing_ami_reconciliation"]
    bsa = epm["billing_status_audit"]

    sens_rows = "\n".join(
        f"<tr><td><strong>{esc(s['scheme'])}</strong></td>"
        f"<td>{fmt_num(s['spearman_rho'], 4)}</td>"
        f"<td>{fmt_num(s['mean_rank_shift'], 2)}</td>"
        f"<td>{fmt_num(s['top_20_agreement'] * 100, 0)} %</td></tr>"
        for s in am["sensitivity"]
    )
    seg_rows = "\n".join(
        f"<tr><td><strong>{esc(s['label'])}</strong></td>"
        f"<td>{int(s['count'])} hogares ({fmt_num(int(s['count']) / 22 * 100, 1)} %)</td>"
        f"<td>{fmt_num(s['silhouette'], 4)}</td></tr>"
        for s in am["silhouette_rows"]
    )
    bench_rows = "\n".join(
        f"<tr><td><strong>{esc(b['model_name'])}</strong></td>"
        f"<td>{fmt_num(b['roc_auc'], 4)}</td>"
        f"<td>{fmt_num(b['pr_auc'], 4)}</td>"
        f"<td>{fmt_num(b['brier_score'], 4)}</td>"
        f"<td>{'<span class="badge badge-green">Seleccionado</span>' if b['selected'] else '<span class="badge badge-slate">Referencia</span>'}</td></tr>"
        for b in pm["model_benchmark"]
    )
    feat_rows = "\n".join(
        f"<tr><td><code>{esc(f['feature'])}</code></td><td>{esc(f['label'])}</td><td><strong>{fmt_num(f['importance'], 4)}</strong></td></tr>"
        for f in pm["top_features"]
    )
    top_offers_by_hh: dict[str, str] = {}
    for row in ctx.recs_df.iter_rows(named=True):
        hid = str(row["household_id"])
        if hid not in top_offers_by_hh:
            top_offers_by_hh[hid] = str(row["title"])

    hh_full_rows = "\n".join(
        f"<tr>"
        f"<td><strong>{esc(r['household_id'])}</strong></td>"
        f"<td>{fmt_num(r['monthly_kwh'], 1)}</td>"
        f"<td><strong>{fmt_num(r['ice_score'], 2)}</strong></td>"
        f"<td>{esc(r['segment_label'])}</td>"
        f"<td>{int(r['personal_peak_hour']):02d}:00 ({esc(r['peak_regime'])})</td>"
        f"<td>{esc(r['creg_band'])}</td>"
        f"<td>{fmt_num(r['tariff_risk_score'], 1)} ({esc(r['tariff_risk_level'])})</td>"
        f"<td>{esc(top_offers_by_hh.get(r['household_id'], '—'))}</td>"
        f"</tr>"
        for r in ctx.households_df.iter_rows(named=True)
    )
    el_rows = "\n".join(
        f"<tr>"
        f"<td><strong>{esc(r['escenario'])}</strong></td>"
        f"<td>{int(float(r['tasa_adopcion']) * 100)} % / {int(float(r['desplazamiento_punta']) * 100)} % / +{int(float(r['alza_tarifaria']) * 100)} %</td>"
        f"<td><strong>{fmt_num(float(r['cohorte_mw_evitados_punta']), 3)} MW</strong> [{fmt_num(float(r['cohorte_mw_ci90_inf']), 3)}–{fmt_num(float(r['cohorte_mw_ci90_sup']), 3)}]</td>"
        f"<td>{fmt_num(float(r['cohorte_gwh_ahorrados']), 3)} GWh</td>"
        f"<td>{fmt_cop(float(r['cohorte_cop_ahorrados']))}</td>"
        f"<td>{fmt_cop(float(r['cohorte_recargo_creg_evitado_cop']))}</td>"
        f"<td>{fmt_num(float(r['agua_preservada_m3_guatape']), 0)} m³</td>"
        f"<td>{fmt_num(float(r['co2_evitado_ton_margen_upme']), 1)} / {fmt_num(float(r['co2_evitado_ton_sin_prom']), 1)} t</td>"
        f"</tr>"
        for r in ctx.el_nino_rows
    )
    ref_rows = "\n".join(
        f"<tr><td>{esc(ref['decision_area'])}</td><td><strong>{esc(ref['entity'])}</strong></td>"
        f"<td>{esc(ref['document'])} (<code>{esc(ref['source_domain'])}</code>)</td>"
        f"<td>{esc(ref['year'])}</td></tr>"
        for ref in am["external_references"]
    )

    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<title>EnergiQ — Dossier Metodológico, Resultados EPM y Fase 2</title>
<style>
{ctx.font_css}
{_a4_base_css()}
</style>
</head>
<body>
<div class="doc-cover">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <span class="epm-logo-pill">{ctx.epm_logo_svg}</span>
    <span class="badge badge-lime">DOSSIER ANALÍTICO COMPLETO · MODO epm_real</span>
  </div>
  <h1>Dossier Metodológico, Resultados EPM (H01–H22) y Escalabilidad Fase 2</h1>
  <p>Documentación exhaustiva de auditoría de ingesta, formulación matemática, validación sin fuga temporal, resultados agregados sobre la cohorte real, piloto causal M&amp;V y evolución a Copiloto IA On-Premise.</p>
  <div class="meta-grid">
    <div><strong>Cohorte Auditada</strong>22 / 22 hogares · {int(epm["temporal_coverage_days"])} días AMI · Corte {SUBMISSION_DATE}</div>
    <div><strong>Autores</strong>{esc(AUTHORS_DISPLAY)}</div>
    <div><strong>Verificación en Vivo</strong><a href="{LIVE_WEB_URL}" style="color:#FFFFFF;">energiq-epm.vercel.app</a> · <a href="{REPO_URL}" style="color:#FFFFFF;">GitHub</a></div>
  </div>
</div>

<h2>1. Resumen Ejecutivo y Auditoría de Ingesta (Facturas ↔ AMI)</h2>
<div class="kpi-strip">
  <div class="kpi-box"><div class="v">{fmt_num(epm["raw_rows"], 0)}</div><div class="l">Lecturas horarias AMI limpias (0 nulos/duplicados)</div></div>
  <div class="kpi-box"><div class="v">{bsa["raw_rows"]} → {bsa["retained_rows"]}</div><div class="l">Política híbrida «Cancelada» (24 excluidas, 3 retenidas)</div></div>
  <div class="kpi-box"><div class="v">{fmt_num(ba["median_ratio"], 3)}</div><div class="l">Mediana kWh facturado / AMI ({ba["cycles_compared"]} ciclos)</div></div>
  <div class="kpi-box"><div class="v">0,836</div><div class="l">Coherencia promedio capa NILM (66 ofertas)</div></div>
</div>
<ul>
  <li><strong>Política híbrida sobre facturas <code>"Cancelada"</code> (<code>loader.py</code>):</strong> De 27 registros <code>Cancelada</code>, 22 carecen de fecha de pago (anuladas/reexpedidas) y 2 duplican una factura válida del mismo mes; los <strong>3 registros con soporte real de pago sin reemplazo</strong> se retienen para no subestimar la historia del cliente.</li>
  <li><strong>Conciliación mensual <code>facturas ↔ AMI</code>:</strong> En {ba["cycles_compared"]} ciclos (&ge;480 h AMI), el cociente <code>kWh facturado / kWh AMI</code> presenta mediana <strong>{fmt_num(ba["median_ratio"], 3)}</strong> (RIC <code>{fmt_num(ba["p25_ratio"], 3)}–{fmt_num(ba["p75_ratio"], 3)}</code>), validando consistencia física entre telemetría y facturación.</li>
  <li><strong>Variables omitidas por privacidad (Sec. 13):</strong> Los datos oficiales no incluyen <code>estrato</code>, <code>ubicación</code>, <code>tipo de vivienda</code> ni <code>notificaciones</code>. EnergiQ no imputa columnas inexistentes y documenta explícitamente la evaluación sobre <code>"Portafolio global"</code>.</li>
</ul>

<h2>2. Metodología Analítica y Rigor Estadístico</h2>
<h3>2.1 Índice de Comportamiento Energético (ICE 0–100) y Espectro 24h</h3>
<p>El ICE evalúa eficiencia relativa a pares de forma <strong>invariante al tamaño del hogar</strong> mediante cuatro subíndices ponderados: <code>curva_punta</code> (35 %), <code>estabilidad</code> (25 %: volatilidad diaria + tasa de anomalías MAD estacional), <code>carga_base</code> (25 %) y <code>calidad_electrica</code> (15 %, renormalizado automáticamente si faltan reactiva o voltaje). La relación observada entre ICE y consumo mensual (<code>monthly_kwh</code>) es estadísticamente no significativa (<code>ρ = 0,354</code>, <code>p = 0,106</code>), confirmando ausencia de sesgo contra familias numerosas.</p>

<table class="tbl">
  <thead><tr><th>Esquema de Ponderación (Sensibilidad)</th><th>Spearman ρ vs. Base</th><th>Desplazamiento medio de rango</th><th>Acuerdo Top-20</th></tr></thead>
  <tbody>{sens_rows}</tbody>
</table>

<h3>2.2 Segmentación Conductual 6D (active_k = 3)</h3>
<p>K-Means sobre rasgos ortogonales de espectro completo 24h (hora pico personal, bloque diurno, carga base nocturna, volatilidad, factor de carga y participación en punta) con barrido Silhouette para <code>k ∈ {{3, 4, 5}}</code> y soporte mínimo por grupo (<code>k=3</code>: <strong>0,2271</strong>; <code>k=4</code>: 0,1531; <code>k=5</code>: 0,2344 rechazado por tamaño mínimo insuficiente).</p>
<table class="tbl">
  <thead><tr><th>Segmento</th><th>Cobertura en epm_real</th><th>Silhouette del clúster</th></tr></thead>
  <tbody>{seg_rows}</tbody>
</table>

<h3>2.3 Salud de Pago Supervisada Sin Fuga (OOF GroupKFold)</h3>
<p>Para garantizar que la mora nunca contamine el ICE, el Riesgo Tarifario opera en un eje separado. Se entrena un modelo supervisado sobre facturas maduras (<code>days_overdue &gt; 5</code> más piso operativo de <code>dias_mora.csv</code> al corte <code>2026-09-14</code>) usando <strong>GroupKFold de 5 particiones por hogar</strong>, normalizando <code>bill_scale</code> estrictamente dentro de cada fold de entrenamiento para eliminar cualquier <em>data leakage</em>. El modelo ganador se exporta a NumPy puro (<code>payment_model.json</code>, sin <code>pickle</code>).</p>

<div style="display:grid;grid-template-columns:1.1fr 0.9fr;gap:12px;align-items:start;">
  <div>
    <table class="tbl">
      <thead><tr><th>Modelo Evaluado (OOF 5-Fold)</th><th>ROC-AUC</th><th>PR-AUC</th><th>Brier</th><th>Estado</th></tr></thead>
      <tbody>{bench_rows}</tbody>
    </table>
    <table class="tbl">
      <thead><tr><th>Variable (sin fuga)</th><th>Descripción</th><th>Peso |β|</th></tr></thead>
      <tbody>{feat_rows}</tbody>
    </table>
  </div>
  <div class="chart-card" style="margin:0;">{ctx.charts_svg["model_benchmark"]}</div>
</div>

<h3>2.4 Usos Finales en 2 Capas, CREG 101 120 de 2026 y Simulador El Niño</h3>
<ul>
  <li><strong>Capa 1 (Medida AMI 24h = 100 %) vs. Capa 2 (5 señales NILM orientativas):</strong> solo los bloques horarios medidos alimentan el ICE y el simulador. Las 5 señales orientativas (coherencia promedio <code>0,836</code>) conectan con el portafolio <code>6+2</code> de EPM y muestran la etiqueta obligatoria <em>«Estimación orientativa sin submedición»</em>.</li>
  <li><strong>Regulación CREG 101 120 / 126 / 142 de 2026:</strong> calcula la meta diaria sobre días completos (&ge;20 h) previos a los últimos 30 días, clasificando en crédito (&lt;90 %: 1/22), neutral (90–110 %: 14/22), recargo +30 % (&gt;110 %: <strong>6/22</strong>) y baja ocupación (&lt;20 %: 1/22), con exención automática al adoptar <code>PREPAGO</code>.</li>
  <li><strong>Simulador El Niño (65 % / 35 % + IC 90 %):</strong> modela traslado de carga punta al valle diurno (<code>06:00–17:00</code>) sin pico rebote, valoración con tarifa efectiva neta post-subsidio (<code>active_unit_cop * (1 - subsidio)</code>), equivalencia hídrica Nare–Guatapé (<code>3,83 GWh/Mm³</code>) y emisiones evitadas UPME Res. 000085 de 2026 (<code>0,607 tCO₂eq/MWh</code> margen).</li>
</ul>

<h2 class="page-break">3. Resultados Consolidados sobre Cohorte Real EPM (H01–H22)</h2>
<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
  <div class="chart-card">{ctx.charts_svg["peak_24h"]}</div>
  <div class="chart-card">{ctx.charts_svg["ice_vs_risk"]}</div>
</div>

<table class="tbl">
  <thead>
    <tr>
      <th>Hogar</th><th>kWh/mes</th><th>ICE</th><th>Segmento</th><th>Pico 24h (Régimen)</th><th>Banda CREG</th><th>Riesgo (Score)</th><th>Oferta Prioritaria #1</th>
    </tr>
  </thead>
  <tbody>{hh_full_rows}</tbody>
</table>

<h3>3.1 Simulador Contrafactual El Niño — Cohorte Escalonada 250.000 Hogares (6 meses)</h3>
<table class="tbl">
  <thead>
    <tr><th>Escenario</th><th>Adop./Desp./Alza</th><th>MW Punta [IC 90 %]</th><th>GWh</th><th>Ahorro COP</th><th>Recargo CREG Evitado</th><th>Agua Guatapé</th><th>CO₂ (M / SIN)</th></tr>
  </thead>
  <tbody>{el_rows}</tbody>
</table>
<div class="chart-card" style="max-width:74%;margin:8px auto 12px auto;">{ctx.charts_svg["el_nino_ci"]}</div>

<h2>4. Diseño de Piloto Causal de Medición y Verificación (IPMVP Opción C)</h2>
<p>EnergiQ separa estrictamente <strong>potencial técnico simulado</strong> de <strong>ahorro observado</strong>. Para validar causalmente la efectividad de las recomendaciones y notificaciones 1 h antes del pico personal, el diseño del piloto sigue el protocolo <strong>IPMVP Opción C</strong> (medición agregada en medidor principal AMI) mediante experimento aleatorio controlado con estimador <strong>Diferencias en Diferencias (DiD)</strong> y ajuste climático por grados-día (CDD/HDD) durante 3–6 meses.</p>
<table class="tbl">
  <thead><tr><th>Efecto Mínimo Detectable (MDE)</th><th>Parámetros Estadísticos</th><th>Hogares por Brazo</th><th>Total Piloto (Tratamiento + Control)</th></tr></thead>
  <tbody>
    <tr><td><strong>MDE 5 %</strong> (detección fina)</td><td>Potencia 80 %, α = 0,05 bilateral, CV<sub>pico</sub> = 0,17, +15 % atrición</td><td>216 hogares</td><td><strong>432 hogares</strong></td></tr>
    <tr><td><strong>MDE 8 %</strong> (balance costo/poder)</td><td>Potencia 80 %, α = 0,05 bilateral, CV<sub>pico</sub> = 0,17, +15 % atrición</td><td>85 hogares</td><td><strong>170 hogares</strong></td></tr>
    <tr><td><strong>MDE 10 %</strong> (piloto inicial ágil)</td><td>Potencia 80 %, α = 0,05 bilateral, CV<sub>pico</sub> = 0,17, +15 % atrición</td><td>55 hogares</td><td><strong>110 hogares</strong></td></tr>
  </tbody>
</table>

<h2>5. Escalabilidad Fase 2 — Copiloto IA On-Premise sobre OpenAPI</h2>
<p>Dado que el motor analítico ya expone una API REST tipada (<code>apps/api/openapi.json</code>) sobre artefactos locales, la Fase 2 dentro de la infraestructura privada de EPM acopla un <strong>SLM abierto cuantizado (7B–8B con <em>tool-calling</em> nativo, p. ej. Qwen2.5-7B / Llama-3.1-8B)</strong> en VPC/servidor on-premise sin acceso saliente a internet:</p>
<ul>
  <li><strong>Cero alucinaciones numéricas:</strong> el modelo conversacional jamás calcula kWh, COP ni ICE por su cuenta; invoca 6 herramientas deterministas (<code>query_portfolio</code>, <code>inspect_household</code>, <code>simulate_household_plan</code>, <code>simulate_el_nino</code>, <code>build_app_campaign</code>, <code>export_campaign_csv</code>) respaldadas por FastAPI.</li>
  <li><strong>Doble canal:</strong> (a) <em>Copiloto analítico interno</em> para filtrar cohortes y armar campañas en segundos; (b) <em>Asesor energético del hogar</em> en canales oficiales EPM para responder dudas de meta CREG 101 120 respetando la advertencia orientativa de Capa 2 NILM.</li>
</ul>

<h2>6. Marco Regulatorio y Fuentes Sectoriales Citadas (2022–2026)</h2>
<table class="tbl">
  <thead><tr><th>Ámbito de Decisión</th><th>Entidad</th><th>Documento y Dominio Oficial</th><th>Vigencia</th></tr></thead>
  <tbody>{ref_rows}</tbody>
</table>
</body>
</html>"""


def build_doc4_html(ctx: SubmissionContext) -> str:
    """Slot 4: Architecture Manual, UI Walkthrough & <5 min Jury Evaluation Guide."""
    ep_rows = "\n".join(
        f"<tr><td><span class='badge badge-green'>{esc(ep['method'])}</span></td>"
        f"<td><code>{esc(ep['path'])}</code></td>"
        f"<td>{esc(ep['tag'])}</td>"
        f"<td>{esc(ep['summary'])}</td></tr>"
        for ep in ctx.openapi_endpoints
    )

    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8" />
<title>EnergiQ — Manual de Arquitectura y Guía de Evaluación</title>
<style>
{ctx.font_css}
{_a4_base_css()}
</style>
</head>
<body>
<div class="doc-cover">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <span class="epm-logo-pill">{ctx.epm_logo_svg}</span>
    <span class="badge badge-lime">MANUAL TÉCNICO Y GUÍA DEL EVALUADOR</span>
  </div>
  <h1>Manual de Arquitectura, Operación de la Plataforma y Guía de Evaluación</h1>
  <p>Referencia técnica de ingeniería de software, recorrido funcional de los modos EPM y Hogar, catálogo de endpoints OpenAPI e instrucciones reproducibles en menos de 5 minutos.</p>
  <div class="meta-grid">
    <div><strong>Stack Principal</strong>Python 3.12 · Polars · FastAPI · React 19</div>
    <div><strong>Autores</strong>{esc(AUTHORS_DISPLAY)}</div>
    <div><strong>Institución</strong>{esc(INSTITUTION_DISPLAY)}</div>
  </div>
</div>

<h2>1. Arquitectura por Capas y Decisiones de Diseño (ADRs)</h2>
<p>EnergiQ sigue una arquitectura desacoplada en cuatro capas que garantiza velocidad de procesamiento columnar en un solo pase (<strong>Polars</strong>), contratos tipados de extremo a extremo y aislamiento estricto entre datos reales privados y modo demostrativo público:</p>
<table class="tbl">
  <thead><tr><th style="width:16%;">ADR</th><th style="width:28%;">Decisión Arquitectónica</th><th style="width:56%;">Impacto Operativo y Verificación</th></tr></thead>
  <tbody>
    <tr><td><strong>ADR-0001</strong></td><td>Frontera en <code>data/processed/</code></td><td>El pipeline escribe artefactos atómicos Parquet/JSON; FastAPI nunca lee CSVs crudos en tiempo de petición y recarga caché por <code>mtime</code>.</td></tr>
    <tr><td><strong>ADR-0002</strong></td><td>Núcleo único compartido</td><td><code>src/energiq/</code> alimenta por igual a la CLI, la API y el Notebook de 9 fases (paridad 100 % en simulaciones y métricas).</td></tr>
    <tr><td><strong>ADR-0003</strong></td><td>React Router v8 SPA (<code>ssr: false</code>)</td><td>Aplicación 100 % estática compatible con Docker/Nginx y clientes locales, con gráficos Recharts 3 y tipos generados OpenAPI.</td></tr>
    <tr><td><strong>ADR-0004</strong></td><td>Privacidad local sin LLMs cloud</td><td>Cero envío de registros EPM a terceros; explicaciones en español deterministas y fuentes tipográficas <code>@fontsource</code> locales.</td></tr>
    <tr><td><strong>ADR-0005</strong></td><td>Guardia activa <code>dataset_mode</code></td><td>Propaga <code>synthetic_demo</code> vs. <code>epm_real</code> de punta a punta; bloquea con <code>403 Forbidden</code> cualquier cruce indebido.</td></tr>
    <tr><td><strong>ADR-0006</strong></td><td><code>pydantic-settings</code> + <code>@media print</code></td><td>Configuración tipada por entorno y fichas individuales A4 de hogares listas para PDF sin librerías externas.</td></tr>
  </tbody>
</table>

<h2>2. Recorrido Funcional: Modo EPM y Modo Hogar</h2>
<p>La interfaz web integra dos perspectivas conectadas sobre los mismos datos auditados: gestión de cartera y estrategia para equipos EPM, y acompañamiento comprensible para cada hogar.</p>

<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:10px 0;">
  <div class="chart-card" style="margin:0;">
    <h3>/epm — Resumen Ejecutivo y 5 Pilares</h3>
    {_screenshot_box(ctx, "epm_overview", "/epm (Modo EPM)", max_h_mm=65)}
    <p style="margin-top:6px;">Presenta KPIs de cohorte, distribución ICE vs. eje separado de riesgo tarifario, tabla resumen por segmento y Matriz de Impacto de los 5 Pilares.</p>
  </div>
  <div class="chart-card" style="margin:0;">
    <h3>/epm/clientes — Lente $0 y Campaña App EPM</h3>
    {_screenshot_box(ctx, "epm_clientes_campaign", "/epm/clientes (Estudio de Campaña)", max_h_mm=65)}
    <p style="margin-top:6px;">Filtra por Quick Wins <code>$0</code>, banda CREG y riesgo; calcula Payback y programa notificaciones push 1 h antes del pico personal 24h con descarga CSV.</p>
  </div>
  <div class="chart-card" style="margin:0;">
    <h3>/epm/el-nino — Simulador Contrafactual El Niño</h3>
    {_screenshot_box(ctx, "epm_el_nino", "/epm/el-nino (Simulador)", max_h_mm=65)}
    <p style="margin-top:6px;">Evalúa escenarios Conservador, Base, Ambicioso y Personalizado sobre 250.000 hogares: MW con IC 90 %, COP ahorrados, recargos CREG, agua en Guatapé y CO₂.</p>
  </div>
  <div class="chart-card" style="margin:0;">
    <h3>/hogar/:id — Ficha Individual e Impresión PDF</h3>
    {_screenshot_box(ctx, "hogar_h16", "/hogar/H16 (Modo Hogar)", max_h_mm=65)}
    <p style="margin-top:6px;">Muestra curva 24h vs. punta SIN, banda CREG 101 120, usos finales en 2 capas, simulador sin doble conteo, notificación local e impresión PDF A4.</p>
  </div>
</div>

<h2>3. Catálogo de Endpoints REST y Exportables (<code>apps/api/</code>)</h2>
<table class="tbl">
  <thead><tr><th style="width:10%;">Método</th><th style="width:36%;">Ruta OpenAPI</th><th style="width:14%;">Módulo</th><th style="width:40%;">Propósito</th></tr></thead>
  <tbody>{ep_rows}</tbody>
</table>

<h2 class="page-break">4. Guía Rápida de Reproducibilidad para el Jurado (&lt; 5 minutos)</h2>
<h3>Opción 0 — Evaluación inmediata en vivo (&lt; 30 segundos, sin instalación)</h3>
<p>Los jurados pueden inspeccionar directamente la interfaz desplegada sobre los indicadores derivados anonimizados (<code>H01–H22</code>, 0 bytes de datos crudos en la nube) y probar todos los endpoints OpenAPI en vivo:</p>
<table class="tbl">
  <thead><tr><th style="width:28%;">Recurso en Vivo</th><th style="width:44%;">URL Verificable</th><th style="width:28%;">Qué Verificar</th></tr></thead>
  <tbody>
    <tr><td><strong>Video Pitch (3 min)</strong></td><td><a href="{YOUTUBE_PITCH_URL}"><code>{YOUTUBE_PITCH_URL}</code></a></td><td>Recorrido ejecutivo y técnico público en YouTube</td></tr>
    <tr><td><strong>Aplicación Web (SPA)</strong></td><td><a href="{LIVE_WEB_URL}"><code>{LIVE_WEB_URL}</code></a></td><td>Modo EPM, Estudio de Campaña App, Simulador El Niño y Modo Hogar (<code>/hogar/H16</code>)</td></tr>
    <tr><td><strong>API Swagger UI</strong></td><td><a href="{LIVE_API_DOCS_URL}"><code>{LIVE_API_DOCS_URL}</code></a></td><td>Endpoints REST, simulaciones y descargas CSV en vivo</td></tr>
    <tr><td><strong>Salud y Estado JSON</strong></td><td><a href="{LIVE_API_BASE_URL}/api/diagnostics/data-status"><code>/health</code> · <code>/api/diagnostics/data-status</code></a></td><td><code>artifacts_ready: true</code>, <code>dataset_mode: "epm_real"</code>, <code>22</code> hogares</td></tr>
    <tr><td><strong>Repositorio GitHub</strong></td><td><a href="{REPO_URL}"><code>{REPO_URL}</code></a></td><td>Código fuente, pruebas automatizadas, notebook 9 fases y <code>SECURITY.md</code></td></tr>
  </tbody>
</table>
<p style="font-size:8.6pt;color:#475569;"><em>Nota operativa:</em> el backend corre en plan gratuito de Render (hiberna tras ~15 min sin tráfico); si entra en reposo, el primer ingreso tarda ~30–45 s y el cliente web reintenta automáticamente.</p>

<h3>Opción A — Evaluación local sin datos privados (Docker Compose, modo <code>synthetic_demo</code>)</h3>
<p>En un clon limpio del repositorio (que no contiene datos reales de EPM por cumplimiento de la Sec. 13), el sistema arranca de forma autónoma con una cohorte sintética calibrada y banner identificador visible:</p>
<pre>wsl docker compose up --build
# Web SPA:      http://127.0.0.1:8080
# API Swagger:  http://127.0.0.1:8000/docs</pre>

<h3>Opción B — Reproducción sobre los datos reales EPM (100 % local)</h3>
<p>Copie los archivos oficiales del reto en <code>data/raw/epm/</code> y ejecute la auditoría + pipeline en Polars antes de levantar los servicios:</p>
<pre>uv sync --python 3.12
pnpm --dir apps/web install --frozen-lockfile
uv run energiq audit --raw-dir data/raw/epm
uv run energiq run --raw-dir data/raw/epm --processed-dir data/processed --outputs-dir outputs --dataset-mode epm_real
uv run uvicorn apps.api.main:app --port 8000
pnpm --dir apps/web run dev</pre>

<h3>Opción C — Ejecución del Notebook de 9 Fases y Verificación de Calidad</h3>
<pre># Regenerar reporte HTML del jurado (outputs/reporte_epm_jurados.html)
uv run python scripts/export_jury_notebook.py

# Suite completa de calidad, contratos OpenAPI y pruebas automatizadas
uv run pytest -v
uv run ruff check src apps scripts tests
node --test .agents/hooks/repo-rules.test.mjs
node scripts/check_openapi_drift.mjs
pnpm --dir apps/web run typecheck &amp;&amp; pnpm --dir apps/web run test</pre>

<div class="callout">
  <strong>Entregables ejecutados incluidos en el Archivo 5 (ZIP):</strong> Para facilitar la revisión directa sin requerir instalación local inmediata, el paquete <code>05_EnergiQ_Entregables_Ejecutados_EPM.zip</code> adjunto en la plataforma ya incluye las tablas CSV, el libro Excel multi-hoja, <code>reporte_epm_jurados.html</code> y las fichas PDF reales de <code>H16</code> y <code>H14</code>.
</div>
</body>
</html>"""


def build_excel_workbook(ctx: SubmissionContext, dest_path: Path) -> None:
    """Create a multi-sheet formatted Excel workbook in outputs/entrega_epm/."""
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="006B2E", end_color="006B2E", fill_type="solid")
    zebra_fill = PatternFill(start_color="F4FAF5", end_color="F4FAF5", fill_type="solid")
    header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10, color="0F172A")
    title_font = Font(name="Calibri", size=13, bold=True, color="0A3622")

    # Sheet 1: Resumen_Ejecutivo
    ws0 = wb.active
    ws0.title = "Resumen_Ejecutivo"
    ws0["A1"] = "EnergiQ — Resumen Ejecutivo de Resultados (Hackatón Innóvate Grupo EPM 2026)"
    ws0["A1"].font = title_font
    ws0["A2"] = f"Autores: {AUTHORS_DISPLAY} · {INSTITUTION_DISPLAY} · Modo: epm_real"
    ws0["A2"].font = Font(name="Calibri", size=9.5, italic=True, color="475569")

    summary_rows = [
        ("Indicador Clave", "Valor Verificado", "Detalle / Trazabilidad"),
        ("Cobertura AMI", "22 / 22 hogares", "543 días cubiertos, 249.450 filas limpias"),
        (
            "Política híbrida Cancelada",
            "345 → 321 facturas",
            "22 anuladas + 2 duplicadas excluidas; 3 pagadas retenidas",
        ),
        (
            "Conciliación mensual Facturas ↔ AMI",
            "Mediana 0,995",
            "321 ciclos (>=480 h AMI), P25 0,923 – P75 1,065",
        ),
        (
            "Pico personal 24h fuera punta SIN",
            "10 / 22 hogares",
            "Ventana punta SIN: 18:00–22:00 (periodos XM 19–22)",
        ),
        (
            "Modelo mora OOF GroupKFold",
            f"ROC-AUC {ctx.audit_metrics['payment_model']['roc_auc']:.3f} / PR-AUC {ctx.audit_metrics['payment_model']['pr_auc']:.3f}",
            f"Brier {ctx.audit_metrics['payment_model']['brier_score']:.3f}, 5 folds sin fuga",
        ),
        (
            "Oportunidad mensual Portafolio 6+2",
            f"{sum(ctx.households_df['potential_saving_kwh'].to_list()):,.1f} kWh/mes",
            f"${sum(ctx.households_df['potential_saving_cop'].to_list()):,.0f} COP/mes (66 recomendaciones)",
        ),
    ]
    for r_idx, row in enumerate(summary_rows, start=4):
        for c_idx, val in enumerate(row, start=1):
            cell = ws0.cell(row=r_idx, column=c_idx, value=val)
            if r_idx == 4:
                cell.fill = header_fill
                cell.font = header_font
            else:
                cell.font = body_font
                if r_idx % 2 == 1:
                    cell.fill = zebra_fill

    ws0.cell(row=12, column=1, value="Matriz de Impacto de los 5 Pilares").font = title_font
    p_headers = ["Pilar", "Hallazgo", "Decisión", "Impacto Energético", "Impacto Económico"]
    for c_idx, h in enumerate(p_headers, start=1):
        c = ws0.cell(row=13, column=c_idx, value=h)
        c.fill = header_fill
        c.font = header_font
    for offset, row in enumerate(ctx.audit_metrics["pillar_impact_matrix"], start=14):
        vals = [
            row["pillar"],
            row["finding"],
            row["decision"],
            row["energy_impact"],
            row["money_impact_cop"],
        ]
        for c_idx, val in enumerate(vals, start=1):
            c = ws0.cell(row=offset, column=c_idx, value=val)
            c.font = body_font
            c.alignment = Alignment(wrap_text=True, vertical="top")
            if offset % 2 == 1:
                c.fill = zebra_fill

    for col in range(1, 6):
        ws0.column_dimensions[get_column_letter(col)].width = 34 if col > 1 else 28

    def write_csv_sheet(title: str, csv_text: str) -> None:
        ws = wb.create_sheet(title=title)
        rows = list(csv.reader(io.StringIO(csv_text.lstrip("\ufeff"))))
        for r_idx, row in enumerate(rows, start=1):
            for c_idx, raw in enumerate(row, start=1):
                val: Any = raw
                if r_idx > 1 and raw != "":
                    try:
                        val = int(raw) if re.fullmatch(r"-?\d+", raw) else float(raw)
                    except ValueError:
                        val = raw
                cell = ws.cell(row=r_idx, column=c_idx, value=val)
                if r_idx == 1:
                    cell.fill = header_fill
                    cell.font = header_font
                else:
                    cell.font = body_font
                    if r_idx % 2 == 1:
                        cell.fill = zebra_fill
        ws.freeze_panes = "A2"
        if rows:
            ws.auto_filter.ref = f"A1:{get_column_letter(len(rows[0]))}{len(rows)}"
            for c_idx in range(1, len(rows[0]) + 1):
                col_vals = [str(r[c_idx - 1]) for r in rows[:30] if len(r) >= c_idx]
                max_len = max((len(v) for v in col_vals), default=12)
                ws.column_dimensions[get_column_letter(c_idx)].width = min(max(max_len + 3, 12), 42)

    write_csv_sheet(
        "ICE_Hogares_H01_H22", (OUTPUTS_DIR / "tabla_ice_hogares.csv").read_text(encoding="utf-8")
    )
    write_csv_sheet(
        "Portafolio_Ofertas", (OUTPUTS_DIR / "portafolio.csv").read_text(encoding="utf-8")
    )
    write_csv_sheet(
        "Escenarios_El_Nino", (OUTPUTS_DIR / "escenarios_el_nino.csv").read_text(encoding="utf-8")
    )
    write_csv_sheet("Campana_App_EPM", ctx.campaign_csv_text)

    wb.save(dest_path)


def build_platform_description(ctx: SubmissionContext) -> str:
    """Build <=3000-char executive pitch ready to paste into the EPM submission form."""
    base = next(r for r in ctx.el_nino_rows if r["escenario"] == "Base")
    text = (
        "EnergiQ convierte telemetría horaria AMI, facturación y cartera en decisiones accionables "
        "para Grupo EPM y sus hogares, con procesamiento analítico 100 % local y despliegue demostrativo "
        "en vivo usando únicamente indicadores derivados anonimizados (0 bytes crudos en Git/nube, Sec. 13).\n\n"
        "PROBLEMA Y HALLAZGOS EN DATOS REALES EPM (epm_real)\n"
        "Al auditar 249.450 lecturas AMI y 345 facturas de 22 hogares reales (543 días): "
        "(1) Conciliamos 321 ciclos mensuales con mediana kWh facturado/AMI = 0,995 aplicando una "
        "política híbrida auditable sobre estados 'Cancelada' (24 excluidas, 3 pagadas retenidas). "
        "(2) 10 de 22 hogares tienen su pico personal 24h fuera de la punta del SIN (18:00–22:00), "
        "por lo que las alertas nocturnas únicas fallan casi en la mitad de la cohorte. "
        "(3) 6 hogares superan >110 % de su meta diaria CREG 101 120 de 2026.\n\n"
        "LOS 5 PILARES DE ENERGIQ\n"
        "1. Perfiles 24h y Anomalías: K-Means 6D (3 segmentos conductuales) + Z-score MAD estacional "
        "con filtro prosumidor solar.\n"
        "2. Salud de Pago en eje separado: modelo supervisado libre de fuga (GroupKFold OOF 5 folds, "
        "ROC-AUC 0,693, PR-AUC 0,609, Brier 0,210) que nunca contamina el ICE y detecta 7 hogares "
        "en riesgo alto ($954.930 COP/mes bajo choque).\n"
        "3. ICE (0–100) relativo a pares e invariante al tamaño familiar (Spearman ρ=0,894 y 0,791).\n"
        "4. Usos Finales en 2 capas + Portafolio EPM 6+2: Capa 1 medida 24h (100 %) alimenta modelos; "
        "Capa 2 orientativa (5 señales NILM, coherencia 0,836) se enlaza a 66 recomendaciones "
        "(1.132,7 kWh/mes y $779.838 COP/mes), con lente financiero Inversión $0 (Energía Prepago "
        "exenta de recargo CREG 101 120, Solar Comunitaria VPP y Escudo Tarifario), Payback en meses "
        "y Estudio de Campaña App EPM que programa pushes 1 h antes del pico personal.\n"
        f"5. Simulador El Niño: sobre 250.000 hogares a 6 meses (escenario Base +15 % tarifa, 30 % "
        f"adopción, física 65 % traslado valle / 35 % ahorro neto), evita {fmt_num(float(base['cohorte_mw_evitados_punta']), 3)} MW "
        f"en punta (IC 90 % [{fmt_num(float(base['cohorte_mw_ci90_inf']), 2)}–{fmt_num(float(base['cohorte_mw_ci90_sup']), 2)}]), "
        f"ahorra {fmt_num(float(base['cohorte_gwh_ahorrados']), 3)} GWh ($787,7 M COP + $162,0 M COP en "
        f"recargos CREG evitados), equivale a preservar {fmt_num(float(base['agua_preservada_m3_guatape']), 0)} m³ en "
        f"Nare–Guatapé (~{fmt_num(float(base['piscinas_olimpicas_equiv']), 0)} piscinas olímpicas) y evita "
        f"{fmt_num(float(base['co2_evitado_ton_margen_upme']), 1)} tCO₂eq (UPME Res. 000085/2026).\n\n"
        "ESCALABILIDAD Y VERIFICACIÓN EN VIVO\n"
        "Incluye Piloto M&V (IPMVP Opción C / RCT+DiD, 110–432 hogares), ruta Fase 2 Copiloto SLM on-premise, "
        "motor Polars, FastAPI, React 19, Docker Compose y notebook reproducible de 9 fases.\n"
        f"Web en vivo: {LIVE_WEB_URL} | API Swagger: {LIVE_API_DOCS_URL} | Pitch: {YOUTUBE_PITCH_URL}\n\n"
        f"Autores: {AUTHORS_DISPLAY} — {INSTITUTION_DISPLAY}."
    )
    if len(text) > 3000:
        raise ValueError(f"Platform description exceeded 3000 chars: {len(text)}")
    return text


def render_html_to_pdf(
    browser: Any,
    html_text: str,
    pdf_path: Path,
    *,
    is_slides: bool,
    header_title: str = "",
) -> None:
    """Render editorial HTML to vector PDF using local Chrome via Playwright."""
    page = browser.new_page()
    try:
        page.set_content(html_text, wait_until="load")
        page.evaluate("() => document.fonts.ready")
        page.wait_for_timeout(200)
        if is_slides:
            page.pdf(
                path=str(pdf_path),
                print_background=True,
                prefer_css_page_size=True,
                margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
            )
        else:
            header_html = (
                '<div style=\'width:100%;font-family:"Plus Jakarta Sans",sans-serif;'
                "font-size:7.5pt;color:#64748B;padding:0 14mm;display:flex;"
                "justify-content:space-between;border-bottom:0.5px solid #E2E8F0;padding-bottom:3px;'>"
                f"<span><strong>EnergiQ</strong> · {esc(header_title)}</span>"
                f"<span>{esc(HACKATHON_TITLE)}</span></div>"
            )
            footer_html = (
                '<div style=\'width:100%;font-family:"Plus Jakarta Sans",sans-serif;'
                "font-size:7.5pt;color:#64748B;padding:0 14mm;display:flex;"
                "justify-content:space-between;border-top:0.5px solid #E2E8F0;padding-top:3px;'>"
                f"<span>{esc(AUTHORS_DISPLAY)} · {esc(INSTITUTION_DISPLAY)}</span>"
                "<span>Página <span class='pageNumber'></span> de <span class='totalPages'></span></span>"
                "</div>"
            )
            page.pdf(
                path=str(pdf_path),
                format="A4",
                print_background=True,
                display_header_footer=True,
                header_template=header_html,
                footer_template=footer_html,
                margin={"top": "18mm", "right": "14mm", "bottom": "17mm", "left": "14mm"},
            )
    finally:
        page.close()


def package_deliverables_zip(
    ctx: SubmissionContext,
    zip_path: Path,
    excel_path: Path,
    fichas_dir: Path,
) -> list[str]:
    """Assemble Slot 5 ZIP containing executed Sec. 11 deliverables (zero raw EPM data)."""
    readme_txt = (
        "EnergiQ — Paquete de Entregables Ejecutados sobre Datos Reales EPM (Modo epm_real)\n"
        f"Autores: {AUTHORS_DISPLAY} — {INSTITUTION_DISPLAY}\n"
        f"Fecha de corte de artefactos: {SUBMISSION_DATE}\n\n"
        "ENLACES VERIFICABLES EN VIVO (EVALUACIÓN JURADOS):\n"
        f"- Video Pitch (3 min, YouTube): {YOUTUBE_PITCH_URL}\n"
        f"- Aplicación Web (Vercel SPA): {LIVE_WEB_URL}\n"
        f"- API REST & Swagger UI (Render): {LIVE_API_DOCS_URL}\n"
        f"- Repositorio GitHub: {REPO_URL}\n\n"
        "CUMPLIMIENTO DE PRIVACIDAD (SECCIÓN 13):\n"
        "Este paquete NO contiene lecturas horarias crudas (consumos.csv), registros individuales\n"
        "de facturas (facturas.csv) ni datos personales. Todos los archivos contienen únicamente\n"
        "indicadores derivados y agregados sobre los identificadores anonimizados H01–H22.\n\n"
        "CONTENIDO DEL PAQUETE:\n"
        "- 01_tabla_ice_hogares.csv: Índice ICE (0–100), subíndices, pico 24h, banda CREG 101 120 y segmento.\n"
        "- 02_portafolio_ofertas.csv: 66 recomendaciones trazadas a señales NILM y portafolio EPM 6+2.\n"
        "- 03_escenarios_el_nino.csv: Simulación contrafactual Conservador/Base/Ambicioso con IC 90 %, Guatapé y CO₂.\n"
        "- 04_campana_notificaciones_app.csv: Campaña App EPM programada 1h antes del pico personal 24h.\n"
        "- 05_EnergiQ_Resultados_Consolidados.xlsx: Libro Excel multi-hoja con formato ejecutivo.\n"
        "- 06_audit_epm.json: Auditoría de ingesta, política híbrida 'Cancelada' y conciliación 0,995.\n"
        "- 07_reporte_epm_jurados.html: Notebook reproducible de 9 fases ejecutado sobre epm_real.\n"
        "- fichas_cliente_ejemplo/Ficha_Hogar_H16_RiesgoAlto_CREG.pdf: Ficha imprimible hogar riesgo alto (>110 %).\n"
        "- fichas_cliente_ejemplo/Ficha_Hogar_H14_Eficiente_Estable.pdf: Ficha imprimible hogar eficiente de contraste.\n"
    )

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.writestr("LEEME_ENTREGABLES.txt", readme_txt.encode("utf-8"))
        zf.write(OUTPUTS_DIR / "tabla_ice_hogares.csv", "01_tabla_ice_hogares.csv")
        zf.write(OUTPUTS_DIR / "portafolio.csv", "02_portafolio_ofertas.csv")
        zf.write(OUTPUTS_DIR / "escenarios_el_nino.csv", "03_escenarios_el_nino.csv")
        zf.writestr(
            "04_campana_notificaciones_app.csv",
            ("\ufeff" + ctx.campaign_csv_text).encode("utf-8"),
        )
        zf.write(excel_path, "05_EnergiQ_Resultados_Consolidados.xlsx")
        zf.write(OUTPUTS_DIR / "audit_epm.json", "06_audit_epm.json")
        jury_html = OUTPUTS_DIR / "reporte_epm_jurados.html"
        if jury_html.exists():
            zf.write(jury_html, "07_reporte_epm_jurados.html")
        for pdf_file in sorted(fichas_dir.glob("*.pdf")):
            zf.write(pdf_file, f"fichas_cliente_ejemplo/{pdf_file.name}")

    with zipfile.ZipFile(zip_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"Corrupt ZIP entry detected: {bad}")
        return zf.namelist()


def render_preview_pngs(pdf_paths: list[Path], preview_dir: Path) -> None:
    """Render PDF pages to PNG previews using pypdfium2 for visual QA."""
    import pypdfium2 as pdfium

    preview_dir.mkdir(parents=True, exist_ok=True)
    for pdf_path in pdf_paths:
        if not pdf_path.exists():
            continue
        doc = pdfium.PdfDocument(str(pdf_path))
        stem = pdf_path.stem
        for idx in range(len(doc)):
            page = doc[idx]
            bitmap = page.render(scale=1.6)
            pil_img = bitmap.to_pil()
            pil_img.save(preview_dir / f"{stem}_p{idx + 1:02d}.png")
        doc.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build EnergiQ EPM 2026 submission documents.")
    parser.add_argument("--out-dir", type=Path, default=OUTPUTS_DIR / "entrega_epm")
    parser.add_argument(
        "--capture-app",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Capture live app screenshots and @media print household PDFs.",
    )
    parser.add_argument(
        "--preview-pngs",
        action="store_true",
        help="Render PDF pages to _preview/ PNGs for visual QA.",
    )
    args = parser.parse_args()

    out_dir: Path = args.out_dir if args.out_dir.is_absolute() else REPO_ROOT / args.out_dir
    assets_dir = out_dir / "_assets"
    fichas_dir = assets_dir / "fichas"
    out_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    ctx = load_context()
    ctx.charts_svg = build_charts_svg(ctx)
    ctx.screenshots_b64 = capture_live_app_assets(
        assets_dir, fichas_dir, capture_app=args.capture_app
    )

    pdf1 = out_dir / "01_EnergiQ_Presentacion_Ejecutiva_Tecnica.pdf"
    pdf2 = out_dir / "02_EnergiQ_Declaracion_IA_Privacidad_y_Licencias.pdf"
    pdf3 = out_dir / "03_EnergiQ_Dossier_Metodologico_Resultados_y_Fase2.pdf"
    pdf4 = out_dir / "04_EnergiQ_Manual_Arquitectura_y_Guia_Evaluacion.pdf"
    zip5 = out_dir / "05_EnergiQ_Entregables_Ejecutados_EPM.zip"
    excel_tmp = assets_dir / "05_EnergiQ_Resultados_Consolidados.xlsx"
    desc_path = out_dir / "descripcion_plataforma.txt"

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = _launch_chrome_browser(p)
        try:
            render_html_to_pdf(browser, build_doc1_html(ctx), pdf1, is_slides=True)
            render_html_to_pdf(
                browser,
                build_doc2_html(ctx),
                pdf2,
                is_slides=False,
                header_title="Declaración IA, Privacidad y Licencias (Sec. 13 y 15)",
            )
            render_html_to_pdf(
                browser,
                build_doc3_html(ctx),
                pdf3,
                is_slides=False,
                header_title="Dossier Metodológico, Resultados epm_real y Fase 2",
            )
            render_html_to_pdf(
                browser,
                build_doc4_html(ctx),
                pdf4,
                is_slides=False,
                header_title="Manual de Arquitectura y Guía de Evaluación",
            )
        finally:
            browser.close()

    build_excel_workbook(ctx, excel_tmp)
    zip_members = package_deliverables_zip(ctx, zip5, excel_tmp, fichas_dir)

    desc_text = build_platform_description(ctx)
    desc_path.write_text(desc_text, encoding="utf-8")

    # Verify page counts via pypdfium2
    import pypdfium2 as pdfium

    doc1_pdf = pdfium.PdfDocument(str(pdf1))
    doc1_pages = len(doc1_pdf)
    doc1_pdf.close()
    if doc1_pages != 12:
        raise RuntimeError(f"Doc 1 must have exactly 12 slides/pages, got {doc1_pages}")

    if args.preview_pngs:
        all_pdfs = [pdf1, pdf2, pdf3, pdf4] + sorted(fichas_dir.glob("*.pdf"))
        render_preview_pngs(all_pdfs, out_dir / "_preview")
    else:
        shutil.rmtree(assets_dir, ignore_errors=True)
        shutil.rmtree(out_dir / "_preview", ignore_errors=True)

    for path in (pdf1, pdf2, pdf3, pdf4, zip5, desc_path):
        size_kb = path.stat().st_size / 1024
        print(f"OK  {path.name:58s} {size_kb:8.1f} KB")
    print(f"Doc 1 pages: {doc1_pages} | Form description chars: {len(desc_text)}/3000")
    print(f"ZIP entries ({len(zip_members)}): {', '.join(zip_members)}")


if __name__ == "__main__":
    main()
