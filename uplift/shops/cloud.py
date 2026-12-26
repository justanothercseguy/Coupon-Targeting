"""Optional cloud copy of the private folder (accounts, added shops, plans, results).

Free hosts such as Render's free plan wipe the server's files on every restart, so when
SUPABASE_URL and SUPABASE_SERVICE_KEY are set, every file the service writes under the
private folder is also uploaded to a private Supabase Storage bucket, and on start-up the
bucket is downloaded back into the folder. Without those settings nothing here runs and
the folder on disk is the only copy (the normal case on a laptop).

Uses Supabase Storage's REST API with the standard library only. The service key is read
from the environment on the server; it is never sent to the browser or written to disk.
"""
from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

log = logging.getLogger("uplift.cloud")
TIMEOUT = 30
# Uploads are allowed only after this process has restored the bucket. If the restore
# failed (e.g. a paused Supabase project), the server runs on its local files, and a
# nearly empty accounts file must never overwrite the good copy in the bucket.
_restored = False


def enabled() -> bool:
    return bool(os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SERVICE_KEY"))


def _bucket() -> str:
    return os.environ.get("SUPABASE_BUCKET", "uplift-private")


def _request(method: str, path: str, body: bytes | None = None, content_type: str = "application/json",
             extra: dict | None = None) -> bytes:
    """One call to Supabase Storage. Replaced in tests by an in-memory fake."""
    url = os.environ["SUPABASE_URL"].rstrip("/") + "/storage/v1/" + path
    key = os.environ["SUPABASE_SERVICE_KEY"]
    # New secret keys (sb_secret_...) go only in the apikey header; legacy service_role keys
    # are JWTs and also go in Authorization.
    headers = {"apikey": key, "Content-Type": content_type, **(extra or {})}
    if not key.startswith("sb_"):
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read()


def _quote(rel: str) -> str:
    return urllib.parse.quote(rel, safe="/")


def ensure_bucket() -> None:
    """Create the private bucket if it doesn't exist yet (so there's nothing to click in Supabase)."""
    try:
        _request("POST", "bucket", json.dumps({"id": _bucket(), "name": _bucket(), "public": False}).encode())
    except urllib.error.HTTPError as e:
        if e.code not in (400, 409):   # already exists
            raise


def _list(prefix: str) -> list[str]:
    """Every file path under `prefix` in the bucket (the API lists one folder level at a time)."""
    out, offset = [], 0
    while True:
        body = json.dumps({"prefix": prefix, "limit": 1000, "offset": offset}).encode()
        items = json.loads(_request("POST", f"object/list/{_bucket()}", body))
        for it in items:
            path = f"{prefix}/{it['name']}" if prefix else it["name"]
            if it.get("id") is None:          # a folder
                out += _list(path)
            else:
                out.append(path)
        if len(items) < 1000:
            return out
        offset += 1000


def pull(root: Path) -> int:
    """Download the whole bucket into `root`. Returns the number of files."""
    global _restored
    if not enabled():
        return 0
    root = Path(root)
    try:
        ensure_bucket()
        files = _list("")
    except Exception:                          # e.g. the Supabase project is paused: start anyway
        log.exception("couldn't reach Supabase; starting with the files on disk only")
        return 0
    for rel in files:
        target = root / rel
        if root.resolve() not in target.resolve().parents:
            continue                           # never write outside the folder
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_request("GET", f"object/{_bucket()}/{_quote(rel)}"))
    _restored = True
    log.info("pulled %d files from Supabase", len(files))
    return len(files)


def push(root: Path, *paths: Path) -> None:
    """Upload files (or every file under folders) from `root` to the bucket."""
    if not enabled():
        return
    if not _restored:
        log.warning("not uploading: the bucket wasn't restored at start-up, so it keeps its last good copy")
        return
    root = Path(root)
    for p in paths:
        p = Path(p)
        for f in ([p] if p.is_file() else sorted(x for x in p.rglob("*") if x.is_file()) if p.exists() else []):
            if f.suffix == ".tmp":
                continue
            rel = f.relative_to(root).as_posix()
            try:
                _request("POST", f"object/{_bucket()}/{_quote(rel)}", f.read_bytes(),
                         "application/octet-stream", {"x-upsert": "true"})
            except Exception:                  # keep serving; the local copy is still there
                log.exception("couldn't upload %s to Supabase", rel)


def remove(root: Path, *paths: Path) -> None:
    """Delete files (or everything under folders) from the bucket."""
    if not enabled() or not _restored:
        return
    root = Path(root)
    rels = []
    for p in paths:
        rel = Path(p).relative_to(root).as_posix()
        try:
            rels += [x for x in _list(rel)] or [rel]
        except Exception:
            rels.append(rel)
    if rels:
        try:
            _request("DELETE", f"object/{_bucket()}", json.dumps({"prefixes": rels}).encode())
        except Exception:
            log.exception("couldn't delete %d files from Supabase", len(rels))
