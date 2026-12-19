"""Admin Lecturer management page: search -> top form -> bottom full table with '...' actions."""

from collections.abc import Callable
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.models.lecturer import Lecturer
from app.services.lecturer_service import LecturerService, LecturerServiceError
from app.ui.styles import (
    DIALOG_STYLE,
    WorkspacePage,
    confirm_discard,
    make_action_menu_button,
    page_layout,
    panel,
    show_feedback,
    style_table,
)


class LecturerFormDialog(QDialog):
    """Standalone lecturer form retained for backward compatibility with unit tests."""

    def __init__(
        self,
        on_save: Callable,
        lecturer: Lecturer | None = None,
        parent=None,
        default_magv: str = "",
    ) -> None:
        super().__init__(parent)
        self._on_save = on_save
        self._lecturer = lecturer
        self.setWindowTitle("Sửa giảng viên" if lecturer else "Thêm giảng viên")
        self.setMinimumWidth(430)
        self.setStyleSheet(DIALOG_STYLE)
        layout = page_layout(
            self,
            "Sửa giảng viên" if lecturer else "Thêm giảng viên",
            "Thông tin hồ sơ giảng viên.",
        )
        card = panel()
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 20, 20, 20)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.magv_input = QLineEdit(lecturer.magv if lecturer else default_magv)
        self.magv_input.setObjectName("lecturerMagvInput")
        self.magv_input.setMaxLength(10)
        self.magv_input.textChanged.connect(
            lambda text: self._uppercase_identifier(self.magv_input, text)
        )
        self.magv_input.setReadOnly(lecturer is not None)
        self.ho_input = QLineEdit((lecturer.ho or "") if lecturer else "")
        self.ho_input.setObjectName("lecturerHoInput")
        self.ho_input.setMaxLength(40)
        self.ten_input = QLineEdit((lecturer.ten or "") if lecturer else "")
        self.ten_input.setObjectName("lecturerTenInput")
        self.ten_input.setMaxLength(10)
        self.phai_combo = QComboBox()
        self.phai_combo.setObjectName("lecturerPhaiCombo")
        self.phai_combo.addItem("Nam", True)
        self.phai_combo.addItem("Nữ", False)
        self.phai_combo.setCurrentIndex(0 if lecturer is None or lecturer.phai else 1)
        form.addRow("MAGV", self.magv_input)
        form.addRow("Họ", self.ho_input)
        form.addRow("Tên", self.ten_input)
        form.addRow("Phái", self.phai_combo)
        buttons = QHBoxLayout()
        buttons.addStretch()
        save_button = QPushButton("Lưu")
        save_button.setObjectName("saveLecturerButton")
        save_button.setProperty("variant", "primary")
        save_button.clicked.connect(self._save)
        cancel_button = QPushButton("Hủy")
        cancel_button.clicked.connect(self.reject)
        buttons.addWidget(save_button)
        buttons.addWidget(cancel_button)
        card_layout.addLayout(form)
        card_layout.addLayout(buttons)
        layout.addWidget(card)
        layout.addStretch()

    @staticmethod
    def _uppercase_identifier(editor: QLineEdit, text: str) -> None:
        uppercase = text.upper()
        if uppercase == text:
            return
        cursor = editor.cursorPosition()
        editor.setText(uppercase)
        editor.setCursorPosition(min(cursor, len(uppercase)))

    def _save(self) -> None:
        values = {
            "magv": self._lecturer.magv if self._lecturer else self.magv_input.text(),
            "ho": self.ho_input.text(),
            "ten": self.ten_input.text(),
            "phai": self.phai_combo.currentData(),
        }
        try:
            self._on_save(values)
        except (LecturerServiceError, PermissionError) as error:
            QMessageBox.warning(self, "Không thể lưu giảng viên", str(error))
            return
        self.accept()


