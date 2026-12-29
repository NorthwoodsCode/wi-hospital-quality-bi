# Deviations from BUILD_SPEC.md

The data and the environment win over the spec (§0 rule 3). Every place where reality differed is recorded here: what the spec said, what was found, what was done.

| # | Phase | Spec said | Found | What was done |
|---|---|---|---|---|
| D01 | 0 | §4: SQL Server 2022 runs in Docker; Phase 0 gate is `make up` healthy. | The build host has no Docker (or Podman) and the executor has no root to install it. | `docker-compose.yml`, `make up` and `hqbi wait-db` are written as specified but could not be exercised. The Phase 0 gate is red on this one check until Docker is installed (owner action, see the Phase 0 report). |
| D02 | 0 | §4: Microsoft ODBC Driver 18 with `pyodbc`; fallback `pymssql` if the driver install blocks. | Installing the Microsoft driver needs root. | `pymssql` (bundled FreeTDS) is the driver; SQLAlchemy URL `mssql+pymssql://`. `requirements.txt` carries `pymssql`, not `pyodbc`. |
| D03 | 0 | §4: compose healthcheck uses `/opt/mssql-tools18/bin/sqlcmd`; "verify the sqlcmd path inside the image before relying on it". | Could not be verified without Docker. | Kept the spec path. `make up` also runs `hqbi wait-db`, a driver-level check that does not depend on the path. If the path is wrong the healthcheck times out and `make up` fails loudly. |
| D04 | 0 | §4: pin by `pip freeze` after the first green `make all`. | `make all` cannot run yet (D01). | `requirements.txt` was frozen from the venv that passed the Phase 0 tests, so the pins are real installed versions, not guesses. It is re-frozen after the first green `make all`. |
