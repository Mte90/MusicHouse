"""Shared base class for QThread worker patterns."""

import logging

from PyQt6.QtCore import QThread, pyqtSignal

logger = logging.getLogger(__name__)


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
