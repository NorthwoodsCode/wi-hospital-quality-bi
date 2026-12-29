"""Run the staging, warehouse and mart SQL in order (BUILD_SPEC §6, §7, §10) and print Q12."""

from __future__ import annotations

import yaml

from hqbi import db
from hqbi.config import CONFIG_DIR, SQL_DIR, settings
from hqbi.run_sql import TRANSFORM_DIRS, run_dir, run_file

SETTINGS_TABLE_SQL = """
IF OBJECT_ID('stg.settings') IS NULL
    CREATE TABLE stg.settings ([key] NVARCHAR(60) NOT NULL PRIMARY KEY, [value] NVARCHAR(200) NOT NULL);
"""


def write_settings(conn) -> None:
    """Expose scalar settings to SQL as stg.settings so thresholds live in one place (config/settings.yml)."""
    st = settings()
    flat: dict[str, str] = {}
    for k, v in st.items():
        if isinstance(v, dict):
            for k2, v2 in v.items():
                flat[f"{k}.{k2}"] = str(v2)
        elif isinstance(v, list):
            flat[k] = ",".join(str(x) for x in v)
        else:
            flat[k] = str(v)
    cur = conn.cursor()
    cur.execute(SETTINGS_TABLE_SQL)
    cur.execute("DELETE FROM stg.settings")
    for k, v in sorted(flat.items()):
        cur.execute("INSERT INTO stg.settings ([key], [value]) VALUES (%s, %s)", (k, v))


def transform() -> None:
    db.ensure_database()
    with db.connect(autocommit=True) as conn:
        run_file(conn, SQL_DIR / "00_schemas.sql")
        write_settings(conn)
        total = 0
        for d in TRANSFORM_DIRS:
            total += run_dir(conn, SQL_DIR / d)
        print(f"transform complete: {total} batches")
        q12 = SQL_DIR / "queries" / "Q12_reconciliation.sql"
        if q12.exists():
            cur = conn.cursor()
            sql = q12.read_text(encoding="utf-8")
            cur.execute(sql)
            rows = cur.fetchall()
            names = [d[0] for d in cur.description]
            print("Q12 reconciliation:")
            print("  " + " | ".join(f"{n:>12s}" for n in names))
            for r in rows:
                print("  " + " | ".join(f"{str(v):>12s}" for v in r))
            bad = [r for r in rows if r[names.index("unexplained_rows")] != 0]
            if bad:
                raise SystemExit("reconciliation failed: raw <> stg + rejects for " + ", ".join(str(r[0]) for r in bad))
