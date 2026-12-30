"""Named sample datasets the agent can load into the sandbox."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import NamedTuple


@dataclass(frozen=True)
class Dataset:
    name: str
    columns: tuple[str, ...]
    rows: tuple[tuple[object, ...], ...]

    @property
    def size(self) -> int:
        return len(self.rows)


def dataset_of(name: str, records: Sequence[NamedTuple]) -> Dataset:
    if not records:
        raise ValueError(f"dataset {name!r} has no rows")
    return Dataset(name, tuple(records[0]._fields), tuple(tuple(r) for r in records))
