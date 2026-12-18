"""Shared role-specific navigation and workspace."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
    QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from app.models.user import User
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
        account_name = QLabel(user.full_name or user.username)
        account_name.setObjectName("accountName")
        account_name.setToolTip(f"SQL Login: {user.login_name}\nDatabase User: {user.username}")
        top_layout.addWidget(account_name)
        role_label = QLabel({"Admin": "Admin", "GiangVien": "Giảng viên", "SinhVien": "Sinh viên"}.get(user.role, user.role))
        role_label.setObjectName("roleBadge")
        top_layout.addWidget(role_label)
        content.addWidget(topbar)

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
