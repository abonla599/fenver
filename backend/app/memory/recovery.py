"""Bounded, single-flight recovery of an unavailable existing memory backend."""
from threading import Event, Lock, Thread


class MemoryRecoveryWorker:
    """Run at most one worker; stop joins the current attempt before data lock release.

    The factory must use bounded upstream timeouts, verify the existing collection,
    and never create or switch a durable embedding space.
    """
    def __init__(self, factory, publish, report_failure, can_retry,
                 delays=(10, 30, 60)):
        self._factory = factory
        self._publish = publish
        self._report_failure = report_failure
        self._can_retry = can_retry
        self._delays = tuple(delays)
        self._cancel = Event()
        self._lock = Lock()
        self._thread = None

    def start(self):
        with self._lock:
            if self._thread is not None or self._cancel.is_set():
                return False
            self._thread = Thread(target=self._run, name="memory-recovery", daemon=True)
            self._thread.start()
            return True

    def stop(self):
        with self._lock:
            self._cancel.set()
            thread = self._thread
        if thread is not None:
            thread.join()

    def _run(self):
        for delay in self._delays:
            if self._cancel.wait(delay):
                return
            try:
                manager = self._factory()
            except Exception as error:
                with self._lock:
                    if self._cancel.is_set():
                        return
                    self._report_failure(error)
                if not self._can_retry(error):
                    return
                continue
            with self._lock:
                if not self._cancel.is_set():
                    self._publish(manager)
            return
