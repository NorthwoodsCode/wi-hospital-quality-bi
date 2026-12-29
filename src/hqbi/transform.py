"""Run the staging, warehouse and mart SQL in order (BUILD_SPEC §6, §7, §10) and print Q12."""

from __future__ import annotations

import yaml

from hqbi import db
from hqbi.config import CONFIG_DIR, SQL_DIR, settings
from hqbi.run_sql import TRANSFORM_DIRS, run_file

SETTINGS_TABLE_SQL = """
IF OBJECT_ID('stg.settings') IS NULL
    CREATE TABLE stg.settings ([key] NVARCHAR(60) NOT NULL PRIMARY KEY, [value] NVARCHAR(200) NOT NULL);
"""


def write_settings(conn) -> None:
    """Expose scalar settings to SQL as stg.settings so thresholds live in one place (config/settings.yml)."""
    st = settings()
    def render(v) -> str:
        if isinstance(v, bool):
            return "1" if v else "0"
        if isinstance(v, (dict, list)):
            raise SystemExit("config/settings.yml: nesting deeper than one level is not supported for stg.settings")
        return str(v)

    flat: dict[str, str] = {}
    for k, v in st.items():
        if isinstance(v, dict):
            for k2, v2 in v.items():
                flat[f"{k}.{k2}"] = render(v2)
        elif isinstance(v, list):
            flat[k] = ",".join(render(x) for x in v)
        else:
            flat[k] = render(v)
    cur = conn.cursor()
    cur.execute(SETTINGS_TABLE_SQL)
    cur.execute("DELETE FROM stg.settings")
    for k, v in sorted(flat.items()):
        cur.execute("INSERT INTO stg.settings ([key], [value]) VALUES (%s, %s)", (k, v))


def transform(verbose: bool = True) -> None:
    db.ensure_database()
    with db.connect(autocommit=True) as conn:
        run_file(conn, SQL_DIR / "00_schemas.sql", verbose=verbose)
        write_settings(conn)
        total = 0
        for d in TRANSFORM_DIRS:
            for path in sorted((SQL_DIR / d).glob("*.sql")):
                total += run_file(conn, path, verbose=verbose)
        if verbose:
            print(f"transform complete: {total} batches")
        q12 = SQL_DIR / "queries" / "Q12_reconciliation.sql"
        if not q12.exists():
            raise SystemExit("sql/queries/Q12_reconciliation.sql is missing; the transform is not verified without it")
        cur = conn.cursor()
        cur.execute(q12.read_text(encoding="utf-8"))
        rows = cur.fetchall()
        names = [d[0] for d in cur.description]
        if verbose:
            print("Q12 reconciliation:")
            print("  " + " | ".join(f"{n:>12s}" for n in names))
            for r in rows:
                print("  " + " | ".join(f"{str(v):>12s}" for v in r))
        bad = [r for r in rows if any(r[names.index(c)] != 0 for c in names if c.startswith("unexplained"))]
        if bad:
            raise SystemExit("reconciliation failed: raw <> stg + rejects for " + ", ".join(str(r[0]) for r in bad))
