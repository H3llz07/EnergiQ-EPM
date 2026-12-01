"""Offline PDF extractor helper (uses local opendataloader-pdf when EPM provides PDF annexes)."""

import sys
from pathlib import Path


def main() -> None:
    if len(sys.argv) < 2:
        print("Uso: uv run python scripts/extract_epm_pdf.py <ruta_al_pdf> [directorio_salida]")
        raise SystemExit(1)

    pdf_path = Path(sys.argv[1])
    out_dir = Path(sys.argv[2]) if len(sys.argv) >= 3 else Path("data/interim/pdf_extracts")
    if not pdf_path.exists():
        print(f"Archivo PDF no encontrado: {pdf_path}")
        raise SystemExit(1)

    try:
        import opendataloader_pdf
    except ImportError:
        print(
            "El paquete opcional 'opendataloader-pdf' no está instalado. "
            "Instálalo localmente con: uv pip install opendataloader-pdf (requiere Java 11+)."
        )
        raise SystemExit(1)

    out_dir.mkdir(parents=True, exist_ok=True)
    opendataloader_pdf.convert(
        input_path=str(pdf_path),
        output_dir=str(out_dir),
        format="markdown,json",
    )
    print(f"Extracción local completada en {out_dir}")


if __name__ == "__main__":
    main()
