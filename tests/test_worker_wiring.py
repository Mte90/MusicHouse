

class TestFinishedTrap:
    """T47 reconciliation: on_finished must never silently bind QThread.finished
    (0-arg) — five workers (scan/organize/delete/apply/fingerprint) have their
    own completion signals and would get 0-arg calls."""

    def test_on_finished_raises_instead_of_qthread_finished(self, qapp):
        import pytest

        from musichouse.ui.scan_worker import ScanWorker
        from musichouse.ui.worker_base import wire_worker

        worker = ScanWorker.__new__(ScanWorker)
        with pytest.raises(ValueError, match="extra"):
            wire_worker(worker, on_finished=lambda *a: None)

    def test_completion_via_extra_receives_args(self, qapp):
        from PyQt6.QtCore import pyqtSignal

        from musichouse.ui.worker_base import BaseWorker, wire_worker

        class _ScanLike(BaseWorker):
            scan_finished = pyqtSignal(list, dict)

            def run_impl(self):
                pass

        worker = _ScanLike()
        got = []
        wire_worker(worker, on_progress=lambda m: None,
                    extra={"scan_finished": lambda files, counts: got.append((files, counts))})
        worker.scan_finished.emit(["f"], {"A": 1})
        assert got == [(["f"], {"A": 1})]
        worker.wait(1000)
