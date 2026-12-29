"""Offline checks of the catalog resolution and download paths with a fake HTTP session.

The CSV bodies below are synthetic unit-test edge cases (BUILD_SPEC §0 rule 5): two or three
rows that exist only to exercise a BOM, a ragged row, a 404 and a short download. They never
reach data/ or the database.
"""

from __future__ import annotations

import json

import pytest
import requests

from hqbi import catalog

API = "https://example.invalid/api/1"
CFG = {
    "api_base": API,
    "title_must_not_contain": ["State", "National"],
    "datasets": {
        "demo": {
            "id": "good-id",
            "title_must_contain": ["Demo File", "Hospital"],
            "expected_headers": ["Facility ID", "Score"],
        }
    },
}


class FakeResponse:
    def __init__(self, status=200, payload=None, body=b"", headers=None):
        self.status_code = status
        self._payload = payload
        self._body = body
        self.headers = headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload

    def iter_content(self, _size):
        yield self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeSession:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, **_kw):
        self.calls.append(url)
        if url in self.routes:
            return self.routes[url]
        return FakeResponse(status=404)

    def head(self, url, **_kw):
        self.calls.append("HEAD " + url)
        if url in self.routes:
            return self.routes[url]
        return FakeResponse(status=404)


def item(identifier, title, url="https://example.invalid/files/Demo_File.csv"):
    return {"identifier": identifier, "title": title, "modified": "2026-01-01",
            "distribution": [{"downloadURL": url, "mediaType": "text/csv"}]}


def test_resolve_by_id_when_title_passes(monkeypatch):
    session = FakeSession({f"{API}/metastore/schemas/dataset/items/good-id": FakeResponse(payload=item("good-id", "Demo File - Hospital"))})
    monkeypatch.setattr(catalog, "SESSION", session)
    res = catalog.resolve("demo", CFG)
    assert (res.id, res.resolved_by) == ("good-id", "id")
    assert len(session.calls) == 1


def test_resolve_falls_back_to_unique_title_match(monkeypatch, capsys):
    routes = {
        f"{API}/metastore/schemas/dataset/items/good-id": FakeResponse(payload=item("good-id", "Demo File - State")),
        f"{API}/metastore/schemas/dataset/items": FakeResponse(payload=[
            item("other-1", "Demo File - National"),
            item("other-2", "Demo File - Hospital"),
            item("other-3", "Something Else"),
        ]),
    }
    monkeypatch.setattr(catalog, "SESSION", FakeSession(routes))
    res = catalog.resolve("demo", CFG)
    assert (res.id, res.resolved_by) == ("other-2", "title_search")
    assert "DEVIATIONS" in capsys.readouterr().err


def test_resolve_fails_loudly_on_404_with_two_candidates(monkeypatch):
    routes = {
        f"{API}/metastore/schemas/dataset/items": FakeResponse(payload=[
            item("a", "Demo File - Hospital"), item("b", "Demo File - Hospital (copy)")]),
    }
    monkeypatch.setattr(catalog, "SESSION", FakeSession(routes))
    with pytest.raises(SystemExit, match="2 candidates"):
        catalog.resolve("demo", CFG)


def test_csv_shape_strips_bom_and_counts_ragged_rows(tmp_path):
    p = tmp_path / "t.csv"
    p.write_bytes(b'\xef\xbb\xbf"Facility ID","Score"\r\n"010001","1.2"\r\n"010002"\r\n')
    header, rows, ragged = catalog.csv_shape(p)
    assert header == ["Facility ID", "Score"]
    assert (rows, ragged) == (2, 1)


def test_csv_shape_rejects_empty_file(tmp_path):
    p = tmp_path / "empty.csv"
    p.write_bytes(b"")
    with pytest.raises(SystemExit, match="empty file"):
        catalog.csv_shape(p)


def test_download_writes_then_reuses(monkeypatch, tmp_path):
    body = b'"Facility ID","Score"\n"010001","1.2"\n'
    url = "https://example.invalid/files/Demo_File.csv"
    session = FakeSession({url: FakeResponse(body=body, headers={"Content-Length": str(len(body))})})
    monkeypatch.setattr(catalog, "SESSION", session)
    monkeypatch.setattr(catalog, "RAW_DIR", tmp_path)
    res = catalog.Resolution("demo", "good-id", "Demo File - Hospital", "2026-01-01", None, url, "id")
    path, fetched = catalog.download(res)
    assert fetched and path.read_bytes() == body
    assert path.parent == tmp_path / "demo" / "2026-01-01"
    assert not list(tmp_path.rglob("*.part"))
    path2, fetched2 = catalog.download(res)
    assert (path2, fetched2) == (path, False)
    assert len(session.calls) == 1


