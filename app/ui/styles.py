"""Shared Modern Academic theme for the Qt Widgets application."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QMenu, QMessageBox,
    QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)


def heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("heading", True)
    return label


def muted(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("muted", True)
    label.setWordWrap(True)
    return label


def panel() -> QFrame:
    frame = QFrame()
    frame.setObjectName("panel")
    return frame


def page_layout(widget, title: str, description: str) -> QVBoxLayout:
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(24, 22, 24, 24)
    layout.setSpacing(14)
    layout.addWidget(heading(title))
    layout.addWidget(muted(description))
    return layout


def style_table(table, stretch_column: int = 1) -> None:
    table.setAlternatingRowColors(True)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(40)
    header = table.horizontalHeader()
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    header.setStretchLastSection(False)
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(stretch_column, QHeaderView.ResizeMode.Stretch)


def confirm_discard(widget) -> bool:
    return QMessageBox.question(
        widget, "Thay đổi chưa lưu", "Rời trang và bỏ các thay đổi chưa lưu?",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    ) == QMessageBox.StandardButton.Yes


def make_action_menu_button(parent, on_edit, on_delete) -> QWidget:
    """Create a centered '...' button cell that opens an Edit/Delete popup menu."""
    container = QWidget(parent)
    layout = QHBoxLayout(container)
    layout.setContentsMargins(4, 2, 4, 2)
    layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

    btn = QPushButton("...", container)
    btn.setObjectName("rowActionButton")
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setFixedSize(34, 28)

    def _open_menu() -> None:
        menu = QMenu(btn)
        edit_action = menu.addAction("Chỉnh sửa")
        delete_action = menu.addAction("Xóa")
        chosen = menu.exec(btn.mapToGlobal(btn.rect().bottomLeft()))
        if chosen is edit_action:
            on_edit()
        elif chosen is delete_action:
            on_delete()

    btn.clicked.connect(_open_menu)
    layout.addWidget(btn)
    return container


class WorkspacePage(QDialog):
    """Escape must respect the same unsaved-change guard as sidebar navigation."""

    def reject(self) -> None:
        if not self.isWindow() and hasattr(self, "can_leave") and not self.can_leave():
            return
        super().reject()


def show_feedback(widget, level: str, title: str, message: str) -> bool:
    """Show routine notices in the workspace; preserve blocking session-loss notices."""
    from app.utils import session

    ancestor = widget.parentWidget()
    while ancestor is not None and not hasattr(ancestor, "workspace"):
        ancestor = ancestor.parentWidget()
    if ancestor is None or session.current_user is None:
        getattr(QMessageBox, level)(widget, title, message)
        return False

    target = widget.forms.list_page if hasattr(widget, "forms") else widget
    label = target.findChild(QLabel, "pageFeedback", Qt.FindChildOption.FindDirectChildrenOnly)
    if label is None:
        label = QLabel(target)
        label.setObjectName("pageFeedback")
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        target.layout().insertWidget(2, label)
    label.setStyleSheet(
        "background: #EFF6FF; color: #1E40AF; border: 1px solid #BFDBFE; padding: 9px; border-radius: 6px;"
        if level == "information" else
        "background: #FEF2F2; color: #991B1B; border: 1px solid #FECACA; padding: 9px; border-radius: 6px;"
    )
    label.setText(f"{title}: {message}")
    label.show()
    return True


class FormStack(QStackedWidget):
    """Keep the list alive while an add/edit form is open in the same page."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.list_page = QWidget()
        self.addWidget(self.list_page)
        self.form = None

    def open_form(self, form: QDialog, refresh) -> None:
        form.setWindowFlags(Qt.WindowType.Widget)
        form.setMinimumSize(0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(form)
        self.addWidget(scroll)
        self.form = form
        self.setCurrentWidget(scroll)

        def finish(result):
            self.setCurrentWidget(self.list_page)
            self.form = None
            self.removeWidget(scroll)
            scroll.deleteLater()
            if result == QDialog.DialogCode.Accepted:
                refresh()

        form.finished.connect(finish)

    def can_leave(self) -> bool:
        if self.form is None:
            return True
        if not confirm_discard(self):
            return False
        self.form.reject()
        return True


DIALOG_STYLE = """
    QMainWindow, QDialog, QWidget#dashboardRoot, QWidget#workspace,
    QWidget#overviewPage { background: #F8FAFC; }
    QWidget { font-family: "Segoe UI"; font-size: 13px; color: #0F172A; }
    QLabel { background: transparent; }
    QLabel[heading="true"] { font-size: 25px; font-weight: 650; color: #0F172A; }
    QLabel[muted="true"] { color: #475569; font-size: 12px; }
    QLabel[metric="true"] { font-size: 28px; font-weight: 650; color: #0F172A; }
    QLabel[section="true"] { font-size: 15px; font-weight: 650; }
    QLabel#navSection { color: #64748B; font-size: 11px; font-weight: 650; }
    QLabel#roleBadge { color: #1D4ED8; background: #EFF6FF;
                        border-radius: 5px; padding: 4px 8px; font-weight: 600; }
    QFrame#panel, QGroupBox { background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 8px; }
    QGroupBox { margin-top: 13px; padding-top: 12px; font-weight: 600; }
    QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; color: #334155; }
    QFrame#sidebar, QFrame#topbar { background: #FFFFFF; }
    QFrame#sidebar { border-right: 1px solid #E2E8F0; }
    QFrame#topbar { border-bottom: 1px solid #E2E8F0; }
    QLabel#brandMark { background: #2563EB; color: white; font-size: 15px;
                        font-weight: 700; padding: 8px 10px; border-radius: 7px; }
    QLabel#brandName { font-size: 16px; font-weight: 700; }
    QLineEdit, QComboBox, QDateEdit, QSpinBox {
        color: #0F172A; background: #FFFFFF; border: 1px solid #CBD5E1;
        border-radius: 6px; min-height: 32px; padding: 3px 9px;
        selection-background-color: #2563EB; selection-color: white;
    }
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus {
        border: 1px solid #2563EB; background: #F8FAFC;
    }
    QLineEdit:read-only, QLineEdit:disabled, QComboBox:disabled,
    QDateEdit:disabled, QSpinBox:disabled { color: #64748B; background: #F1F5F9; }
    QCheckBox:disabled { color: #64748B; }
    QComboBox QAbstractItemView { color: #0F172A; background: #FFFFFF;
        selection-background-color: #DBEAFE; selection-color: #1D4ED8; }
    QPushButton {
        color: #334155; background: #FFFFFF; border: 1px solid #CBD5E1;
        border-radius: 6px; min-height: 34px; padding: 3px 13px; font-weight: 600;
    }
    QPushButton:hover { background: #F1F5F9; border-color: #94A3B8; }
    QPushButton:pressed { background: #E2E8F0; }
    QPushButton:focus { border: 1px solid #2563EB; }
    QPushButton[variant="primary"], QPushButton#primaryButton,
    QPushButton#saveAccountButton, QPushButton#changePasswordButton,
    QPushButton#addAccountButton, QPushButton#backupButton {
        color: #FFFFFF; background: #2563EB; border-color: #2563EB;
    }
    QPushButton[variant="primary"]:hover, QPushButton#primaryButton:hover,
    QPushButton#saveAccountButton:hover, QPushButton#changePasswordButton:hover,
    QPushButton#addAccountButton:hover, QPushButton#backupButton:hover {
        background: #1D4ED8; border-color: #1D4ED8;
    }
    QPushButton[variant="danger"] { background: white; color: #B91C1C; border-color: #FECACA; }
    QPushButton[variant="danger"]:hover { background: #FEF2F2; border-color: #DC2626; }
    QPushButton[variant="danger_solid"] { color: #FFFFFF; background: #DC2626; border-color: #DC2626; }
    QPushButton[variant="danger_solid"]:hover { background: #B91C1C; border-color: #B91C1C; }
    QPushButton#rowActionButton {
        min-height: 24px; padding: 0 6px; border-radius: 6px;
        color: #334155; background: #F8FAFC; border: 1px solid #CBD5E1; font-weight: 700;
    }
    QPushButton#rowActionButton:hover { background: #E2E8F0; border-color: #94A3B8; color: #0F172A; }
    QMenu {
        background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px; padding: 4px;
    }
    QMenu::item { padding: 7px 18px; border-radius: 5px; color: #0F172A; }
    QMenu::item:selected { background: #EFF6FF; color: #1D4ED8; }
    QPushButton#restoreButton { color: white; background: #B91C1C; border-color: #B91C1C; }
    QPushButton#restoreButton:hover { background: #991B1B; }
    QPushButton:disabled, QPushButton[variant="primary"]:disabled,
    QPushButton[variant="danger"]:disabled, QPushButton[variant="danger_solid"]:disabled,
    QPushButton#restoreButton:disabled {
        color: #64748B; background: #F1F5F9; border-color: #E2E8F0;
    }
    QPushButton#actionButton, QPushButton#overviewButton, QPushButton#logoutButton {
        text-align: left; background: transparent; color: #475569; border: 1px solid transparent;
        padding: 4px 10px; border-radius: 6px; font-weight: 500;
    }
    QPushButton#actionButton:hover, QPushButton#overviewButton:hover, QPushButton#logoutButton:hover {
        color: #1D4ED8; background: #F1F5F9;
    }
    QPushButton#actionButton:checked, QPushButton#overviewButton:checked {
        color: #1D4ED8; background: #EFF6FF; border-color: #DBEAFE; font-weight: 650;
    }
    QPushButton#actionButton:focus, QPushButton#overviewButton:focus, QPushButton#logoutButton:focus {
        border-color: #2563EB;
    }
    QPushButton#undoHistoryButton:checked {
        color: #1D4ED8; background: #EFF6FF; border-color: #BFDBFE;
    }
    QListWidget#undoHistoryList { background: #FFFFFF; border: 0; border-bottom: 1px solid #E2E8F0; padding: 4px 20px; }
    QListWidget#undoHistoryList::item { padding: 7px 4px; border-bottom: 1px solid #F1F5F9; }
    QTableWidget, QTextBrowser {
        color: #0F172A; background: #FFFFFF; alternate-background-color: #F8FAFC;
        gridline-color: #E2E8F0; border: 1px solid #E2E8F0; border-radius: 6px;
        selection-background-color: #DBEAFE; selection-color: #1E40AF;
    }
    QTableWidget::item { padding: 5px; border-bottom: 1px solid #F1F5F9; }
    QHeaderView::section { color: #334155; background: #F1F5F9; border: 0;
        border-bottom: 1px solid #E2E8F0; padding: 9px; font-weight: 650; }
    QProgressBar { background: #E2E8F0; border: 0; border-radius: 4px; color: #334155; }
    QProgressBar::chunk { background: #2563EB; border-radius: 4px; }
    QScrollArea { border: 0; background: transparent; }
"""
