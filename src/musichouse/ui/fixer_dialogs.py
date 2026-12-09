"""Failure summary dialog for the Fixer tab.

Owns the _show_failure_summary dialog builder (T43: failure grouping by error type).
"""
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QMessageBox,
    QTextEdit,
    QVBoxLayout,
)


def show_dry_run_preview(parent, files_to_fix: list[dict]) -> bool:
    """Show a modal summary dialog before starting auto-fix all.
    
    Args:
        parent: Parent widget for the dialog.
        files_to_fix: List of entry dicts with path, filename, existing_artist, 
                     existing_title, suggested_artist, suggested_title keys.
    
    Returns:
        True if user clicked Apply, False if Cancelled.
    """
    total_count = len(files_to_fix)
    
    # Build preview lines (first 50 capped)
    preview_lines = []
    for entry in files_to_fix[:50]:
        filename = entry["filename"]
        current_artist = entry.get("current_artist") or entry["existing_artist"] or entry["suggested_artist"]
        current_title = entry.get("current_title") or entry["existing_title"] or entry["suggested_title"]
        suggested_artist = entry["suggested_artist"]
        suggested_title = entry["suggested_title"]
        preview_lines.append(f"{filename}: {current_artist} / {current_title} → {suggested_artist} / {suggested_title}")
    
    # Build summary text
    summary_text = "<b>Auto-Fix All Preview</b><br/>"
    summary_text += f"Planned changes: {total_count} files<br/><br/>"
    
    if len(files_to_fix) > 50:
        summary_text += "Showing first 50 changes:<br/>"
    else:
        summary_text += "Changes:<br/>"
    
    # Add preview lines
    preview_html = "<br/>".join(preview_lines)
    
    # Create dialog
    dialog = QDialog(parent)
    dialog.setWindowTitle("Auto-Fix All Preview")
    dialog.setMinimumSize(700, 500)
    
    layout = QVBoxLayout(dialog)
    
    # Summary label
    summary_label = QLabel(summary_text)
    summary_label.setWordWrap(True)
    layout.addWidget(summary_label)
    
    # Preview text
    preview_text = QTextEdit()
    preview_text.setReadOnly(True)
    preview_text.setHtml(preview_html)
    preview_text.setMinimumHeight(300)
    layout.addWidget(preview_text)
    
    if len(files_to_fix) > 50:
        more_text = QLabel(f"<i>+{len(files_to_fix) - 50} more files not shown</i>")
        layout.addWidget(more_text)
    
    # Button box
    button_box = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Cancel
    )
    button_box.button(QDialogButtonBox.StandardButton.Apply).setText("Apply")
    button_box.accepted.connect(dialog.accept)
    button_box.rejected.connect(dialog.reject)
    layout.addWidget(button_box)
    
    # Show modal dialog and return result
    result = dialog.exec()
    return result == QDialog.DialogCode.Accepted


def show_failure_summary(parent, failures: list[tuple[str, str, str]], success_count: int) -> None:
    """Show a non-modal summary dialog with failure details grouped by error type.

    Args:
        parent: Parent widget for the dialog.
        failures: List of (filename, error_type, error_message) tuples.
        success_count: Number of successfully fixed files.
    """
    failure_count = len(failures)

    # Create summary message
    summary_text = "<b>Fix Complete</b><br/>"
    summary_text += f"Fixed: {success_count} files<br/>"
    summary_text += f"Failed: {failure_count} files"

    if failure_count == 0:
        # No failures - show simple success message
        msg = QMessageBox(parent)
        msg.setWindowTitle("Fix Complete")
        msg.setIcon(QMessageBox.Icon.Information)
        msg.setText(f"Successfully fixed {success_count} files.")
        msg.exec()
        return

    # Create custom dialog for failures
    dialog = QDialog(parent)
    dialog.setWindowTitle("Fix Complete - Some Files Failed")
    dialog.setMinimumSize(600, 400)

    layout = QVBoxLayout(dialog)

    # Summary label
    summary_label = QLabel(summary_text)
    summary_label.setWordWrap(True)
    layout.addWidget(summary_label)

    # T43: Group failures by error type
    layout.addWidget(QLabel("<b>Failed Files by Error Type:</b>"))
    failure_text = QTextEdit()
    failure_text.setReadOnly(True)
    failure_text.setMinimumHeight(200)

    # Group by error type
    error_groups: dict[str, list[tuple[str, str]]] = {}
    for filename, error_type, error_msg in failures:
        if error_type not in error_groups:
            error_groups[error_type] = []
        error_groups[error_type].append((filename, error_msg))

    # Format grouped failures
    error_type_labels = {
        "corrupted": "🔴 Corrupted Files",
        "deleted": "📁 File No Longer Exists",
        "locked": "🔒 File Locked",
        "readonly": "🔐 Read-Only File",
        "write_error": "⚠️ Write Error"
    }

    failure_html = []
    for error_type, files in error_groups.items():
        label = error_type_labels.get(error_type, f"{error_type.title()} Errors")
        failure_html.append(f"<h4>{label}</h4><ul>")
        for filename, error_msg in files:
            failure_html.append(f"<li><b>{filename}</b>: {error_msg}</li>")
        failure_html.append("</ul>")

    failure_text.setHtml("<br/>".join(failure_html))
    layout.addWidget(failure_text)

    # OK button
    button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
    button_box.accepted.connect(dialog.accept)
    layout.addWidget(button_box)

    # Show dialog (non-modal since it's a QDialog with parent)
    dialog.exec()
