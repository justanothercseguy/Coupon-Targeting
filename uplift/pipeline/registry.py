"""A small model registry: versioned model files + config + metrics + a manifest.

Layout (folder-based to start, as the brief suggests; the same interface can later be
backed by Postgres without changing callers):

    models/registry/
        manifest.json                     every version, newest last, + the "production" pointer
        <model_name>/v<k>/model.joblib    the fitted model object
        <model_name>/v<k>/card.json       config, tuned params, metrics, data info, git commit

Why a manifest + immutable version folders: a version is never overwritten, so any
number reported anywhere can be traced to the exact files that produced it, and
"rolling back" is just moving the production pointer.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import joblib

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DIR = ROOT / "models" / "registry"


def _git_commit() -> str | None:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                                       text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return None


class Registry:
    def __init__(self, root: Path | str = DEFAULT_DIR):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.root / "manifest.json"

    # -- manifest -------------------------------------------------------------
    def manifest(self) -> dict:
        if self.manifest_path.exists():
            return json.loads(self.manifest_path.read_text())
        return {"versions": [], "production": None}

    def _save_manifest(self, m: dict) -> None:
        tmp = self.manifest_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(m, indent=2))
        tmp.replace(self.manifest_path)

    # -- write ----------------------------------------------------------------
    def register(self, name: str, model, card: dict, promote: bool = False) -> str:
        m = self.manifest()
        version = 1 + sum(1 for v in m["versions"] if v["name"] == name)
        ref = f"{name}/v{version}"
        folder = self.root / ref
        folder.mkdir(parents=True, exist_ok=False)  # never overwrite a version
        joblib.dump(model, folder / "model.joblib")
        card = {**card, "name": name, "version": version, "ref": ref,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "git_commit": _git_commit()}
        (folder / "card.json").write_text(json.dumps(card, indent=2))
        m["versions"].append({"ref": ref, "name": name, "version": version,
                              "created_at": card["created_at"],
                              "headline": card.get("metrics", {}).get("headline")})
        if promote:
            m["production"] = ref
        self._save_manifest(m)
        return ref

    def promote(self, ref: str) -> None:
        m = self.manifest()
        if ref not in {v["ref"] for v in m["versions"]}:
            raise KeyError(ref)
        m["production"] = ref
        self._save_manifest(m)

    # -- read -----------------------------------------------------------------
    def production_ref(self) -> str:
        ref = self.manifest()["production"]
        if ref is None:
            raise LookupError("no production model registered")
        return ref

    def load(self, ref: str | None = None):
        ref = ref or self.production_ref()
        folder = self.root / ref
        return joblib.load(folder / "model.joblib"), json.loads((folder / "card.json").read_text())
