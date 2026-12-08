"""Allowlisted, local JSONL search records; never serialize settings or errors."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from time import perf_counter

from ragshelf.config import Settings, config_hash


class SearchTrace:
    """One record per search attempt, including failures with only an error type.

    Query strings are intentional trace content. Credentials, document text,
    provider responses and exception messages are never accepted as fields.
    """

    def __init__(self, query: str, settings: Settings, *, enabled: bool = True):
        self.directory = settings.paths.traces
        self.enabled = enabled
        self.timestamp = datetime.now(timezone.utc)
        self.record = {
            "schema_version": 1,
            "timestamp": self.timestamp.isoformat(),
            "configuration_hash": config_hash(settings),
            "index_id": None,
            "query": {"original": query, "english": None, "language": None, "translated": None},
            "candidates": {stage: [] for stage in ("dense", "lexical", "fusion", "rerank")},
            "result_ids": [],
            "latency_seconds": {},
            "status": "ok",
            "error_type": None,
        }

    def __enter__(self):
        self.started = perf_counter()
        return self

    def __exit__(self, error_type, error, traceback):
        self.record["latency_seconds"]["total"] = perf_counter() - self.started
        if error_type is not None:
            self.record["status"] = "error"
            self.record["error_type"] = error_type.__name__
        if self.enabled:
            # Encode before opening the file: invalid values cannot leave half a
            # JSON record. One append write also keeps each normal call one line.
            line = json.dumps(self.record, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
            self.directory.mkdir(parents=True, exist_ok=True)
            with (self.directory / f"{self.timestamp:%Y-%m-%d}.jsonl").open("a", encoding="utf-8", newline="\n") as stream:
                stream.write(line)

    @contextmanager
    def measure(self, stage: str):
        """Monotonic wall time, including a failed stage up to its exception."""
        started = perf_counter()
        try:
            yield
        finally:
            self.record["latency_seconds"][stage] = perf_counter() - started
