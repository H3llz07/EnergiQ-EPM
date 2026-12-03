"""Startup artifact bootstrapper for Render Secret File epm_real deployments."""

import base64
import binascii
import io
import json
import sys
import tarfile
from pathlib import Path

from apps.api.config import ApiSettings, settings
from energiq.contracts import ARTIFACT_FILES

ALLOWED_BUNDLE_FILES: frozenset[str] = frozenset(
    {*ARTIFACT_FILES.values(), "raw_audit_report.json"}
)


def _read_audit_mode(data_path: Path) -> str | None:
    audit_path = data_path / ARTIFACT_FILES["audit_metrics"]
    if not audit_path.is_file():
        return None
    payload = json.loads(audit_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object in {audit_path}")
    mode = payload.get("dataset_mode")
    return str(mode) if mode is not None else None


def extract_artifacts_bundle(secret_file: Path, data_path: Path) -> list[str]:
    """Decode a base64 .tar.gz bundle of processed artifacts safely into data_path."""
    raw_b64 = "".join(secret_file.read_text(encoding="utf-8").split())
    if not raw_b64:
        raise ValueError(f"Artifacts secret file is empty: {secret_file}")

    try:
        archive_bytes = base64.b64decode(raw_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"Invalid base64 payload in {secret_file}: {exc}") from exc

    data_path.mkdir(parents=True, exist_ok=True)
    extracted: list[str] = []

    with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz") as tf:
        members = tf.getmembers()
        for member in members:
            clean_name = member.name.lstrip("./")
            if (
                not member.isfile()
                or "/" in clean_name
                or "\\" in clean_name
                or clean_name in ("", ".", "..")
                or clean_name not in ALLOWED_BUNDLE_FILES
            ):
                raise ValueError(f"Disallowed tar entry in artifacts bundle: {member.name!r}")

        for member in members:
            clean_name = member.name.lstrip("./")
            src = tf.extractfile(member)
            if src is None:
                raise ValueError(f"Unable to read tar member: {member.name!r}")
            target = data_path / clean_name
            target.write_bytes(src.read())
            extracted.append(clean_name)

    missing = [name for name in ARTIFACT_FILES.values() if not (data_path / name).is_file()]
    if missing:
        raise ValueError(f"Artifacts bundle missing required files: {', '.join(missing)}")

    return sorted(extracted)


def bootstrap_epm_artifacts(api_settings: ApiSettings | None = None) -> str:
    """Ensure DATA_PATH holds valid epm_real artifacts when DATASET_MODE=epm_real."""
    cfg = api_settings or settings
    if cfg.DATASET_MODE != "epm_real":
        return "skipped:synthetic_demo"

    if cfg.ARTIFACTS_SECRET_FILE.is_file():
        extracted = extract_artifacts_bundle(cfg.ARTIFACTS_SECRET_FILE, cfg.DATA_PATH)
        mode = _read_audit_mode(cfg.DATA_PATH)
        if mode != "epm_real":
            raise ValueError(
                f"Expected dataset_mode='epm_real' after extracting {cfg.ARTIFACTS_SECRET_FILE}, "
                f"got {mode!r}."
            )
        return f"extracted:{len(extracted)}"

    existing_mode = _read_audit_mode(cfg.DATA_PATH)
    if existing_mode == "epm_real":
        missing = [name for name in ARTIFACT_FILES.values() if not (cfg.DATA_PATH / name).is_file()]
        if not missing:
            return "existing:epm_real"

    raise FileNotFoundError(
        "DATASET_MODE=epm_real requires either ARTIFACTS_SECRET_FILE "
        f"({cfg.ARTIFACTS_SECRET_FILE}) or pre-populated epm_real artifacts in {cfg.DATA_PATH}."
    )


def main() -> int:
    try:
        status = bootstrap_epm_artifacts()
    except (FileNotFoundError, ValueError, json.JSONDecodeError, tarfile.TarError) as exc:
        print(f"[energiq-api] Bootstrap error: {exc}", file=sys.stderr)
        return 1
    print(f"[energiq-api] Bootstrap status: {status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
