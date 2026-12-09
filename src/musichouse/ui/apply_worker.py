"""QThread worker for applying file moves and folder renames."""

import os
import shutil
from pathlib import Path

from PyQt6.QtCore import pyqtSignal

from musichouse import log_setup as logging
from musichouse.ui.worker_base import BaseWorker

logger = logging.get_logger(__name__)


class ApplyWorker(BaseWorker):
    """Worker thread that applies file moves and folder renames.

    Processes a list of actions (move or rename) suggested by the AI folder
    organization feature. Emits per-action results and a final count signal.
    """

    file_applied = pyqtSignal(str, bool, str)  # (path, success, error_message)
    apply_finished = pyqtSignal(int)  # (count of successfully applied actions)

    def __init__(self, actions: list[dict], base_path: Path, parent=None):
        """Initialize the worker.

        Args:
            actions: List of action dicts with keys:
                - "type": "move" or "rename"
                - "from": source path (str)
                - "to": destination path (str)
            base_path: Base path for containment validation.
            parent: Parent QObject.
        """
        super().__init__(parent)
        self._actions = actions
        self._base_path = base_path.resolve()
        self._applied_count = 0

    def _is_within_base(self, path: Path) -> bool:
        """Check if path is within base_path."""
        try:
            path.resolve().relative_to(self._base_path)
            return True
        except ValueError:
            return False

    def _apply_move(self, src: str, dst: str) -> tuple[bool, str]:
        """Apply a move action, returning (success, error_message).

        Creates destination directory if needed, then moves the file.
        Validates containment and checks destination existence.
        """
        src_path = Path(src).resolve()
        dst_path = Path(dst).resolve()

        if not self._is_within_base(src_path):
            return False, f"Source path outside base: {src}"
        if not self._is_within_base(dst_path):
            return False, f"Destination path outside base: {dst}"
        if dst_path.exists():
            return False, f"Destination already exists: {dst}"

        try:
            dst_dir = os.path.dirname(dst)
            if dst_dir and not os.path.exists(dst_dir):
                os.makedirs(dst_dir, exist_ok=True)
                logger.info(f"Created destination directory: {dst_dir}")

            shutil.move(str(src_path), str(dst_path))
            logger.info(f"Moved: {src_path.name} -> {dst_path.name}")
            return True, ""
        except Exception as e:  # noqa: BLE001
            logger.error(f"Failed to move {src_path.name}: {e}")
            return False, str(e)

    def _apply_rename(self, src: str, dst: str) -> tuple[bool, str]:
        """Apply a rename action, returning (success, error_message).

        Renames a file or directory. Parent directory of dst must exist.
        Validates containment and checks destination existence.
        """
        src_path = Path(src).resolve()
        dst_path = Path(dst).resolve()

        if not self._is_within_base(src_path):
            return False, f"Source path outside base: {src}"
        if not self._is_within_base(dst_path):
            return False, f"Destination path outside base: {dst}"
        if dst_path.exists():
            return False, f"Destination already exists: {dst}"

        try:
            src_path.rename(dst_path)
            logger.info(f"Renamed: {src_path.name} -> {dst_path.name}")
            return True, ""
        except Exception as e:  # noqa: BLE001
            logger.error(f"Failed to rename {src_path.name}: {e}")
            return False, str(e)

    def run_impl(self):
        """Apply each action in the list.

        Checks stop flag between actions. Emits file_applied per action.
        Emits apply_finished with success count at the end.
        """
        for action in self._actions:
            if self._check_stopped():
                logger.info("ApplyWorker stopped by user")
                break

            action_type = action.get("type")
            src = action.get("from")
            dst = action.get("to")

            if not src or not dst:
                logger.warning(f"Invalid action (missing src or dst): {action}")
                self.file_applied.emit(src or dst or "", False, "Invalid action: missing src or dst")
                continue

            # Guard: check source existence before attempting operation
            if not os.path.exists(src):
                self.file_applied.emit(src, False, "Source not found")
                logger.warning(f"Source not found, skipping: {Path(src).name}")
                continue

            if action_type == "move":
                success, error_msg = self._apply_move(src, dst)
            elif action_type == "rename":
                success, error_msg = self._apply_rename(src, dst)
            else:
                logger.warning(f"Unknown action type: {action_type}")
                self.file_applied.emit(src, False, f"Unknown action type: {action_type}")
                continue

            if success:
                self._applied_count += 1
                self.file_applied.emit(src, True, "")
            else:
                self.file_applied.emit(src, False, error_msg)

        self.apply_finished.emit(self._applied_count)
        logger.info(f"ApplyWorker completed: {self._applied_count} actions applied")
