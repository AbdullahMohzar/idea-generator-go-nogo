from __future__ import annotations

import hashlib
import os
from pathlib import Path

import yaml


def load_registry(
    *,
    rubrics_dir: str | Path | None = None,
    config_dir: str | Path | None = None,
) -> dict[str, object]:
    resolved_file = Path(__file__).resolve()
    repo_root = resolved_file.parents[3] if len(resolved_file.parents) > 3 else Path("/app")
    r_dir = Path(rubrics_dir or os.getenv("RUBRICS_DIR") or (repo_root / "rubrics"))
    c_dir = Path(config_dir or os.getenv("CONFIG_DIR") or (repo_root / "config"))

    rubrics: list[dict[str, object]] = []
    if r_dir.exists():
        for p in sorted(r_dir.glob("*.yaml")):
            raw_bytes = p.read_bytes()
            data = yaml.safe_load(raw_bytes.decode("utf-8"))
            rubrics.append(
                {
                    "file": p.name,
                    "dimension": data.get("dimension"),
                    "version": data.get("version"),
                    "sha256": hashlib.sha256(raw_bytes).hexdigest()[:12],
                }
            )

    configs: list[dict[str, object]] = []
    if c_dir.exists():
        for p in sorted(c_dir.glob("*.yaml")):
            raw_bytes = p.read_bytes()
            configs.append(
                {
                    "file": p.name,
                    "sha256": hashlib.sha256(raw_bytes).hexdigest()[:12],
                }
            )

    return {"rubrics": rubrics, "configs": configs}