def test_download_rejects_short_body(monkeypatch, tmp_path):
    url = "https://example.invalid/files/Demo_File.csv"
    session = FakeSession({url: FakeResponse(body=b"abc", headers={"Content-Length": "10"})})
    monkeypatch.setattr(catalog, "SESSION", session)
    monkeypatch.setattr(catalog, "RAW_DIR", tmp_path)
    res = catalog.Resolution("demo", "good-id", "Demo File - Hospital", "2026-01-01", None, url, "id")
    with pytest.raises(SystemExit, match="short download"):
        catalog.download(res)
    assert not list(tmp_path.rglob("*"))  or not list(tmp_path.rglob("*.csv"))


def test_download_rejects_odd_modified_or_non_csv(monkeypatch, tmp_path):
    monkeypatch.setattr(catalog, "RAW_DIR", tmp_path)
    bad_date = catalog.Resolution("demo", "x", "t", "../2026", None, "https://example.invalid/f.csv", "id")
    with pytest.raises(SystemExit, match="modified"):
        catalog.download(bad_date)
    bad_name = catalog.Resolution("demo", "x", "t", "2026-01-01", None, "https://example.invalid/download/", "id")
    with pytest.raises(SystemExit, match="CSV"):
        catalog.download(bad_name)


def _zip_bytes(members: dict[str, bytes]) -> bytes:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_resolve_direct_dates_from_last_modified(monkeypatch):
    url = "https://example.invalid/files/zip/demo.zip"
    session = FakeSession({url: FakeResponse(headers={"Last-Modified": "Wed, 07 Oct 2026 16:15:28 GMT"})})
    monkeypatch.setattr(catalog, "SESSION", session)
    res = catalog.resolve_direct("demo_zip", {"url": url, "verified_title": "Demo ZIP", "id": "demo-zip"})
    assert (res.modified, res.resolved_by, res.id, res.download_url) == ("2026-10-07", "direct_url", "demo-zip", url)


def test_resolve_direct_refuses_undated_file(monkeypatch):
    url = "https://example.invalid/files/zip/demo.zip"
    monkeypatch.setattr(catalog, "SESSION", FakeSession({url: FakeResponse(headers={})}))
    with pytest.raises(SystemExit, match="Last-Modified"):
        catalog.resolve_direct("demo_zip", {"url": url, "verified_title": "Demo ZIP"})


def test_download_archive_extracts_exact_member_then_reuses(monkeypatch, tmp_path):
    url = "https://example.invalid/files/zip/demo.zip"
    body = _zip_bytes({"Demo - FR Tab.txt": b"title\t\nHospital CCN\tX\t\n010001\t1\t\nEnd of worksheet\t\t\n", "other.xlsx": b"xx"})
    session = FakeSession({url: FakeResponse(body=body, headers={"Content-Length": str(len(body))})})
    monkeypatch.setattr(catalog, "SESSION", session)
    monkeypatch.setattr(catalog, "RAW_DIR", tmp_path)
    res = catalog.Resolution("demo_zip", "demo-zip", "Demo ZIP", "2026-10-07", None, url, "direct_url")
    zip_path, member, fetched = catalog.download_archive(res, "Demo - FR Tab.txt")
    assert fetched and zip_path.name == "demo.zip" and member.name == "Demo - FR Tab.txt"
    assert member.parent == tmp_path / "demo_zip" / "2026-10-07"
    assert member.read_bytes().startswith(b"title")
    _, _, fetched2 = catalog.download_archive(res, "Demo - FR Tab.txt")
    assert not fetched2 and len([c for c in session.calls if not c.startswith("HEAD")]) == 1
    with pytest.raises(SystemExit, match="is not in"):
        catalog.download_archive(res, "missing.txt", force=True)


