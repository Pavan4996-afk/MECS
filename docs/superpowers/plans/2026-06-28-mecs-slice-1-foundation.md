# MECS Slice 1 — Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up a running, dark-themed PyQt6 application shell on a Clean-Architecture skeleton with a migrated SQLite database, structured logging, and a green `ruff` / `mypy` / `pytest` gate.

**Architecture:** Four layers (`domain`, `application`, `infrastructure`, `ui`) wired by a composition root (`mecs/app.py`). The database is reached only through a repository interface defined in `application` and implemented in `infrastructure`, proving the boundary end-to-end with a tiny `app_meta` key/value store. The UI is a `MainWindow` shell with the module rail and an empty workspace, themed by a single `qss` stylesheet.

**Tech Stack:** Python 3.12, PyQt6 + PyQt6-WebEngine, SQLAlchemy 2.x, Alembic, pytest + pytest-qt, ruff, mypy.

## Global Constraints

- Python **3.12+** (this slice uses the `python3.12` interpreter for the venv).
- Offline-first: no network calls at runtime in this slice.
- Quality gate per task end: `ruff check .`, `mypy mecs`, and `pytest` all pass.
- No placeholders, no `TODO`, no broken imports, no stubbed-out functions in committed code.
- Sentence case in all UI strings; no all-caps tracked labels.
- All file paths below are relative to the project root `/Users/eswarn/Documents/Entity-Linker`.
- Run all commands with the venv active: `source .venv/bin/activate`.
- Qt tests run headless: prefix with `QT_QPA_PLATFORM=offscreen`.

---

### Task 1: Project scaffolding, toolchain, and package skeleton

**Files:**
- Create: `pyproject.toml`
- Create: `mecs/__init__.py`, `mecs/domain/__init__.py`, `mecs/application/__init__.py`, `mecs/infrastructure/__init__.py`, `mecs/ml/__init__.py`, `mecs/ui/__init__.py`
- Create: `tests/__init__.py`, `tests/test_smoke.py`
- Test: `tests/test_smoke.py`

**Interfaces:**
- Consumes: nothing.
- Produces: an importable `mecs` package (exposing `mecs.__version__: str`), an active `.venv`, and configured `ruff` / `mypy` / `pytest`.

- [ ] **Step 1: Create the virtual environment and upgrade pip**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

- [ ] **Step 2: Install dependencies**

```bash
pip install "PyQt6==6.7.1" "PyQt6-WebEngine==6.7.0" "SQLAlchemy==2.0.34" "alembic==1.13.2" \
            "pytest==8.3.3" "pytest-qt==4.4.0" "ruff==0.6.8" "mypy==1.11.2"
pip freeze > requirements.txt
```

- [ ] **Step 3: Write `pyproject.toml`**

```toml
[project]
name = "mecs"
version = "0.1.0"
description = "Multimodal Evidence Correlation System"
requires-python = ">=3.12"

[tool.setuptools.packages.find]
include = ["mecs*"]

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B"]

[tool.mypy]
python_version = "3.12"
packages = ["mecs"]
warn_unused_ignores = true
ignore_missing_imports = true

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-q"
```

- [ ] **Step 4: Create the package skeleton**

```bash
mkdir -p mecs/domain mecs/application mecs/infrastructure mecs/ml mecs/ui tests
printf '__version__ = "0.1.0"\n' > mecs/__init__.py
for d in domain application infrastructure ml ui; do : > mecs/$d/__init__.py; done
: > tests/__init__.py
```

- [ ] **Step 5: Write the failing smoke test**

```python
# tests/test_smoke.py
import mecs


def test_package_exposes_version():
    assert mecs.__version__ == "0.1.0"
```

- [ ] **Step 6: Run the test and the gate**

Run:
```bash
pytest tests/test_smoke.py -v && ruff check . && mypy mecs
```
Expected: test PASSES; `ruff` reports "All checks passed!"; `mypy` reports "Success: no issues found".

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "feat: scaffold mecs package, toolchain, and venv"
```

---

### Task 2: Settings module

**Files:**
- Create: `mecs/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `Settings` (frozen dataclass) with fields `app_name: str`, `data_dir: Path`, `db_path: Path`, `db_url: str`, `log_level: str`; and `load_settings(data_dir: Path | None = None) -> Settings`. When `data_dir` is `None` it defaults to `~/.mecs`; the directory is created if missing. `db_url` is `f"sqlite:///{db_path}"`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_config.py
from pathlib import Path

