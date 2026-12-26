"""Process-local chronology for automatic chat-to-task linkage.

Wall clock changes and monotonic resets on reboot cannot make an old message
appear to have been sent after the current task attempt. Explicit input may
still be associated by the owner; automatic input requires this epoch/tick.
"""
import time
import uuid

_EPOCH = uuid.uuid4().hex


def stamp():
    return _EPOCH, time.monotonic_ns()


def after_attempt(source_epoch, source_tick, attempt_epoch, attempt_tick):
    return (source_epoch == attempt_epoch == _EPOCH
            and type(source_tick) is int and type(attempt_tick) is int
            and 0 <= attempt_tick <= source_tick)
