"""Layer 2 of extraction: an LLM proposes candidate memories from the run's trace."""

from __future__ import annotations

import logging
from collections.abc import Sequence

from langchain_core.language_models import BaseChatModel

from execution_memory.agents.messages import text_of
from execution_memory.execution.trace import ExecutionTrace
from execution_memory.memory.candidates import Candidate, parse_candidates

logger = logging.getLogger(__name__)

_INSTRUCTIONS = """You extract durable memory from an agent's execution trace. Propose only knowledge a
future agent doing similar work would need. Return a JSON array; each item:
{{"type": "fact|decision|strategy", "system": "...", "subject": "...", "title": "...",
  "sections": {{...}}, "entities": [...], "keywords": [...], "source_steps": [step numbers]}}

Rules:
- fact: something true about a system, learned from a tool result or error (for example a column's time
  zone). system is the database name ({database}). sections: {{"Knowledge": ..., "Evidence": ...}}.
- decision: a choice the agent recorded with record_decision. Cite that decision step and the failing and
  succeeding tool steps around it. system is {database}. sections: {{"Context": ..., "Failed attempt":
  ..., "Outcome": ..., "Remedy": the exact SQL or call that worked}}.
- strategy: a reusable lesson from a failure and its fix, stated generally (for example "use bulk COPY
  for loads above 100k rows"). system is the technology (postgres, sql or streamlit). sections:
  {{"When": ..., "Do": ..., "Why": ...}}.
- subject: 2-5 lower-case words joined by hyphens, naming the topic, e.g. "bulk-load-copy".
- entities: use these exact references where relevant: {entities}.
- keywords: 3-6 lower-case search words, e.g. bulk-load, copy, timeout, revenue, timezone, dashboard, cache.
- source_steps must be real step numbers from the trace. Never invent steps, numbers or reasons.
- Memories that already exist: {known}. If a new item is the same lesson or decision as one of these,
  reuse that ID's system and subject exactly so the memory is merged, not duplicated.
- Skip anything that went smoothly and teaches nothing. Return [] if nothing is worth keeping.
Reply with the JSON array only."""


class CandidateExtractor:
    def __init__(self, model: BaseChatModel, database: str) -> None:
        self._model = model
        self._database = database

    def extract(
        self, trace: ExecutionTrace, entities: Sequence[str], known_ids: Sequence[str]
    ) -> list[Candidate]:
        instructions = _INSTRUCTIONS.format(
            database=self._database, entities=", ".join(entities), known=", ".join(known_ids) or "none"
        )
        prompt = f"Task: {trace.task}\n\nTrace:\n{trace.to_text()}"
        reply = self._model.invoke([("system", instructions), ("user", prompt)])
        candidates = parse_candidates(text_of(reply))
        logger.info("Extractor proposed %d candidate memories", len(candidates))
        return candidates
