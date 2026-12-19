"""Shared role-specific navigation and workspace."""

from datetime import timezone

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox,
    QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from app.models.user import User
from app.services import undo_service
from app.ui.change_password import ChangePasswordDialog
from app.ui.styles import DIALOG_STYLE, heading, muted, panel
from app.utils import session


class DashboardWindow(QMainWindow):
    logout_requested = Signal()
    GROUPS = (
        ("DANH MỤC", ("Quản lý lớp", "Quản lý sinh viên", "Quản lý giảng viên", "Quản lý môn học")),
        ("NGHIỆP VỤ", ("Hồ sơ cá nhân", "Hồ sơ & Lớp học", "Phân công & Lớp dạy",
                       "Phân công giảng dạy", "Nhập điểm", "Bảng điểm cá nhân", "Báo cáo / In ấn")),
        ("HỆ THỐNG", ("Quản lý tài khoản", "Sao lưu / Phục hồi", "Đổi mật khẩu")),
    )

    def __init__(self, user: User, title: str, actions: tuple[str, ...]) -> None:
        super().__init__()
        self.user = user
        self._active_action = None
        self._action_buttons = {}
        self.setWindowTitle(f"Quản lý điểm sinh viên | {title}")
        self.setMinimumSize(1000, 640)
        self.resize(1280, 820)

        container = QWidget()
        container.setObjectName("dashboardRoot")
        root = QHBoxLayout(container)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(12, 20, 12, 14)
        side_layout.setSpacing(5)
        brand = QLabel("QLDSV")
        brand.setObjectName("brandMark")
        side_layout.addWidget(brand, alignment=Qt.AlignmentFlag.AlignLeft)
        side_layout.addWidget(muted("Quản lý điểm sinh viên"))
        side_layout.addSpacing(18)
        self._nav_group = QButtonGroup(self)
        self._overview_button = QPushButton("Tổng quan")
        self._overview_button.setObjectName("overviewButton")
        self._overview_button.setCheckable(True)
        self._overview_button.clicked.connect(self._show_overview)
        self._nav_group.addButton(self._overview_button)
        side_layout.addWidget(self._overview_button)
        self._overview_button.setChecked(True)
        for group_title, group_actions in self.GROUPS:
            available = [action for action in group_actions if action in actions]
            if not available:
                continue
            caption = QLabel(group_title)
            caption.setObjectName("navSection")
            side_layout.addSpacing(12)
            side_layout.addWidget(caption)
            for action in available:
                button = QPushButton(action)
                button.setObjectName("actionButton")
                button.setCheckable(True)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(lambda _checked=False, name=action: self._navigate(name))
                self._nav_group.addButton(button)
                self._action_buttons[action] = button
                side_layout.addWidget(button)
        side_layout.addStretch()
        logout_button = QPushButton("Đăng xuất")
        logout_button.setObjectName("logoutButton")
        logout_button.clicked.connect(self._logout)
        side_layout.addWidget(logout_button)
        side_scroll = QScrollArea()
        side_scroll.setWidgetResizable(True)
        side_scroll.setFixedWidth(218)
        side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        side_scroll.setWidget(sidebar)
        root.addWidget(side_scroll)

        content = QVBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(0)
        topbar = QFrame()
        topbar.setObjectName("topbar")
        top_layout = QHBoxLayout(topbar)
        top_layout.setContentsMargins(24, 12, 24, 12)
        self.breadcrumb = QLabel("Tổng quan")
        self.breadcrumb.setProperty("section", True)
        top_layout.addWidget(self.breadcrumb)
        top_layout.addStretch()
        if user.role == "Admin":
            self.undo_committed_button = QPushButton("Hoàn tác")
            self.undo_committed_button.setObjectName("undoCommittedButton")
            self.undo_committed_button.setEnabled(False)
            self.undo_committed_button.clicked.connect(self._undo_latest)
            top_layout.addWidget(self.undo_committed_button)
            self.undo_history_button = QPushButton("Lịch sử (0)")
            self.undo_history_button.setObjectName("undoHistoryButton")
            self.undo_history_button.setCheckable(True)
            top_layout.addWidget(self.undo_history_button)
        account_name = QLabel(user.full_name or user.username)
        account_name.setObjectName("accountName")
        account_name.setToolTip(f"SQL Login: {user.login_name}\nDatabase User: {user.username}")
        top_layout.addWidget(account_name)
        role_label = QLabel({"Admin": "Admin", "GiangVien": "Giảng viên", "SinhVien": "Sinh viên"}.get(user.role, user.role))
        role_label.setObjectName("roleBadge")
        top_layout.addWidget(role_label)
        content.addWidget(topbar)
        if user.role == "Admin":
            self._undo_entries = []
            self._undo_history = QListWidget()
            self._undo_history.setObjectName("undoHistoryList")
            self._undo_history.setAccessibleName("Lịch sử hoàn tác, mới nhất trước")
            self._undo_history.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
            self._undo_history.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self._undo_history.setTextElideMode(Qt.TextElideMode.ElideRight)
            self._undo_history.hide()
            self.undo_history_button.toggled.connect(self._undo_history.setVisible)
            content.addWidget(self._undo_history)
            self._undo_status = QLabel()
            self._undo_status.setWordWrap(True)
            self._undo_status.setTextFormat(Qt.TextFormat.PlainText)
            self._undo_status.hide()
            content.addWidget(self._undo_status)

        self.workspace = QStackedWidget()
        self.workspace.setObjectName("workspace")
        self.overview = QScrollArea()
        self.overview.setWidgetResizable(True)
        overview_page = QWidget()
        overview_page.setObjectName("overviewPage")
        self.overview_layout = QVBoxLayout(overview_page)
        self.overview_layout.setContentsMargins(24, 22, 24, 24)
        self.overview_layout.setSpacing(18)
        self.overview.setWidget(overview_page)
        self.workspace.addWidget(self.overview)
        content.addWidget(self.workspace, 1)
        root.addLayout(content, 1)
        self.setCentralWidget(container)
        self.setStyleSheet(DIALOG_STYLE)
        if user.role == "Admin":
            session.events.undo_changed.connect(self._refresh_undo_history)
            self._refresh_undo_history()

        self.overview_layout.addWidget(heading("Tổng quan hệ thống" if user.role == "Admin" else title))
        self.overview_layout.addWidget(muted("Theo dõi dữ liệu và truy cập các nghiệp vụ quản lý."
                                             if user.role == "Admin" else f"Xin chào, {user.full_name or user.username}."))
        if user.role != "Admin":
            frame = panel()
            shortcuts = QVBoxLayout(frame)
            shortcuts.setContentsMargins(18, 16, 18, 16)
            shortcuts.addWidget(heading("Công việc của bạn"))
            for action in actions:
                if action == "Đổi mật khẩu":
                    continue
                btn = QPushButton(action)
                btn.clicked.connect(lambda _checked=False, name=action: self._navigate(name))
                shortcuts.addWidget(btn)
            self.overview_layout.addWidget(frame)
            self.overview_layout.addStretch()

    def _refresh_undo_history(self) -> None:
        self._undo_entries = []
        self._undo_history.clear()
        self._undo_status.hide()
        try:
            self._undo_entries = undo_service.history()
        except (undo_service.UndoError, PermissionError):
            self._undo_history.addItem("Không thể tải lịch sử hoàn tác.")
        else:
            if not self._undo_entries:
                self._undo_history.addItem("Chưa có thao tác nào trong phiên này.")
            for index, entry in enumerate(self._undo_entries):
                prefix = "Tiếp theo  ·  " if index == 0 else ""
                local_time = entry.created_at.replace(tzinfo=timezone.utc).astimezone()
                description = f"{local_time:%H:%M:%S}  ·  {prefix}{entry.description}"
                self._undo_history.addItem(description)
                self._undo_history.item(index).setToolTip(description)
        visible_rows = min(5, self._undo_history.count())
        self._undo_history.setFixedHeight(min(144, 12 + sum(self._undo_history.sizeHintForRow(i) for i in range(visible_rows))))
        count = len(self._undo_entries)
        self.undo_history_button.setText(f"Lịch sử ({count})")
        self.undo_committed_button.setEnabled(bool(count))
        self.undo_committed_button.setToolTip(self._undo_entries[0].description if count else "Không có thao tác đã lưu")

    def _show_undo_status(self, message: str, error: bool = False) -> None:
        self._undo_status.setStyleSheet(
            "background: #FEF2F2; color: #991B1B; border: 1px solid #FECACA; padding: 9px;"
            if error else "background: #EFF6FF; color: #1E40AF; border: 1px solid #BFDBFE; padding: 9px;"
        )
        self._undo_status.setText(message)
        self._undo_status.show()

    def _undo_latest(self) -> None:
        if not self._undo_entries:
            return
        entry = self._undo_entries[0]
        if QMessageBox.question(
            self, "Hoàn tác thao tác đã lưu",
            f"Hoàn tác: {entry.description}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        if not self._can_leave():
            return
        try:
            undone = undo_service.undo_latest(entry.id)
        except undo_service.UndoError as error:
            self._refresh_undo_history()
            self._show_undo_status(str(error), error=True)
            return
        action = self._active_action
        page = self.workspace.currentWidget()
        self._overview_loaded = False
        if hasattr(page, "refresh_after_undo"):
            page.refresh_after_undo()
        elif action:
            self._return_home()
            self._navigate(action)
        else:
            self._refresh_overview()
        self._show_undo_status(f"Đã hoàn tác: {undone.description}.")

    def _select_navigation(self) -> None:
        button = self._action_buttons.get(self._active_action, self._overview_button)
        button.setChecked(True)
        self.breadcrumb.setText(self._active_action or "Tổng quan")

    def _can_leave(self) -> bool:
        current = self.workspace.currentWidget()
        return not hasattr(current, "can_leave") or current.can_leave()

    def _return_home(self) -> None:
        current = self.workspace.currentWidget()
        self.workspace.setCurrentWidget(self.overview)
        if current is not self.overview:
            self.workspace.removeWidget(current)
            current.deleteLater()
        self._active_action = None
        self._select_navigation()

    def _show_overview(self) -> None:
        if self._can_leave():
            self._return_home()
        else:
            self._select_navigation()

    def _open_workspace(self, action: str, factory) -> None:
        if self._active_action == action:
            self._select_navigation()
            return
        if not self._can_leave():
            self._select_navigation()
            return
        self._return_home()
        view = factory()
        view.setWindowFlags(Qt.WindowType.Widget)
        self.workspace.addWidget(view)
        view.finished.connect(lambda _result, page=view: self._return_home()
                              if self.workspace.currentWidget() is page else None)
        if hasattr(view, "navigate_requested"):
            view.navigate_requested.connect(self._navigate)
        self.workspace.setCurrentWidget(view)
        self._active_action = action
        self._select_navigation()

    def _navigate(self, action: str) -> None:
        if action not in self._action_buttons:
            return
        self._handle_action(action)
        self._select_navigation()

    def _logout(self) -> None:
        if self._can_leave():
            self.logout_requested.emit()

    def _handle_action(self, action: str) -> None:
        if action == "Đổi mật khẩu":
            self._open_workspace(action, lambda: ChangePasswordDialog(parent=self))
            return
        QMessageBox.information(self, action, "Chức năng chưa được triển khai.")

    def closeEvent(self, event) -> None:
        if session.current_user and not self._can_leave():
            event.ignore()
            return
        for field in self.findChildren(QLineEdit):
            if field.echoMode() == QLineEdit.EchoMode.Password:
                field.clear()
        session.clear_session()
        super().closeEvent(event)
