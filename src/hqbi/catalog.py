"""Resolve CMS Provider Data Catalog datasets and download their CSVs (BUILD_SPEC §3.1).

Resolution rule: fetch the dataset by id and assert its title passes the checks in
config/datasets.yml (case-insensitive: contains every required token, none of the rejected ones).
On a 404 or a title mismatch, search the whole catalog by title; exactly one match is required,
otherwise fail loudly. Every resolution and download is recorded in data/manifest.json.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import zipfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

from hqbi.config import MANIFEST_PATH, RAW_DIR, REPO_ROOT, datasets_config, settings
from hqbi.reader import layout_of, read_rows

# data.cms.gov answers HTTP 403 to browser-style User-Agent strings and 200 to the library default,
# so the session keeps python-requests' own User-Agent.
SESSION = requests.Session()
TIMEOUT = (15, 600)


@dataclass
class Resolution:
    key: str
    id: str
    title: str
    modified: str
    released: str | None
    download_url: str
    resolved_by: str  # "id" | "title_search"


def title_passes(title: str, must: list[str], must_not: list[str]) -> bool:
    t = title.casefold()
    return all(m.casefold() in t for m in must) and not any(n.casefold() in t for n in must_not)


def header_diff(actual: list[str], expected: list[str]) -> list[str]:
    """Human-readable differences between a live header and the configured one; empty when equal."""
    if actual == expected:
        return []
    out = []
    missing = [c for c in expected if c not in actual]
    extra = [c for c in actual if c not in expected]
    if missing:
        out.append(f"missing: {missing}")
    if extra:
        out.append(f"unexpected: {extra}")
    if not missing and not extra:
        out.append("same columns, different order")
    return out


def program_fy_from_filename(filename: str, pattern: str) -> int:
    m = re.search(pattern, filename)
    if not m:
        raise SystemExit(f"cannot parse the program fiscal year from {filename!r} with /{pattern}/")
    return int(m.group(1))


def fetch_item(api_base: str, dataset_id: str) -> dict | None:
    r = SESSION.get(f"{api_base}/metastore/schemas/dataset/items/{dataset_id}", timeout=TIMEOUT)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json()


def fetch_catalog(api_base: str) -> list[dict]:
    r = SESSION.get(f"{api_base}/metastore/schemas/dataset/items", timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def csv_distribution_url(item: dict) -> str:
    for dist in item.get("distribution", []):
        url = dist.get("downloadURL", "")
        if url.lower().endswith(".csv") or dist.get("mediaType") == "text/csv":
            return url
    raise SystemExit(f"{item.get('identifier')}: metadata has no CSV distribution")


def resolve(key: str, cfg: dict) -> Resolution:
    ds = cfg["datasets"][key]
    must = list(ds["title_must_contain"])
    must_not = list(cfg.get("title_must_not_contain", [])) + list(ds.get("title_must_not_contain", []))
    api = cfg["api_base"]

    item = fetch_item(api, ds["id"])
    if item is not None and title_passes(item["title"], must, must_not):
        return Resolution(key, item["identifier"], item["title"], item["modified"], item.get("released"),
                          csv_distribution_url(item), "id")

    reason = "404" if item is None else f"title {item['title']!r} fails the title check"
    print(f"WARNING {key}: id {ds['id']} -> {reason}; searching the catalog by title", file=sys.stderr)
    candidates = [i for i in fetch_catalog(api) if title_passes(i.get("title", ""), must, must_not)]
    if len(candidates) != 1:
        listing = "\n".join(f"  {c['identifier']}  {c['title']}" for c in candidates) or "  (none)"
        raise SystemExit(f"{key}: catalog search found {len(candidates)} candidates, need exactly 1:\n{listing}")
    c = candidates[0]
    print(f"WARNING {key}: resolved by title search to {c['identifier']} {c['title']!r}; record this in docs/DEVIATIONS.md",
          file=sys.stderr)
    return Resolution(key, c["identifier"], c["title"], c["modified"], c.get("released"),
                      csv_distribution_url(c), "title_search")


def sha256_of(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    n = 0
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
            n += len(chunk)
    return h.hexdigest(), n


def csv_shape(path: Path, layout: dict | None = None) -> tuple[list[str], int, int]:
    """Header, data-row count and count of rows whose width differs from the header, under the layout."""
    it = read_rows(path, layout)
    header = next(it)
    rows = ragged = 0
    for row in it:
        rows += 1
        if len(row) != len(header):
            ragged += 1
    return header, rows, ragged


def _fetch(key: str, url: str, dest: Path) -> None:
    """Stream a URL to dest through a .part file; a short body is refused."""
    tmp = dest.with_name(dest.name + ".part")
    with SESSION.get(url, stream=True, timeout=TIMEOUT) as r:
        r.raise_for_status()
        # Content-Length is only comparable when the body is not transfer-encoded.
        expected = int(r.headers.get("Content-Length") or 0) if not r.headers.get("Content-Encoding") else 0
        written = 0
        with tmp.open("wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
                written += len(chunk)
    if expected and written != expected:
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"{key}: short download, {written} of {expected} bytes")
    tmp.replace(dest)


def download(res: Resolution, force: bool = False) -> tuple[Path, bool]:
    """Fetch the CSV to data/raw/<key>/<modified>/<file>; reuse an existing file unless force."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", res.modified or ""):
        raise SystemExit(f"{res.key}: unexpected 'modified' value {res.modified!r} in the catalog metadata")
    filename = Path(urlparse(res.download_url).path).name
    if not filename or not filename.lower().endswith(".csv"):
        raise SystemExit(f"{res.key}: download URL does not name a CSV file: {res.download_url}")
    dest = RAW_DIR / res.key / res.modified / filename
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not force:
        return dest, False
    _fetch(res.key, res.download_url, dest)
    return dest, True


