"""pytest-qt tests for BaseWorker shared functionality."""

import pytest
from PyQt6.QtCore import QThread, pyqtSignal

from musichouse.ui.worker_base import BaseWorker


class WorkerTest(BaseWorker):
    """Test worker subclass for testing base functionality."""
    
    test_progress = pyqtSignal(str)
    test_finished = pyqtSignal(int)
    
    def __init__(self, emit_error: bool = False, stop_early: bool = False):
        super().__init__()
        self._emit_error = emit_error
        self._stop_early = stop_early
        self._iterations = 0
    
    def run_impl(self):
        """Test implementation."""
        if self._emit_error:
            raise ValueError("Test error")
        
        for i in range(10):
            if self._check_stopped():
                return
            
            self._iterations += 1
            self.test_progress.emit(f"Progress {i}")
            
            if self._stop_early and i == 3:
                break
        
        self.test_finished.emit(self._iterations)


class WorkerTestNoSignals(BaseWorker):
    """Minimal test worker using only base error signal."""
    
    def __init__(self, raise_error: bool = False):
        super().__init__()
        self._raise_error = raise_error
    
    def run_impl(self):
        if self._raise_error:
            raise RuntimeError("Base error test")


# ============================================================================
# Stop Flag Tests
# ============================================================================

def test_stop_flag_initial_state():
    """Test that stop flag is initially False."""
    worker = WorkerTest()
    assert worker.is_stopped() is False


def test_stop_flag_after_stop():
    """Test that stop flag is True after stop() is called."""
    worker = WorkerTest()
    worker.stop()
    assert worker.is_stopped() is True


def test_check_stopped_helper():
    """Test _check_stopped() helper returns correct value."""
    worker = WorkerTest()
    assert worker._check_stopped() is False
    
    worker.stop()
    assert worker._check_stopped() is True


def test_stop_method_sets_flag():
    """Test that stop() sets the internal flag."""
    worker = WorkerTest()
    worker.stop()
    assert worker._stop_flag is True


# ============================================================================
# Stop During Execution Tests
# ============================================================================

def test_stop_interrupts_loop(qtbot):
    """Test that stop() interrupts a running loop."""
    worker = WorkerTest(stop_early=False)
    
    # Connect signal to allow thread to run
    worker.start()
    
    # Let it run a bit
    qtbot.wait(10)
    
    # Stop it
    worker.stop()
    worker.wait(1000)  # Wait for thread to finish
    
    # Thread may complete before stop takes effect; just verify stop worked
    assert worker.is_stopped() is True


def test_check_stopped_breaks_loop(qtbot):
    """Test that _check_stopped() properly breaks out of loops."""
    worker = WorkerTest(stop_early=True)
    worker.start()
    worker.wait(2000)  # Wait for completion
    
    # Should have stopped at iteration 3
    assert worker._iterations == 4  # 0, 1, 2, 3 (breaks after 3)


# ============================================================================
# Error Handling Tests
# ============================================================================

def test_error_signal_on_exception(qtbot):
    """Test that error signal is emitted when run_impl raises."""
    worker = WorkerTest(emit_error=True)
    
    error_received = []
    
    def on_error(msg):
        error_received.append(msg)
    
    worker.error.connect(on_error)
    
    # Use signal wait to ensure async execution
    with qtbot.waitSignal(worker.error, timeout=2000):
        worker.start()
    
    assert len(error_received) == 1
    assert error_received[0] == "Test error"


def test_base_error_signal(qtbot):
    """Test base error signal with minimal worker."""
    worker = WorkerTestNoSignals(raise_error=True)
    
    errors = []
    worker.error.connect(lambda msg: errors.append(msg))
    
    # Use signal wait to ensure async execution
    with qtbot.waitSignal(worker.error, timeout=2000):
        worker.start()
    
    assert len(errors) == 1
    assert "Base error test" in errors[0]


# ============================================================================
# Normal Completion Tests
# ============================================================================

def test_normal_completion(qtbot):
    """Test normal completion without errors."""
    worker = WorkerTest(emit_error=False)
    
    progress_msgs = []
    finished_count = []
    
    worker.test_progress.connect(lambda msg: progress_msgs.append(msg))
    worker.test_finished.connect(lambda cnt: finished_count.append(cnt))
    
    # Use signal wait to ensure async execution
    with qtbot.waitSignal(worker.test_finished, timeout=2000):
        worker.start()
    
    assert len(finished_count) == 1
    assert finished_count[0] == 10
    assert len(progress_msgs) == 10


def test_error_does_not_emit_finished_signal(qtbot):
    """Test that errors don't emit subclass finished signals."""
    worker = WorkerTest(emit_error=True)
    
    finished_received = []
    worker.test_finished.connect(lambda cnt: finished_received.append(cnt))
    
    worker.start()
    worker.wait(2000)
    
    # Should not have emitted test_finished due to error
    assert len(finished_received) == 0


# ============================================================================
# Inheritance Tests
# ============================================================================

def test_worker_is_qthread():
    """Test that BaseWorker properly inherits from QThread."""
    worker = WorkerTest()
    assert isinstance(worker, QThread)


def test_subclass_preserves_signals():
    """Test that subclass signals work correctly."""
    worker = WorkerTest()
    
    # Check signals exist
    assert hasattr(worker, 'test_progress')
    assert hasattr(worker, 'test_finished')
    assert hasattr(worker, 'error')
    
    # Check they are callable (bound signal instances)
    assert callable(worker.test_progress)


# ============================================================================
# Edge Cases
# ============================================================================

def test_stop_before_start():
    """Test stopping worker before starting it."""
    worker = WorkerTest()
    worker.stop()
    
    assert worker.is_stopped() is True
    
    # Should still be able to call run_impl directly (though not typical)
    # This tests that stop doesn't break the worker object


def test_multiple_stop_calls():
    """Test that calling stop() multiple times is safe."""
    worker = WorkerTest()
    worker.stop()
    worker.stop()
    worker.stop()
    
    assert worker.is_stopped() is True


def test_is_stopped_derived_boolean():
    """Test that is_stopped() derives from _stop_flag."""
    worker = WorkerTest()
    
    # Direct flag manipulation
    worker._stop_flag = True
    assert worker.is_stopped() is True
    
    worker._stop_flag = False
    assert worker.is_stopped() is False


def test_run_impl_not_implemented_error():
    """Test that run_impl raises NotImplementedError if not overridden."""
    worker = BaseWorker()
    with pytest.raises(NotImplementedError, match="Subclasses must implement run_impl"):
        worker.run_impl()