class LecturerManagementDialog(WorkspacePage):
    HEADERS = ("MAGV", "Họ", "Tên", "Phái", "Thao tác")

    def __init__(self, lecturer_service: LecturerService | None = None, parent=None) -> None:
        super().__init__(parent)
        self._service = lecturer_service or LecturerService()
        self._all_lecturers: list[Lecturer] = []
        self._lecturers: list[Lecturer] = []
        self._editing_magv: str | None = None

        self.setWindowTitle("Quản lý giảng viên")
        self.resize(920, 640)
        self.setStyleSheet(DIALOG_STYLE)

        layout = page_layout(self, "Quản lý giảng viên", "Quản lý hồ sơ giảng viên trong hệ thống.")

        # 1. Search bar (above the form)
        search_bar = QHBoxLayout()
        search_bar.addWidget(QLabel("Tìm kiếm:"))
        self.search_input = QLineEdit()
        self.search_input.setObjectName("lecturerSearchInput")
        self.search_input.setPlaceholderText("Nhập mã GV hoặc họ tên giảng viên để tìm kiếm...")
        self.search_input.textChanged.connect(self._render_table)
        search_bar.addWidget(self.search_input, 1)
        layout.addLayout(search_bar)

        # 2. Top Form (Add / Edit)
        self.form_group = QGroupBox("Thêm giảng viên mới")
        form_outer = QVBoxLayout(self.form_group)
        form_grid = QGridLayout()
        form_grid.setHorizontalSpacing(14)
        form_grid.setVerticalSpacing(8)

        self.magv_input = QLineEdit()
        self.magv_input.setObjectName("lecturerMagvInput")
        self.magv_input.setMaxLength(10)
        self.magv_input.setPlaceholderText("10 ký tự (VD: GV00000005)")
        self.magv_input.textChanged.connect(self._on_magv_changed)

        self.ho_input = QLineEdit()
        self.ho_input.setObjectName("lecturerHoInput")
        self.ho_input.setMaxLength(40)
        self.ho_input.setPlaceholderText("VD: Nguyễn Văn")
        self.ho_input.textChanged.connect(self._update_button_states)

        self.ten_input = QLineEdit()
        self.ten_input.setObjectName("lecturerTenInput")
        self.ten_input.setMaxLength(10)
        self.ten_input.setPlaceholderText("VD: An")
        self.ten_input.textChanged.connect(self._update_button_states)

        self.phai_combo = QComboBox()
        self.phai_combo.setObjectName("lecturerPhaiCombo")
        self.phai_combo.setPlaceholderText("-- Chọn phái --")
        self.phai_combo.addItem("Nam", True)
        self.phai_combo.addItem("Nữ", False)
        self.phai_combo.setCurrentIndex(-1)
        self.phai_combo.currentIndexChanged.connect(self._update_button_states)

        form_grid.addWidget(QLabel("MAGV (*)"), 0, 0)
        form_grid.addWidget(self.magv_input, 0, 1)
        form_grid.addWidget(QLabel("Họ (*)"), 0, 2)
        form_grid.addWidget(self.ho_input, 0, 3)
        form_grid.addWidget(QLabel("Tên (*)"), 1, 0)
        form_grid.addWidget(self.ten_input, 1, 1)
        form_grid.addWidget(QLabel("Phái"), 1, 2)
        form_grid.addWidget(self.phai_combo, 1, 3)
        form_grid.setColumnStretch(1, 1)
        form_grid.setColumnStretch(3, 1)
        form_outer.addLayout(form_grid)

        action_row = QHBoxLayout()
        action_row.addStretch()
        self.undo_button = QPushButton("Hủy")
        self.undo_button.setObjectName("undoLecturerButton")
        self.undo_button.setProperty("variant", "danger_solid")
        self.undo_button.clicked.connect(self._undo)

        self.save_button = QPushButton("Thêm")
        self.save_button.setObjectName("saveLecturerButton")
        self.save_button.setProperty("variant", "primary")
        self.save_button.clicked.connect(self._save)

        action_row.addWidget(self.undo_button)
        action_row.addWidget(self.save_button)
        form_outer.addLayout(action_row)
        layout.addWidget(self.form_group)

        # 3. Bottom Table (full info + '...' action column)
        self.lecturer_table = QTableWidget(0, len(self.HEADERS))
        self.lecturer_table.setObjectName("lecturerTable")
        self.lecturer_table.setHorizontalHeaderLabels(self.HEADERS)
        self.lecturer_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.lecturer_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.lecturer_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        style_table(self.lecturer_table, stretch_column=1)
        layout.addWidget(self.lecturer_table, 1)

        footer = QHBoxLayout()
        self.count_label = QLabel("0 giảng viên")
        self.count_label.setProperty("muted", True)
        self.close_button = QPushButton("Đóng")
        self.close_button.setObjectName("closeLecturerButton")
        self.close_button.clicked.connect(lambda: self.accept() if self.can_leave() else None)
        footer.addWidget(self.count_label)
        footer.addStretch()
        footer.addWidget(self.close_button)
        layout.addLayout(footer)

        self._load_lecturers()

    def _on_magv_changed(self, text: str) -> None:
        uppercase = text.upper()
        if uppercase != text:
            cursor = self.magv_input.cursorPosition()
            self.magv_input.setText(uppercase)
            self.magv_input.setCursorPosition(min(cursor, len(uppercase)))
        self._update_button_states()

    def _next_magv(self) -> str:
        max_number = 0
        for lecturer in self._all_lecturers:
            match = re.fullmatch(r"GV(\d{8})", lecturer.magv.strip().upper())
            if match:
                max_number = max(max_number, int(match.group(1)))
        return f"GV{max_number + 1:08d}"

    def _load_lecturers(self) -> None:
        try:
            self._all_lecturers = self._service.find_all_lecturers()
        except (LecturerServiceError, PermissionError) as error:
            show_feedback(self, "critical", "Lỗi tải giảng viên", str(error))
            self._all_lecturers = []
        self._render_table()
        if self._editing_magv is None:
            self._reset_to_add_mode()

    def _render_table(self) -> None:
        keyword = self.search_input.text().strip().lower()
        if keyword:
            self._lecturers = [
                gv
                for gv in self._all_lecturers
                if keyword in gv.magv.lower()
                or keyword in f"{gv.ho or ''} {gv.ten or ''}".strip().lower()
            ]
        else:
            self._lecturers = list(self._all_lecturers)

        self.lecturer_table.blockSignals(True)
        self.lecturer_table.setRowCount(len(self._lecturers))
        for row, lecturer in enumerate(self._lecturers):
            values = (
                lecturer.magv,
                lecturer.ho or "",
                lecturer.ten or "",
                "Nam" if lecturer.phai else "Nữ",
            )
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.lecturer_table.setItem(row, col, item)
            action_cell = make_action_menu_button(
                self.lecturer_table,
                on_edit=lambda gv=lecturer: self._start_edit(gv),
                on_delete=lambda gv=lecturer: self._delete_lecturer(gv),
            )
            self.lecturer_table.setCellWidget(row, 4, action_cell)
        self.lecturer_table.setColumnWidth(4, 72)
        self.lecturer_table.clearSelection()
        self.lecturer_table.setCurrentCell(-1, -1)
        self.lecturer_table.blockSignals(False)
        self.count_label.setText(f"{len(self._lecturers)} giảng viên")

    def _reset_to_add_mode(self) -> None:
        self._editing_magv = None
        self.form_group.setTitle("Thêm giảng viên mới")
        self.save_button.setText("Thêm")
        self.magv_input.blockSignals(True)
        self.ho_input.blockSignals(True)
        self.ten_input.blockSignals(True)
        self.phai_combo.blockSignals(True)
        self.magv_input.setText(self._next_magv())
        self.magv_input.setReadOnly(False)
        self.ho_input.clear()
        self.ten_input.clear()
        self.phai_combo.setCurrentIndex(-1)
        self.magv_input.blockSignals(False)
        self.ho_input.blockSignals(False)
        self.ten_input.blockSignals(False)
        self.phai_combo.blockSignals(False)
        self.lecturer_table.clearSelection()
        self.lecturer_table.setCurrentCell(-1, -1)
        self._update_button_states()

    def _start_edit(self, lecturer: Lecturer) -> None:
        self._editing_magv = lecturer.magv
        self.form_group.setTitle(f"Chỉnh sửa giảng viên — {lecturer.magv}")
        self.save_button.setText("Xác nhận")
        self.magv_input.blockSignals(True)
        self.ho_input.blockSignals(True)
        self.ten_input.blockSignals(True)
        self.phai_combo.blockSignals(True)
        self.magv_input.setText(lecturer.magv)
        self.magv_input.setReadOnly(True)
        self.ho_input.setText(lecturer.ho or "")
        self.ten_input.setText(lecturer.ten or "")
        self.phai_combo.setCurrentIndex(0 if lecturer.phai else 1)
        self.magv_input.blockSignals(False)
        self.ho_input.blockSignals(False)
        self.ten_input.blockSignals(False)
        self.phai_combo.blockSignals(False)
        self.ho_input.setFocus()
        self._update_button_states()

    def _is_dirty(self) -> bool:
        if self._editing_magv is not None:
            current = next((g for g in self._all_lecturers if g.magv == self._editing_magv), None)
            if current is None:
                return False
            return (
                self.ho_input.text().strip() != (current.ho or "")
                or self.ten_input.text().strip() != (current.ten or "")
                or self.phai_combo.currentData() != current.phai
            )
        return bool(
            self.ho_input.text().strip()
            or self.ten_input.text().strip()
            or self.phai_combo.currentIndex() >= 0
        )

    def can_leave(self) -> bool:
        return not self._is_dirty() or confirm_discard(self)

    def refresh_after_undo(self) -> None:
        self._editing_magv = None
        self._load_lecturers()

    def _update_button_states(self) -> None:
        is_editing = self._editing_magv is not None
        self.undo_button.setVisible(is_editing or self._is_dirty())
        self.save_button.setEnabled(True)

    def _undo(self) -> None:
        self._reset_to_add_mode()

    def _save(self) -> None:
        magv = self._editing_magv if self._editing_magv is not None else self.magv_input.text().strip().upper()
        ho = self.ho_input.text().strip()
        ten = self.ten_input.text().strip()
        phai = self.phai_combo.currentData()
        if not ho or not ten:
            show_feedback(self, "warning", "Không thể lưu giảng viên", "Họ và Tên giảng viên không được để trống.")
            return
        if phai is None:
            show_feedback(self, "warning", "Không thể lưu giảng viên", "Vui lòng chọn Phái (Nam hoặc Nữ).")
            return
        try:
            if self._editing_magv is None:
                self._service.create_lecturer(magv=magv, ho=ho, ten=ten, phai=phai)
                show_feedback(self, "information", "Thành công", f"Đã thêm giảng viên '{magv}'.")
            else:
                self._service.update_lecturer(magv=magv, ho=ho, ten=ten, phai=phai)
                show_feedback(self, "information", "Thành công", f"Đã cập nhật giảng viên '{magv}'.")
        except (LecturerServiceError, PermissionError) as error:
            show_feedback(self, "warning", "Không thể lưu giảng viên", str(error))
            return
        self._editing_magv = None
        self._load_lecturers()

    def _delete_lecturer(self, lecturer: Lecturer) -> None:
        name = " ".join(part for part in (lecturer.ho, lecturer.ten) if part) or "—"
        answer = QMessageBox.question(
            self,
            "Xác nhận xóa giảng viên",
            f"Bạn có chắc chắn muốn xóa giảng viên '{lecturer.magv} — {name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.delete_lecturer(lecturer.magv)
            show_feedback(self, "information", "Thành công", f"Đã xóa giảng viên '{lecturer.magv}'.")
        except (LecturerServiceError, PermissionError) as error:
            show_feedback(self, "warning", "Không thể xóa giảng viên", str(error))
            return
        if self._editing_magv == lecturer.magv:
            self._editing_magv = None
        self._load_lecturers()