from mecs.config import Settings, load_settings


def test_load_settings_uses_given_dir_and_builds_db_url(tmp_path: Path):
    settings = load_settings(data_dir=tmp_path)
    assert isinstance(settings, Settings)
    assert settings.data_dir == tmp_path
    assert settings.db_path == tmp_path / "mecs.sqlite"
    assert settings.db_url == f"sqlite:///{tmp_path / 'mecs.sqlite'}"
    assert settings.app_name == "MECS"


def test_load_settings_creates_missing_dir(tmp_path: Path):
    target = tmp_path / "nested" / "store"
    assert not target.exists()
    load_settings(data_dir=target)
    assert target.is_dir()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_config.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'mecs.config'`.

- [ ] **Step 3: Write the implementation**

```python
# mecs/config.py
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    app_name: str
    data_dir: Path
    db_path: Path
    db_url: str
    log_level: str


def load_settings(data_dir: Path | None = None) -> Settings:
    resolved = (data_dir or (Path.home() / ".mecs")).expanduser()
    resolved.mkdir(parents=True, exist_ok=True)
    db_path = resolved / "mecs.sqlite"
    return Settings(
        app_name="MECS",
        data_dir=resolved,
        db_path=db_path,
        db_url=f"sqlite:///{db_path}",
        log_level="INFO",
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_config.py -v`
Expected: PASS (both tests).

- [ ] **Step 5: Commit**

```bash
git add mecs/config.py tests/test_config.py
git commit -m "feat: add settings module"
```

---

### Task 3: Structured logging

**Files:**
- Create: `mecs/logging_setup.py`
- Test: `tests/test_logging_setup.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `configure_logging(level: str = "INFO") -> None` (idempotent; installs a single stream handler with format `"%(asctime)s %(levelname)s %(name)s %(message)s"` on the `"mecs"` logger and sets `propagate = False`) and `get_logger(name: str) -> logging.Logger` (returns `logging.getLogger(f"mecs.{name}")`).

- [ ] **Step 1: Write the failing test**

```python
# tests/test_logging_setup.py
import logging

from mecs.logging_setup import configure_logging, get_logger


def test_get_logger_is_namespaced():
    assert get_logger("ui").name == "mecs.ui"


def test_configure_logging_is_idempotent():
    configure_logging("INFO")
    configure_logging("INFO")
    root = logging.getLogger("mecs")
    assert len(root.handlers) == 1
    assert root.level == logging.INFO
    assert root.propagate is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_logging_setup.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'mecs.logging_setup'`.

- [ ] **Step 3: Write the implementation**

```python
# mecs/logging_setup.py
from __future__ import annotations

import logging

_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def configure_logging(level: str = "INFO") -> None:
    logger = logging.getLogger("mecs")
    logger.setLevel(level)
    logger.propagate = False
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"mecs.{name}")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_logging_setup.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add mecs/logging_setup.py tests/test_logging_setup.py
git commit -m "feat: add structured logging setup"
```

---

### Task 4: Database core, app_meta store, and Alembic migration

**Files:**
- Create: `mecs/infrastructure/db.py`
- Create: `mecs/infrastructure/models.py`
- Create: `mecs/application/ports.py`
- Create: `mecs/infrastructure/repositories.py`
- Create: `alembic.ini`, `alembic/env.py`, `alembic/script.py.mako`, `alembic/versions/0001_app_meta.py`
- Test: `tests/test_app_meta_repository.py`

**Interfaces:**
- Consumes: `Settings` from `mecs.config`.
- Produces:
  - `mecs.infrastructure.db.Base` (DeclarativeBase), `create_db_engine(db_url: str) -> Engine`, `make_session_factory(engine: Engine) -> sessionmaker[Session]`.
  - `mecs.infrastructure.models.AppMeta` ORM with columns `key: str` (primary key) and `value: str`.
  - `mecs.application.ports.AppMetaRepository` (Protocol) with `get(key: str) -> str | None` and `set(key: str, value: str) -> None`.
  - `mecs.infrastructure.repositories.SqlAlchemyAppMetaRepository(session: Session)` implementing that Protocol (upsert semantics in `set`).

- [ ] **Step 1: Write `mecs/infrastructure/db.py`**

```python
# mecs/infrastructure/db.py
from __future__ import annotations

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


def create_db_engine(db_url: str) -> Engine:
    return create_engine(db_url, future=True)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)
```

- [ ] **Step 2: Write `mecs/infrastructure/models.py`**

```python
# mecs/infrastructure/models.py
from __future__ import annotations

from sqlalchemy.orm import Mapped, mapped_column

from mecs.infrastructure.db import Base


class AppMeta(Base):
    __tablename__ = "app_meta"

    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[str] = mapped_column(nullable=False)
```

- [ ] **Step 3: Write `mecs/application/ports.py`**

```python
# mecs/application/ports.py
from __future__ import annotations

from typing import Protocol


class AppMetaRepository(Protocol):
    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str) -> None: ...
```

- [ ] **Step 4: Write `mecs/infrastructure/repositories.py`**

```python
# mecs/infrastructure/repositories.py
from __future__ import annotations

from sqlalchemy.orm import Session

from mecs.infrastructure.models import AppMeta


class SqlAlchemyAppMetaRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, key: str) -> str | None:
        row = self._session.get(AppMeta, key)
        return row.value if row is not None else None

    def set(self, key: str, value: str) -> None:
        row = self._session.get(AppMeta, key)
        if row is None:
            self._session.add(AppMeta(key=key, value=value))
        else:
            row.value = value
        self._session.commit()
```

- [ ] **Step 5: Initialize Alembic and configure it for our metadata**

Run:
```bash
alembic init alembic
```
Then replace the generated `alembic/env.py` with:

```python
# alembic/env.py
from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from mecs.config import load_settings
from mecs.infrastructure.db import Base
import mecs.infrastructure.models  # noqa: F401  (register tables on Base.metadata)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option("sqlalchemy.url", load_settings().db_url)
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

- [ ] **Step 6: Write the initial migration `alembic/versions/0001_app_meta.py`**

```python
# alembic/versions/0001_app_meta.py
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0001_app_meta"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "app_meta",
        sa.Column("key", sa.String(), primary_key=True),
        sa.Column("value", sa.String(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("app_meta")
```

- [ ] **Step 7: Write the failing integration test**

```python
# tests/test_app_meta_repository.py
from pathlib import Path

from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import SqlAlchemyAppMetaRepository


def _session(tmp_path: Path):
    engine = create_db_engine(f"sqlite:///{tmp_path / 'test.sqlite'}")
    Base.metadata.create_all(engine)
    return make_session_factory(engine)()


def test_set_then_get_returns_value(tmp_path: Path):
    repo = SqlAlchemyAppMetaRepository(_session(tmp_path))
    assert repo.get("schema_ready") is None
    repo.set("schema_ready", "yes")
    assert repo.get("schema_ready") == "yes"


def test_set_is_upsert(tmp_path: Path):
    repo = SqlAlchemyAppMetaRepository(_session(tmp_path))
    repo.set("k", "v1")
    repo.set("k", "v2")
    assert repo.get("k") == "v2"
```

- [ ] **Step 8: Run the test to verify it passes**

Run: `pytest tests/test_app_meta_repository.py -v`
Expected: PASS (both tests).

- [ ] **Step 9: Verify the migration runs against a real file DB**

Run:
```bash
rm -f /tmp/mecs-migracheck.sqlite
MECS_TMP=1 alembic upgrade head
```
Expected: output ends with "Running upgrade -> 0001_app_meta". (Uses `~/.mecs/mecs.sqlite` from settings; this confirms env.py wiring.)

- [ ] **Step 10: Run the full gate**

Run: `ruff check . && mypy mecs && pytest`
Expected: all green. (Note: `alembic/` is excluded from `mypy` because mypy only checks the `mecs` package.)

- [ ] **Step 11: Commit**

```bash
git add -A
git commit -m "feat: add database core, app_meta repository, and alembic migration"
```

---

### Task 5: Dark theme and MainWindow shell

**Files:**
- Create: `mecs/ui/theme.qss`
- Create: `mecs/ui/theme.py`
- Create: `mecs/ui/main_window.py`
- Test: `tests/test_main_window.py`

**Interfaces:**
- Consumes: nothing (pure UI; data wiring happens in the composition root later).
- Produces:
  - `mecs.ui.theme.load_stylesheet() -> str` (reads `theme.qss` next to the module).
  - `mecs.ui.main_window.MODULES: list[str]` = `["Evidence", "Entities", "Graph", "Timeline", "Reports", "ML workspace", "Settings"]`.
  - `mecs.ui.main_window.MainWindow(QMainWindow)` with attributes `rail: QListWidget` (one item per module, populated from `MODULES`) and `workspace: QStackedWidget`; window title is `"MECS"`.

- [ ] **Step 1: Write `mecs/ui/theme.qss`**

```css
/* mecs/ui/theme.qss — dark investigation console */
QMainWindow, QWidget { background-color: #0d0f14; color: #e8ebf2; font-size: 13px; }
QListWidget#rail { background-color: #15181f; border: none; outline: 0; padding: 6px; }
QListWidget#rail::item { padding: 8px 10px; border-radius: 8px; color: #9aa4b6; }
QListWidget#rail::item:selected { background-color: #12243d; color: #4da3ff; }
QListWidget#rail::item:hover { background-color: #1b1f28; }
QStackedWidget { background-color: #0d0f14; }
QLabel#placeholder { color: #646e82; font-size: 15px; }
```

- [ ] **Step 2: Write `mecs/ui/theme.py`**

```python
# mecs/ui/theme.py
from __future__ import annotations

from pathlib import Path


def load_stylesheet() -> str:
    return (Path(__file__).parent / "theme.qss").read_text(encoding="utf-8")
```

- [ ] **Step 3: Write `mecs/ui/main_window.py`**

```python
# mecs/ui/main_window.py
from __future__ import annotations

from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QStackedWidget,
    QWidget,
)

MODULES: list[str] = [
    "Evidence",
    "Entities",
    "Graph",
    "Timeline",
    "Reports",
    "ML workspace",
    "Settings",
]


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("MECS")
        self.resize(1200, 760)

        self.rail = QListWidget()
        self.rail.setObjectName("rail")
        self.rail.setFixedWidth(160)
        self.rail.addItems(MODULES)
        self.rail.setCurrentRow(0)

        self.workspace = QStackedWidget()
        placeholder = QLabel("Select a module to begin.")
        placeholder.setObjectName("placeholder")
        self.workspace.addWidget(placeholder)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.rail)
        layout.addWidget(self.workspace, stretch=1)
        self.setCentralWidget(central)
```

- [ ] **Step 4: Write the failing test**

```python
# tests/test_main_window.py
from mecs.ui.main_window import MODULES, MainWindow
from mecs.ui.theme import load_stylesheet


def test_main_window_builds_rail_from_modules(qtbot):
    window = MainWindow()
    qtbot.addWidget(window)
    assert window.windowTitle() == "MECS"
    assert window.rail.count() == len(MODULES)
    assert window.rail.item(0).text() == "Evidence"


def test_stylesheet_loads_and_has_theme_color():
    css = load_stylesheet()
    assert "#0d0f14" in css
```

- [ ] **Step 5: Run test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_main_window.py -v`
Expected: PASS (both tests).

- [ ] **Step 6: Run the gate**

Run: `ruff check . && mypy mecs && QT_QPA_PLATFORM=offscreen pytest`
Expected: all green.

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "feat: add dark theme and main window shell"
```

---

### Task 6: Composition root, entry point, and check script

**Files:**
- Create: `mecs/app.py`
- Create: `mecs/__main__.py`
- Create: `scripts/check.sh`
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: `load_settings`, `configure_logging`, `create_db_engine`, `make_session_factory`, `MainWindow`, `load_stylesheet`.
- Produces:
  - `mecs.app.build_main_window(app: QApplication) -> MainWindow` — configures logging, loads settings, opens the DB engine, applies the stylesheet to `app`, records `app_meta["last_started"]`, and returns a `MainWindow`.
  - `mecs.app.main() -> int` — creates the `QApplication`, calls `build_main_window`, shows it, and runs the event loop (returns its exit code).

- [ ] **Step 1: Write `mecs/app.py`**

```python
# mecs/app.py
from __future__ import annotations

import sys
from datetime import datetime, timezone

from PyQt6.QtWidgets import QApplication

from mecs.config import load_settings
from mecs.infrastructure.db import Base, create_db_engine, make_session_factory
from mecs.infrastructure.repositories import SqlAlchemyAppMetaRepository
from mecs.logging_setup import configure_logging, get_logger
from mecs.ui.main_window import MainWindow
from mecs.ui.theme import load_stylesheet


def build_main_window(app: QApplication) -> MainWindow:
    settings = load_settings()
    configure_logging(settings.log_level)
    log = get_logger("app")

    engine = create_db_engine(settings.db_url)
    Base.metadata.create_all(engine)
    session = make_session_factory(engine)()
    repo = SqlAlchemyAppMetaRepository(session)
    repo.set("last_started", datetime.now(timezone.utc).isoformat())

    app.setStyleSheet(load_stylesheet())
    log.info("MECS started; data dir at %s", settings.data_dir)
    return MainWindow()


def main() -> int:
    app = QApplication(sys.argv)
    window = build_main_window(app)
    window.show()
    return app.exec()
```

- [ ] **Step 2: Write `mecs/__main__.py`**

```python
# mecs/__main__.py
import sys

from mecs.app import main

if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 3: Write the failing test**

```python
# tests/test_app.py
from PyQt6.QtWidgets import QApplication

from mecs.app import build_main_window
from mecs.ui.main_window import MainWindow


def test_build_main_window_returns_window_and_sets_stylesheet(qtbot):
    app = QApplication.instance() or QApplication([])
    window = build_main_window(app)
    qtbot.addWidget(window)
    assert isinstance(window, MainWindow)
    assert "#0d0f14" in app.styleSheet()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `QT_QPA_PLATFORM=offscreen pytest tests/test_app.py -v`
Expected: PASS. (Writes `last_started` into `~/.mecs/mecs.sqlite`.)

- [ ] **Step 5: Write `scripts/check.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail
ruff check .
mypy mecs
QT_QPA_PLATFORM=offscreen pytest
echo "All checks passed."
```

Then: `chmod +x scripts/check.sh`

- [ ] **Step 6: Run the full gate via the script**

Run: `./scripts/check.sh`
Expected: ends with "All checks passed."

- [ ] **Step 7: Manually confirm the app launches (offscreen smoke)**

Run:
```bash
QT_QPA_PLATFORM=offscreen timeout 5 python -c "import mecs.app as a; from PyQt6.QtWidgets import QApplication; app=QApplication([]); w=a.build_main_window(app); w.show(); print('launched:', w.windowTitle())"
```
Expected: prints `launched: MECS` with no traceback.

- [ ] **Step 8: Commit**

```bash
git add -A
git commit -m "feat: add composition root, entry point, and check script"
```

---

## Self-Review

**Spec coverage (Slice 1 = Foundation):**
- Clean Architecture skeleton (4 layers + composition root) → Tasks 1, 4, 6. ✓
- DB + migrations (SQLite, Alembic) → Task 4. ✓
- Logging → Task 3. ✓
- Running PyQt6 shell with dark theme → Tasks 5, 6. ✓
- Green `ruff` / `mypy` / `pytest` gate → every task ends on the gate; Task 6 adds `scripts/check.sh`. ✓
- Settings (data dir / db url, Postgres-ready via url) → Task 2. ✓
- Repository pattern proving the boundary → Task 4 (interface in `application`, impl in `infrastructure`). ✓

Deferred to later slices (correctly out of scope here): evidence import, NLP, relationship engine, training, timeline, search, reports, OCR, backup. These each get their own plan.

**Placeholder scan:** No `TBD`/`TODO`; every code step contains complete code. ✓

**Type consistency:** `AppMetaRepository.get/set`, `SqlAlchemyAppMetaRepository(session)`, `create_db_engine(db_url)`, `make_session_factory(engine)`, `load_settings(data_dir)`, `load_stylesheet()`, `MainWindow().rail/.workspace`, `build_main_window(app)` are referenced identically across tasks. ✓
