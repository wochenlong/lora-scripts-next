"""
Buffers training subprocess stdout per task_id for SSE streaming and optional UI.
"""

from __future__ import annotations

import copy
import json
import threading
import uuid
import re
from collections import deque
from typing import Any, Deque, Dict, List, Tuple

_MAX_LINES = 15000
_ANSI_ESCAPE_RE = re.compile(
    r"\x1B\][^\x07]*?(?:\x07|\x1B\\)|"
    r"\x1B\[[0-?]*[ -/]*[@-~]|"
    r"\x1B[@-Z\\-_]"
)


def strip_ansi(text: str) -> str:
    """Remove terminal color/control codes before streaming logs to browsers."""
    return _ANSI_ESCAPE_RE.sub("", text)


class TrainLogHub:
    """Thread-safe line ring buffer per training task."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._lines: Dict[str, Deque[str]] = {}
        self._events: Dict[str, Deque[dict[str, Any]]] = {}
        self._done: Dict[str, bool] = {}
        self._sequence: Dict[str, Tuple[str, int]] = {}

    def start_task(self, task_id: str) -> None:
        with self._lock:
            self._lines[task_id] = deque(maxlen=_MAX_LINES)
            self._events[task_id] = deque(maxlen=_MAX_LINES)
            self._done[task_id] = False
            self._sequence[task_id] = (uuid.uuid4().hex, 0)

    def append_line(self, task_id: str, line: str) -> None:
        text = strip_ansi(line.rstrip("\r\n"))
        if not text and line == "":
            return
        with self._lock:
            dq = self._lines.get(task_id)
            if dq is None:
                dq = deque(maxlen=_MAX_LINES)
                self._lines[task_id] = dq
            dq.append(text)
            generation, count = self._sequence.get(task_id) or (uuid.uuid4().hex, 0)
            self._sequence[task_id] = (generation, count + 1)
        # Subprocess installers cannot access the parent's in-memory hub.
        # Carry their existing progress events alongside stdout, without a second IPC service.
        prefix = "[mikazuki-progress] "
        if text.startswith(prefix):
            try:
                event = json.loads(text[len(prefix):])
            except ValueError:
                return
            if isinstance(event, dict):
                self.append_event(task_id, event)

    def append_event(self, task_id: str, event: dict[str, Any]) -> None:
        payload = copy.deepcopy(event)
        payload.setdefault("type", "progress")
        with self._lock:
            dq = self._events.get(task_id)
            if dq is None:
                dq = deque(maxlen=_MAX_LINES)
                self._events[task_id] = dq
            dq.append(payload)

    def latest_phase(self, task_id: str, allowed):
        """Read a known phase without copying untrusted event payloads to the client."""
        with self._lock:
            for event in reversed(self._events.get(task_id, ())):
                phase = event.get("phase") or event.get("stage")
                if isinstance(phase, str) and phase in allowed:
                    return phase
        return None

    def mark_done(self, task_id: str) -> None:
        with self._lock:
            self._done[task_id] = True

    def drop_task(self, task_id: str) -> None:
        """Forget buffered lines/events for a deleted task."""
        with self._lock:
            self._lines.pop(task_id, None)
            self._events.pop(task_id, None)
            self._done.pop(task_id, None)
            self._sequence.pop(task_id, None)

    def log_page(self, task_id: str, cursor: str, limit: int):
        """Absolute offsets for clients that can outlive the log buffer or process."""
        from itertools import islice
        with self._lock:
            generation, count = self._sequence.get(task_id, ("empty", 0))
            entries = self._lines.get(task_id, ())
            first = count - len(entries)
            previous, _, raw = cursor.partition(":")
            offset = int(raw) if raw else 0
            reset = bool(cursor) and (previous != generation or not first <= offset <= count)
            if reset or not cursor:
                offset = first
            lines = list(islice(entries, offset - first, offset - first + limit))
            end = offset + len(lines)
            return lines, f"{generation}:{end}", reset, end < count

    def is_done(self, task_id: str) -> bool:
        with self._lock:
            return self._done.get(task_id, False)

    def snapshot_from(self, task_id: str, start_idx: int) -> Tuple[List[str], int, bool]:
        """Return new lines since start_idx, total line count, and whether task finished."""
        with self._lock:
            dq = self._lines.get(task_id)
            done = self._done.get(task_id, False)
            if dq is None:
                return [], 0, done
            lst = list(dq)
        total = len(lst)
        return lst[start_idx:], total, done

    def snapshot_events_from(self, task_id: str, start_idx: int) -> Tuple[List[dict[str, Any]], int, bool]:
        """Return structured progress events since start_idx."""
        with self._lock:
            dq = self._events.get(task_id)
            done = self._done.get(task_id, False)
            if dq is None:
                return [], 0, done
            lst = [copy.deepcopy(event) for event in dq]
        total = len(lst)
        return lst[start_idx:], total, done

    def tail(self, task_id: str, limit: int = 80) -> List[str]:
        """Return the most recent sanitized log lines for diagnostics."""
        limit = max(1, min(int(limit or 1), _MAX_LINES))
        with self._lock:
            dq = self._lines.get(task_id)
            if dq is None:
                return []
            return list(dq)[-limit:]


hub = TrainLogHub()
