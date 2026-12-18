"""Password-change form for the currently authenticated user."""

from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from app.services.change_password_service import (
    ChangePasswordError,
    ChangePasswordService,
)
from app.ui.styles import DIALOG_STYLE, WorkspacePage, confirm_discard, muted, page_layout, panel, show_feedback
from app.utils import session


class ChangePasswordDialog(WorkspacePage):
    def __init__(
        self,
        password_service: ChangePasswordService | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._service = password_service or ChangePasswordService()
        self.setWindowTitle("Đổi mật khẩu")
        self.setMinimumWidth(430)
        self.setStyleSheet(DIALOG_STYLE)

        layout = page_layout(self, "Đổi mật khẩu", "Cập nhật mật khẩu của tài khoản bạn đang sử dụng.")
        identity = session.current_user or {}
        login_name = identity.get("login_name", identity.get("username", ""))
        database_user = identity.get("username", "")
        card = panel()
        card.setMaximumWidth(620)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.addWidget(muted(f"SQL Login: {login_name} | Database User: {database_user}"))

        form = QFormLayout()
        form.setSpacing(12)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.current_password_input = self._password_input("currentPasswordInput")
        self.new_password_input = self._password_input("newPasswordInput")
        self.confirm_password_input = self._password_input("confirmPasswordInput")
        form.addRow("Mật khẩu hiện tại", self.current_password_input)
        form.addRow("Mật khẩu mới", self.new_password_input)
        form.addRow("Xác nhận mật khẩu mới", self.confirm_password_input)

        role = (session.current_user or {}).get("role", "")
        if role in {"Admin", "GiangVien"}:
            self.password_policy_hint = QLabel(
                "Mật khẩu mới phải có ít nhất 8 ký tự và chứa ít nhất 3/4 nhóm: "
                "chữ hoa (A-Z), chữ thường (a-z), số (0-9), ký tự đặc biệt."
            )
            self.password_policy_hint.setObjectName("staffPasswordPolicyHint")
            self.password_policy_hint.setWordWrap(True)
            form.addRow(self.password_policy_hint)

        buttons = QHBoxLayout()
        buttons.addStretch()
        change_button = QPushButton("Đổi mật khẩu")
        change_button.setObjectName("changePasswordButton")
        change_button.clicked.connect(self._change_password)
        cancel_button = QPushButton("Hủy")
        cancel_button.clicked.connect(self.reject)
        buttons.addWidget(change_button)
        buttons.addWidget(cancel_button)

        card_layout.addLayout(form)
        card_layout.addLayout(buttons)
        layout.addWidget(card)
        layout.addStretch()
        self.finished.connect(lambda _result: self._clear_inputs())

    def _clear_inputs(self) -> None:
        for field in (self.current_password_input, self.new_password_input, self.confirm_password_input):
            field.clear()

    def can_leave(self) -> bool:
        if any(field.text() for field in (self.current_password_input, self.new_password_input, self.confirm_password_input)):
            if not confirm_discard(self):
                return False
        self._clear_inputs()
        return True

    @staticmethod
    def _password_input(object_name: str) -> QLineEdit:
        field = QLineEdit()
        field.setMaxLength(128)
        field.setEchoMode(QLineEdit.EchoMode.Password)
        field.setObjectName(object_name)
        return field

    def _change_password(self) -> None:
        current = self.current_password_input.text()
        new = self.new_password_input.text()
        confirm = self.confirm_password_input.text()
        self.current_password_input.clear()
        self.new_password_input.clear()
        self.confirm_password_input.clear()
        failure = None
        try:
            self._service.change_password(current, new, confirm)
        except ChangePasswordError as error:
            failure = str(error)
        finally:
            current = new = confirm = ""

        if failure is not None:
            show_feedback(self, "warning", "Không thể đổi mật khẩu", failure)
            return
        if not show_feedback(self, "information", "Đổi mật khẩu", "Đổi mật khẩu thành công."):
            self.accept()