def resolve_direct(key: str, ds: dict) -> Resolution:
    """A file published outside the catalog (BUILD_SPEC §3.2): fetched by URL, dated from Last-Modified."""
    url = ds["url"]
    r = SESSION.head(url, allow_redirects=True, timeout=TIMEOUT)
    r.raise_for_status()
    lm = r.headers.get("Last-Modified")
    if not lm:
        raise SystemExit(f"{key}: {url} sends no Last-Modified header, so the file cannot be dated; record the date by hand in DEVIATIONS and add 'modified' to the dataset config")
    modified = parsedate_to_datetime(lm).astimezone(timezone.utc).strftime("%Y-%m-%d")
    return Resolution(key, ds.get("id") or key, ds["verified_title"], modified, None, url, "direct_url")


def resolve_archive(key: str, ds: dict) -> Resolution:
    """A dated snapshot ZIP of the Provider Data Catalog archive (BUILD_SPEC §12 Phase 7, D58). The configured URL
    must appear exactly once in the archive listing; the listing's entry gives the snapshot date, which dates the
    download (the ZIP's own Last-Modified is the date CMS last regenerated it, not the snapshot), and its name is
    checked against title_must_contain like a catalog title."""
    url = ds["url"]
    r = SESSION.get(ds["archive_listing"], timeout=TIMEOUT)
    r.raise_for_status()
    body = r.json()
    entries = body.get("data") if isinstance(body, dict) else None
    if not isinstance(entries, list):
        raise SystemExit(f"{key}: archive listing {ds['archive_listing']} is not an object with a 'data' list")
    path = urlparse(url).path
    hits = [e for e in entries if urlparse(urljoin(url, str(e.get("url", "")))).path == path]
    if len(hits) != 1:
        listed = "\n".join(f"  {e.get('date')}  {e.get('name')}  {e.get('url')}" for e in entries[:12])
        raise SystemExit(f"{key}: {url} appears {len(hits)} times in the archive listing {ds['archive_listing']}; "
                         f"the listing starts:\n{listed}")
    entry = hits[0]
    name = str(entry.get("name", ""))
    if not title_passes(name, ds.get("title_must_contain", []), ds.get("title_must_not_contain", [])):
        raise SystemExit(f"{key}: archive entry {name!r} does not pass title_must_contain {ds.get('title_must_contain')} "
                         f"and title_must_not_contain {ds.get('title_must_not_contain', [])}")
    snapshot = str(entry.get("date", ""))[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", snapshot):
        raise SystemExit(f"{key}: archive entry {name!r} carries no usable snapshot date ({entry.get('date')!r})")
    return Resolution(key, ds.get("id") or key, name, snapshot, None, url, "pdc_archive")


def download_archive(res: Resolution, member: str, force: bool = False) -> tuple[Path, Path, bool]:
    """Fetch a ZIP to data/raw/<key>/<modified>/ and extract exactly the named member next to it.
    Returns (zip path, member path, fetched). The member name must match one entry exactly; the member is
    written under its own base name only (no paths from the archive are trusted)."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", res.modified or ""):
        raise SystemExit(f"{res.key}: unexpected 'modified' value {res.modified!r}")
    zip_name = Path(urlparse(res.download_url).path).name
    if not zip_name.lower().endswith(".zip"):
        raise SystemExit(f"{res.key}: download URL does not name a ZIP file: {res.download_url}")
    dest_dir = RAW_DIR / res.key / res.modified
    dest_dir.mkdir(parents=True, exist_ok=True)
    zip_path = dest_dir / zip_name
    member_path = dest_dir / Path(member).name
    if zip_path.exists() and member_path.exists() and not force:
        return zip_path, member_path, False
    if not zip_path.exists() or force:
        _fetch(res.key, res.download_url, zip_path)
    try:
        with zipfile.ZipFile(zip_path) as z:
            names = z.namelist()
            if member not in names:
                listing = "\n".join(f"  {n}" for n in names)
                raise SystemExit(f"{res.key}: member {member!r} is not in {zip_name}; it holds:\n{listing}")
            data = z.read(member)
    except zipfile.BadZipFile as exc:
        zip_path.unlink(missing_ok=True)   # never keep a bad download to be reused on the next run
        raise SystemExit(f"{res.key}: {zip_name} is not a readable ZIP ({exc}); it was removed, run again (or with --force)") from exc
    tmp = member_path.with_name(member_path.name + ".part")
    tmp.write_bytes(data)
    tmp.replace(member_path)
    return zip_path, member_path, True


def load_manifest() -> dict:
    if MANIFEST_PATH.exists():
        with MANIFEST_PATH.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    return {"datasets": {}}


def default_keys(cfg: dict, st: dict) -> list[str]:
    phase = int(st.get("pipeline_phase", 1))
    return [k for k, d in cfg["datasets"].items() if d.get("required") and int(d.get("phase", 99)) <= phase]


def write_manifest(cfg: dict, entries: dict) -> None:
    manifest = {"api_base": cfg["api_base"], "datasets": dict(sorted(entries.items()))}
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST_PATH.open("w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2, sort_keys=True)
        fh.write("\n")


def ingest(keys: list[str] | None = None, force: bool = False) -> dict:
    cfg = datasets_config()
    st = settings()
    explicit = bool(keys)
    keys = keys or default_keys(cfg, st)
    unknown = [k for k in keys if k not in cfg["datasets"]]
    if unknown:
        raise SystemExit(f"unknown dataset key(s): {unknown}; known: {sorted(cfg['datasets'])}")
    if explicit:
        phase = int(st.get("pipeline_phase", 1))
        for k in keys:
            if int(cfg["datasets"][k].get("phase", 99)) > phase:
                print(f"NOTE {k}: phase {cfg['datasets'][k]['phase']} dataset fetched ahead of settings.pipeline_phase={phase}",
                      file=sys.stderr)

    manifest = load_manifest()
    entries = manifest.get("datasets", {})
    for key in keys:
        ds = cfg["datasets"][key]
        extra: dict = {}
        if ds.get("source") in ("cms_zip", "pdc_archive"):   # a ZIP: fixed URL, one named member, dated by header or by snapshot
            res = resolve_direct(key, ds) if ds["source"] == "cms_zip" else resolve_archive(key, ds)
            zip_path, path, fetched = download_archive(res, ds["zip_member"], force)
            zsha, zbytes = sha256_of(zip_path)
            extra = {"source": ds["source"], "source_page": ds.get("source_page"), "archive": zip_path.relative_to(REPO_ROOT).as_posix(),
                     "archive_sha256": zsha, "archive_bytes": zbytes, "zip_member": ds["zip_member"], "layout": layout_of(ds.get("layout"))}
        else:
            res = resolve(key, cfg)
            path, fetched = download(res, force)
        sha, nbytes = sha256_of(path)
        old = entries.get(key)
        if not fetched and old and old.get("modified") == res.modified and old.get("sha256") != sha:
            print(f"WARNING {key}: {path.name} on disk differs from the hash recorded for the same "
                  f"'modified' date; re-run with --force to fetch it again", file=sys.stderr)
        header, rows, ragged = csv_shape(path, extra.get("layout"))
        entry = {
            **asdict(res),
            **extra,
            "file": path.relative_to(REPO_ROOT).as_posix(),
            "bytes": nbytes,
            "sha256": sha,
            "rows": rows,
            "columns": len(header),
            "header": header,
            "ragged_rows": ragged,
        }
        if ds.get("program_fy_regex"):
            entry["program_fy"] = program_fy_from_filename(path.name, ds["program_fy_regex"])
        entry["downloaded_at"] = (
            old["downloaded_at"] if old and old.get("sha256") == sha and old.get("downloaded_at")
            else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        diff = header_diff(header, ds["expected_headers"])
        for line in diff:
            print(f"WARNING {key}: header differs from config/datasets.yml: {line}", file=sys.stderr)
        entries[key] = entry
        write_manifest(cfg, entries)   # after every key, so an error on a later key loses nothing
        status = "downloaded" if fetched else "reused"
        fy = f" FY{entry['program_fy']}" if "program_fy" in entry else ""
        print(f"{key:10s} {entry['id']}  {entry['title']!r} modified {entry['modified']}{fy}  "
              f"{rows} rows x {len(header)} cols  {status}  [{res.resolved_by}]")

    print(f"wrote {MANIFEST_PATH.relative_to(REPO_ROOT)}")
    return load_manifest()
