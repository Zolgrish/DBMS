"""Login window. Database access is delegated to AuthService."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.models.user import User
from app.services.auth_service import AuthService, AuthenticationError
from app.ui.styles import DIALOG_STYLE, heading, muted


class LoginWindow(QMainWindow):
    authenticated = Signal(object)

    def __init__(self, auth_service: AuthService) -> None:
        super().__init__()
        self._auth_service = auth_service
        self.setWindowTitle("Quản lý điểm sinh viên | Đăng nhập")
        self.setMinimumSize(740, 460)
        self.resize(860, 520)
        self._build_ui()

    def _build_ui(self) -> None:
        container = QWidget(self)
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        brand = QFrame()
        brand.setObjectName("loginBrand")
        brand_layout = QVBoxLayout(brand)
        brand_layout.setContentsMargins(32, 30, 32, 30)
        brand_layout.setSpacing(16)
        logo = QLabel("QLDSV")
        logo.setObjectName("loginLogo")
        logo.setAlignment(Qt.AlignmentFlag.AlignLeft)
        brand_layout.addWidget(logo)
        brand_layout.addStretch()
        brand_title = QLabel("Quản lý điểm\nsinh viên")
        brand_title.setObjectName("loginBrandTitle")
        brand_layout.addWidget(brand_title)
        description = QLabel("Hồ sơ sinh viên, lớp học, kết quả học tập và báo cáo trong một không gian làm việc.")
        description.setWordWrap(True)
        description.setObjectName("loginBrandDescription")
        brand_layout.addWidget(description)
        brand_layout.addStretch()
        layout.addWidget(brand, 4)

        form_container = QFrame()
        form_container.setObjectName("loginForm")
        form_outer = QVBoxLayout(form_container)
        form_outer.setContentsMargins(48, 36, 48, 36)
        form_outer.addStretch()
        form = QVBoxLayout()
        form.setSpacing(12)
        form.addWidget(heading("Đăng nhập"))
        form.addWidget(muted("Sử dụng tài khoản của hệ thống để tiếp tục."))
        form.addSpacing(8)
        self.login_name_input = QLineEdit()
        self.login_name_input.setPlaceholderText("Nhập SQL Server Login")
        self.login_name_input.setObjectName("usernameInput")
        self.login_name_input.setAccessibleName("Tên đăng nhập SQL Login")
        # Compatibility alias for existing tests/integrations.
        self.username_input = self.login_name_input
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Nhập mật khẩu")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.setObjectName("passwordInput")
        self.password_input.setAccessibleName("Mật khẩu")
        self.password_input.returnPressed.connect(self._login)
        self.login_name_input.returnPressed.connect(self.password_input.setFocus)
        form.addWidget(QLabel("Tên đăng nhập (SQL Login)"))
        form.addWidget(self.login_name_input)
        form.addWidget(QLabel("Mật khẩu"))
        password_row = QHBoxLayout()
        password_row.addWidget(self.password_input, 1)
        self.show_password_button = QPushButton("Hiện")
        self.show_password_button.setAccessibleName("Hiện mật khẩu")
        self.show_password_button.clicked.connect(self._toggle_password)
        password_row.addWidget(self.show_password_button)
        form.addLayout(password_row)

        buttons = QHBoxLayout()
        self.login_button = QPushButton("Đăng nhập")
        self.login_button.setObjectName("primaryButton")
        self.login_button.clicked.connect(self._login)
        exit_button = QPushButton("Thoát")
        exit_button.clicked.connect(self.close)
        buttons.addWidget(self.login_button, 1)
        buttons.addWidget(exit_button)
        form.addSpacing(6)
        form.addLayout(buttons)
        form.addWidget(muted("Quyền truy cập được xác định tự động theo tài khoản."))
        form_outer.addLayout(form)
        form_outer.addStretch()
        layout.addWidget(form_container, 6)
        container.setStyleSheet(
            DIALOG_STYLE + """
            QFrame#loginBrand { background: #1D4ED8; }
            QLabel#loginLogo { color: white; font-size: 21px; font-weight: 700; }
            QLabel#loginBrandTitle { color: white; font-size: 32px; font-weight: 700; }
            QLabel#loginBrandDescription { color: #EFF6FF; font-size: 14px; }
            QFrame#loginForm { background: #FFFFFF; }
            QLineEdit, QPushButton { min-height: 38px; }
            """
        )
        self.setCentralWidget(container)
        self.login_name_input.setFocus()

    def _toggle_password(self) -> None:
        shown = self.password_input.echoMode() == QLineEdit.EchoMode.Normal
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password if shown else QLineEdit.EchoMode.Normal)
        self.show_password_button.setText("Hiện" if shown else "Ẩn")
        self.show_password_button.setAccessibleName("Hiện mật khẩu" if shown else "Ẩn mật khẩu")

    def _clear_password(self) -> None:
        self.password_input.clear()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.show_password_button.setText("Hiện")
        self.show_password_button.setAccessibleName("Hiện mật khẩu")

    def _login(self) -> None:
        failure = None
        try:
            user = self._auth_service.login(
                self.login_name_input.text(), self.password_input.text()
            )
        except AuthenticationError as error:
            failure = error
        finally:
            self._clear_password()

        if failure is not None:
            QMessageBox.warning(self, "Đăng nhập không thành công", str(failure))
            self.password_input.setFocus()
            return

        self.authenticated.emit(user)

    def prepare_for_logout(self) -> None:
        self._clear_password()
        self.login_name_input.setFocus()

    def closeEvent(self, event) -> None:
        from app.utils import session

        self._clear_password()
        session.clear_session()
        super().closeEvent(event)
