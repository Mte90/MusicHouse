"""Shared base class for QThread worker patterns."""


import logging

from PyQt6.QtCore import QObject, QThread, pyqtSignal

logger = logging.getLogger(__name__)


def wire_worker(worker: QObject, *, on_progress=None, on_error=None, on_finished=None, extra=None) -> None:
    """Wire up worker signals to optional slot functions.
    
    Connects worker signals to provided slot callbacks using getattr guards.
    Only connects when BOTH the signal exists on the worker AND the slot is not None.
    
    Signal mappings:
        - on_progress  -> worker.progress
        - on_error     -> worker.error
        - on_finished  -> worker.finished
        - extra items -> worker.<name> (where <name> is the extra key)
    
    Safety:
        - Silently skips signal names that don't exist on the worker class
        - Silently skips None slots
        - All connections happen in the current thread (caller's thread)
    
    Args:
        worker: QObject or BaseWorker instance to wire up
        on_progress: Slot for progress signal (str message)
        on_error: Slot for error signal (str message)
        on_finished: Slot for finished signal (any result)
        extra: Dictionary of {signal_name: slot} for custom signals
    
    Example:
        >>> self._worker = SomeWorker()
        >>> wire_worker(self._worker, on_progress=self._on_progress, on_error=self._on_error)
        >>> self._worker.start()
    """
    # Standard signals with their parameter signatures.
    # NOTE: 'finished' is NOT mapped implicitly. QThread already provides a
    # 0-arg `finished` signal, so getattr(worker, "finished") ALWAYS succeeds
    # and would silently connect completion slots to the wrong signal (the
    # T47 bug class: _on_scan_finished(files, counts) called with 0 args).
    # Completion signals must be wired explicitly via extra={...}.
    _SIGNAL_MAP = {
        'progress': on_progress,
        'error': on_error,
    }
    if on_finished is not None:
        raise ValueError(
            "on_finished is not wired implicitly: QThread.finished (0-arg) would "
            "shadow real completion signals. Pass the worker's own completion "
            'signal via extra, e.g. extra={"scan_finished": slot}'
        )
    
    # Connect standard signals
    for signal_name, slot in _SIGNAL_MAP.items():
        if slot is None:
            continue
        worker_signal = getattr(worker, signal_name, None)
        if worker_signal is not None:
            worker_signal.connect(slot)
    
    # Connect extra custom signals
    if extra is None:
        return
    for signal_name, slot in extra.items():
        if slot is None:
            continue
        worker_signal = getattr(worker, signal_name, None)
        if worker_signal is not None and hasattr(worker, signal_name):
            worker_signal.connect(slot)


class BaseWorker(QThread):
    """Shared base for worker threads with stop flag and error handling.
    
    Provides:
    - Stop flag with stop() method
    - _check_stopped() helper for loop interruption
    - run_safe() template wrapping run_impl() with try/except
    - Standard error signal for exceptions
    
    Subclasses must:
    - Declare their own signals as class attributes
    - Implement run_impl() with their work logic
    - Override stop() only if they need different semantics (e.g. calling quit())
    """
    
    # Generic error signal - subclasses override if they need different signatures
    error = pyqtSignal(str)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._stop_flag = False
    
    def stop(self):
        """Request stop of the worker. Called from GUI thread.
        
        Subclasses that need to interrupt blocking operations should override
        to also call self.quit() after setting the flag.
        """
        self._stop_flag = True
    
    def is_stopped(self) -> bool:
        """Check if stop has been requested."""
        return self._stop_flag
    
    def _check_stopped(self) -> bool:
        """Check stop flag and return True if stopped.
        
        Helper for loop interruption:
            if self._check_stopped():
                break
        """
        return self._stop_flag
    
    def run(self):
        """Template method wrapping run_impl() with error handling."""
        try:
            self.run_impl()
        except Exception as e:  # noqa: BLE001 - top-level worker safety net
            logger.error(f"Error in worker: {e}")
            self.error.emit(str(e))
    
    def run_impl(self):
        """Implement work logic here. Override in subclasses.
        
        This is where subclasses put their actual work. The run() method
        wraps this with try/except for safety.
        """
        raise NotImplementedError("Subclasses must implement run_impl()")
