"""A local SQL warehouse with a statement timeout, standing in for PostgreSQL."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from execution_memory.execution.datasets import Dataset

logger = logging.getLogger(__name__)

Loader = Callable[[sqlite3.Connection, str, Dataset], int]


class StatementTimeout(RuntimeError):
    def __init__(self, rows_done: int) -> None:
        super().__init__(
            f"canceling statement due to statement timeout after {rows_done:,} rows "
            "(row-by-row INSERT; the load was rolled back)"
        )
        self.rows_done = rows_done


@dataclass(frozen=True)
class QueryResult:
    columns: tuple[str, ...]
    rows: tuple[tuple[object, ...], ...]


class SqlSandbox:
    def __init__(self, db_path: Path, datasets: Mapping[str, Dataset], insert_timeout_rows: int) -> None:
        self._db_path = db_path
        self._datasets = dict(datasets)
        self._insert_timeout_rows = insert_timeout_rows
        # Bulk loading is a strategy chosen at runtime, so each method is its own function.
        self._loaders: dict[str, Loader] = {
            "insert": self._insert_rows,
            "copy": self._copy_rows,
        }

    @property
    def db_path(self) -> Path:
        return self._db_path

    @property
    def load_methods(self) -> tuple[str, ...]:
        return tuple(self._loaders)

    def dataset(self, name: str) -> Dataset:
        if name not in self._datasets:
            raise ValueError(f"unknown dataset {name!r}; use one of {sorted(self._datasets)}")
        return self._datasets[name]

    def reset(self) -> None:
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db_path.unlink(missing_ok=True)
        logger.debug("Sandbox reset at %s", self._db_path)

    def execute(self, sql: str) -> QueryResult:
        with sqlite3.connect(self._db_path) as conn:
            cursor = conn.execute(sql)
            columns = tuple(d[0] for d in cursor.description or ())
            rows = tuple(cursor.fetchall())
            conn.commit()
        return QueryResult(columns, rows)

    def load(self, dataset: str, table: str, method: str) -> int:
        data = self.dataset(dataset)
        if not table.isidentifier():
            raise ValueError(f"table must be a plain identifier, got {table!r}")
        if method not in self._loaders:
            raise ValueError(f"unknown load method {method!r}; use one of {self.load_methods}")
        columns = ", ".join(data.columns)
        marks = ", ".join("?" for _ in data.columns)
        with sqlite3.connect(self._db_path) as conn:
            return self._loaders[method](conn, f"INSERT INTO {table} ({columns}) VALUES ({marks})", data)

    def tables(self) -> set[str]:
        rows = self.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')").rows
        return {str(r[0]).lower() for r in rows}

    def row_count(self, table: str) -> int:
        if table.lower() not in self.tables():
            return 0
        return int(self.execute(f"SELECT COUNT(*) FROM {table}").rows[0][0])

    def _insert_rows(self, conn: sqlite3.Connection, statement: str, data: Dataset) -> int:
        for done, row in enumerate(data.rows):
            if done >= self._insert_timeout_rows:
                conn.rollback()
                raise StatementTimeout(done)
            conn.execute(statement, row)
        conn.commit()
        return data.size

    @staticmethod
    def _copy_rows(conn: sqlite3.Connection, statement: str, data: Dataset) -> int:
        # One streamed statement, the local equivalent of PostgreSQL COPY.
        conn.executemany(statement, data.rows)
        conn.commit()
        return data.size