def test_download_archive_removes_an_unreadable_zip(monkeypatch, tmp_path):
    url = "https://example.invalid/files/zip/demo.zip"
    body = b"PK this is not a zip archive at all, just bytes with the right length"
    monkeypatch.setattr(catalog, "SESSION", FakeSession({url: FakeResponse(body=body, headers={"Content-Length": str(len(body))})}))
    monkeypatch.setattr(catalog, "RAW_DIR", tmp_path)
    res = catalog.Resolution("demo_zip", "demo-zip", "Demo ZIP", "2026-10-07", None, url, "direct_url")
    with pytest.raises(SystemExit, match="not a readable ZIP"):
        catalog.download_archive(res, "Demo - FR Tab.txt")
    assert not (tmp_path / "demo_zip" / "2026-10-07" / "demo.zip").exists(), "a bad download must not be kept for reuse"


def test_manifest_round_trip_is_sorted_json(monkeypatch, tmp_path):
    monkeypatch.setattr(catalog, "MANIFEST_PATH", tmp_path / "manifest.json")
    catalog.write_manifest(CFG, {"zeta": {"id": "z"}, "alpha": {"id": "a"}})
    text = (tmp_path / "manifest.json").read_text()
    assert list(json.loads(text)["datasets"]) == ["alpha", "zeta"]
    assert text.endswith("\n")


def test_resolve_archive_dates_from_the_listing(monkeypatch):
    """A Provider Data Catalog archive snapshot (Phase 7, D58): the listing entry gives the snapshot date and name."""
    listing = "https://example.invalid/api/1/archive/aggregate/theme/hospitals/relative"
    url = "https://example.invalid/provider-data/sites/default/files/dataset-archives/theme/hospitals/hospitals_2025-08-14.zip"
    payload = {"data": [
        {"name": "Theme: hospitals (2025-10-01) Snapshot", "type": "theme", "date": "2025-10-01",
         "url": "/provider-data/sites/default/files/dataset-archives/theme/hospitals/hospitals_2025-10-01.zip", "size": 1},
        {"name": "Theme: hospitals (2025-08-14) Snapshot", "type": "theme", "date": "2025-08-14",
         "url": "/provider-data/sites/default/files/dataset-archives/theme/hospitals/hospitals_2025-08-14.zip", "size": 1},
    ]}
    monkeypatch.setattr(catalog, "SESSION", FakeSession({listing: FakeResponse(payload=payload)}))
    ds = {"id": "hospitals_2025-08-14", "url": url, "archive_listing": listing, "title_must_contain": ["hospitals", "2025-08-14"]}
    res = catalog.resolve_archive("hrrp_fy2025", ds)
    assert (res.modified, res.resolved_by, res.id, res.download_url, res.title) == (
        "2025-08-14", "pdc_archive", "hospitals_2025-08-14", url, "Theme: hospitals (2025-08-14) Snapshot")
    with pytest.raises(SystemExit, match="appears 0 times"):
        catalog.resolve_archive("hrrp_fy2024", dict(ds, url=url.replace("08-14", "01-01")))
    with pytest.raises(SystemExit, match="title_must_contain"):
        catalog.resolve_archive("hrrp_fy2025", dict(ds, title_must_contain=["hospitals", "2024-01-01"]))
    with pytest.raises(SystemExit, match="title_must_not_contain"):
        catalog.resolve_archive("hrrp_fy2025", dict(ds, title_must_not_contain=["Snapshot"]))
    twice = {"data": payload["data"] + [dict(payload["data"][1])]}
    monkeypatch.setattr(catalog, "SESSION", FakeSession({listing: FakeResponse(payload=twice)}))
    with pytest.raises(SystemExit, match="appears 2 times"):
        catalog.resolve_archive("hrrp_fy2025", ds)
    monkeypatch.setattr(catalog, "SESSION", FakeSession({listing: FakeResponse(payload=["not", "an", "object"])}))
    with pytest.raises(SystemExit, match="'data' list"):
        catalog.resolve_archive("hrrp_fy2025", ds)
    monkeypatch.setattr(catalog, "SESSION", FakeSession({listing: FakeResponse(payload={"data": "not a list"})}))
    with pytest.raises(SystemExit, match="'data' list"):
        catalog.resolve_archive("hrrp_fy2025", ds)
    monkeypatch.setattr(catalog, "SESSION", FakeSession({listing: FakeResponse(payload=payload)}))
    payload["data"][1]["date"] = ""
    with pytest.raises(SystemExit, match="snapshot date"):
        catalog.resolve_archive("hrrp_fy2025", ds)
