"""Pack processed epm_real artifacts into a gitignored base64 bundle for Render Secret Files."""

import base64
import io
import json
import tarfile
from pathlib import Path

import typer

from energiq.contracts import ARTIFACT_FILES

OPTIONAL_BUNDLE_FILES = ("raw_audit_report.json",)


def build_render_secret_bundle(
    processed_dir: Path = Path("data/processed"),
    output_file: Path = Path("outputs/entrega_epm/epm_artifacts.tar.gz.b64"),
) -> dict[str, object]:
    """Validate epm_real processed artifacts and encode them as a compact base64 tar.gz."""
    audit_path = processed_dir / ARTIFACT_FILES["audit_metrics"]
    if not audit_path.is_file():
        raise FileNotFoundError(f"Missing {audit_path}. Run the epm_real pipeline first.")

    audit_payload = json.loads(audit_path.read_text(encoding="utf-8"))
    if audit_payload.get("dataset_mode") != "epm_real":
        raise ValueError(
            f"Expected dataset_mode='epm_real' in {audit_path}, "
            f"got {audit_payload.get('dataset_mode')!r}."
        )

    files_to_pack: list[Path] = []
    for filename in sorted(ARTIFACT_FILES.values()):
        candidate = processed_dir / filename
        if not candidate.is_file():
            raise FileNotFoundError(f"Missing required processed artifact: {candidate}")
        files_to_pack.append(candidate)

    for opt_name in OPTIONAL_BUNDLE_FILES:
        opt_path = processed_dir / opt_name
        if opt_path.is_file():
            files_to_pack.append(opt_path)

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for file_path in files_to_pack:
            info = tf.gettarinfo(str(file_path), arcname=file_path.name)
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            info.mtime = 0
            with file_path.open("rb") as fh:
                tf.addfile(info, fh)

    b64_text = base64.b64encode(buf.getvalue()).decode("ascii")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(b64_text + "\n", encoding="utf-8")

    return {
        "dataset_mode": "epm_real",
        "files": [p.name for p in files_to_pack],
        "tar_gz_bytes": len(buf.getvalue()),
        "base64_bytes": len(b64_text),
        "output_file": str(output_file),
    }


def main(
    processed_dir: Path = typer.Option(Path("data/processed"), help="Directorio de artefactos."),
    output_file: Path = typer.Option(
        Path("outputs/entrega_epm/epm_artifacts.tar.gz.b64"),
        help="Archivo de salida base64 (ignorado por Git).",
    ),
) -> None:
    meta = build_render_secret_bundle(processed_dir=processed_dir, output_file=output_file)
    typer.echo(json.dumps(meta, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    typer.run(main)
