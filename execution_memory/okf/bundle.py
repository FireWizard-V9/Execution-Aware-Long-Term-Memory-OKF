"""The OKF bundle on disk: one tenant folder of scoped, typed concept files."""

from __future__ import annotations

import fnmatch
import logging
import shutil
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path

from execution_memory.constants import INDEX_FILE, TRACE_DIR, TYPE_FOLDER
from execution_memory.okf.concept import Concept
from execution_memory.okf.ids import ConceptId
from execution_memory.okf.index import render_root_index, render_scope_index
from execution_memory.okf.serialization import from_markdown, to_markdown

logger = logging.getLogger(__name__)

Clock = Callable[[], datetime]
_FOLDER_NAMES = set(TYPE_FOLDER.values())


class OkfBundle:
    """Repository over the bundle: save, look up by ID, entity, glob or keyword."""

    def __init__(
        self, root_dir: Path, tenant: str, inherits: dict[str, tuple[str, ...]], clock: Clock
    ) -> None:
        self._root = root_dir / tenant
        self._tenant = tenant
        self._inherits = dict(inherits)
        self._clock = clock

    @property
    def root(self) -> Path:
        return self._root

    def save(self, concept: Concept) -> Path:
        path = self._root / concept.scope / TYPE_FOLDER[concept.kind] / f"{concept.id}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(to_markdown(concept), encoding="utf-8")
        self._refresh_index(concept.scope)
        return path

    def get(self, concept_id: str) -> Concept | None:
        return next((c for c in self.all() if str(c.id) == concept_id), None)

    def all(self) -> Iterator[Concept]:
        for path in sorted(self._root.rglob("*.md")) if self._root.exists() else []:
            if path.name != INDEX_FILE and path.parent.name in _FOLDER_NAMES:
                yield self._read(path)

    def find_by_entity(self, entity: str) -> list[Concept]:
        return [c for c in self.all() if entity in c.entities]

    def find_by_glob(self, pattern: str) -> list[Concept]:
        return [c for c in self.all() if fnmatch.fnmatch(self._relative(c), pattern)]

    def search_keywords(self, words: set[str]) -> list[Concept]:
        wanted = {w.lower() for w in words}
        return [c for c in self.all() if wanted & self._terms(c)]

    def write_trace(self, session_id: str, markdown: str) -> str:
        path = self._root / TRACE_DIR / f"{session_id}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(markdown, encoding="utf-8")
        return f"/{TRACE_DIR}/{session_id}.md"

    def reset(self) -> None:
        if self._root.exists():
            shutil.rmtree(self._root)
            logger.info("Removed bundle %s", self._root)

    def _read(self, path: Path) -> Concept:
        scope = str(path.parent.parent.relative_to(self._root))
        return from_markdown(path.read_text(encoding="utf-8"), ConceptId.parse(path.stem), scope)

    def _relative(self, concept: Concept) -> str:
        return f"{concept.scope}/{TYPE_FOLDER[concept.kind]}/{concept.id}.md"

    @staticmethod
    def _terms(concept: Concept) -> set[str]:
        words = {k.lower() for k in concept.keywords}
        words |= set(concept.id.subject.split("-")) | set(concept.title.lower().split())
        return words

    def _refresh_index(self, scope: str) -> None:
        now = self._clock()
        members = [c for c in self.all() if c.scope == scope]
        index = render_scope_index(self._tenant, scope, members, self._inherits.get(scope, ()), now)
        (self._root / scope / INDEX_FILE).write_text(index, encoding="utf-8")
        scopes = sorted({c.scope for c in self.all()})
        (self._root / INDEX_FILE).write_text(render_root_index(self._tenant, scopes, now), encoding="utf-8")
