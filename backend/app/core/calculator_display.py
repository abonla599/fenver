"""Request-local observation of a single built-in calculation, never a trace parser."""
import math
import os
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


def calculator_write_enabled():
    """Gate new associations only. Existing records must remain readable on rollback."""
    return os.getenv("FENVER_CALCULATOR_DISPLAY_WRITE") == "1"


def valid_number(value):
    # Keep even arbitrary-precision integers lossless, with bounded conversion.
    return ((type(value) is int and value.bit_length() <= 4096)
            or (type(value) is float and math.isfinite(value)))


@dataclass
class Calculation:
    attempts: int = 0
    eligible: bool = True
    value: int | float | None = None
    completed: bool = False

    def for_answer(self):
        # Writers remain disabled until a dual-format reader has been deployed,
        # verified and established as the oldest supported server rollback.
        if not calculator_write_enabled():
            return None
        return self.value if self.eligible and self.completed and self.attempts == 1 else None


_current = ContextVar("chat_calculation", default=None)


@contextmanager
def capture():
    observation = Calculation()
    token = _current.set(observation)
    try:
        yield observation
    finally:
        _current.reset(token)


def candidate(name, complete_call):
    observation = _current.get()
    if observation is not None:
        # Count before approval, parsing and guards. Mixed tools are ambiguous.
        observation.attempts += 1
        observation.eligible = (observation.attempts == 1 and name == "calculator" and complete_call)


def observe(response):
    observation = _current.get()
    if observation is not None and observation.eligible and observation.attempts == 1:
        if observation.value is not None:
            observation.eligible = False
        elif response.success is True and valid_number(response.data):
            observation.value = response.data


def finish(text):
    observation = _current.get()
    if observation is not None and isinstance(text, str) and text.strip():
        observation.completed = True
