"""Admin Class (Lop) management page: search -> top form -> bottom full table with '...' actions."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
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

from app.models.lop import Lop
from app.services.lop_service import LopService, LopServiceError
from app.ui.styles import (
    DIALOG_STYLE,
    WorkspacePage,
    confirm_discard,
    make_action_menu_button,
    page_layout,
    show_feedback,
    style_table,
)


class LopManagementDialog(WorkspacePage):
    HEADERS = ("Mã lớp", "Tên lớp", "Thao tác")

    def __init__(self, lop_service: LopService | None = None, parent=None) -> None:
        super().__init__(parent)
        self._service = lop_service or LopService()
        self._all_lops: list[Lop] = []
        self._lops: list[Lop] = []
        self._editing_malop: str | None = None

        self.setWindowTitle("Quản lý danh mục Lớp")
        self.resize(880, 620)
        self.setStyleSheet(DIALOG_STYLE)

        layout = page_layout(self, "Quản lý lớp", "Quản lý danh mục lớp học và thông tin lớp.")

        # 1. Search bar (above the form)
        search_bar = QHBoxLayout()
        search_bar.addWidget(QLabel("Tìm kiếm:"))
        self.search_input = QLineEdit()
        self.search_input.setObjectName("lopSearchInput")
        self.search_input.setPlaceholderText("Nhập mã lớp hoặc tên lớp để tìm kiếm...")
        self.search_input.textChanged.connect(self._render_table)
        search_bar.addWidget(self.search_input, 1)
        layout.addLayout(search_bar)

        # 2. Top Form (Add / Edit)
        self.form_group = QGroupBox("Thêm lớp mới")
        form_outer = QVBoxLayout(self.form_group)
        form_grid = QGridLayout()
        form_grid.setHorizontalSpacing(14)
        form_grid.setVerticalSpacing(8)

        self.malop_input = QLineEdit()
        self.malop_input.setObjectName("malopInput")
        self.malop_input.setMaxLength(8)
        self.malop_input.setPlaceholderText("VD: CNTT01 (tối đa 8 ký tự)")
        self.malop_input.textChanged.connect(self._on_malop_changed)

        self.tenlop_input = QLineEdit()
        self.tenlop_input.setObjectName("tenlopInput")
        self.tenlop_input.setMaxLength(40)
        self.tenlop_input.setPlaceholderText("VD: Công nghệ thông tin 01")
        self.tenlop_input.textChanged.connect(self._update_button_states)

        form_grid.addWidget(QLabel("Mã lớp (*)"), 0, 0)
        form_grid.addWidget(self.malop_input, 0, 1)
        form_grid.addWidget(QLabel("Tên lớp (*)"), 0, 2)
        form_grid.addWidget(self.tenlop_input, 0, 3)
        form_grid.setColumnStretch(1, 1)
        form_grid.setColumnStretch(3, 2)
        form_outer.addLayout(form_grid)

        action_row = QHBoxLayout()
        action_row.addStretch()
        self.undo_button = QPushButton("Hủy chỉnh sửa")
        self.undo_button.setObjectName("undoLopButton")
        self.undo_button.setProperty("variant", "danger_solid")
        self.undo_button.clicked.connect(self._undo)

        self.save_button = QPushButton("Thêm")
        self.save_button.setObjectName("saveLopButton")
        self.save_button.setProperty("variant", "primary")
        self.save_button.clicked.connect(self._save)

        action_row.addWidget(self.undo_button)
        action_row.addWidget(self.save_button)
        form_outer.addLayout(action_row)
        layout.addWidget(self.form_group)

        # 3. Bottom Table (full info + '...' action column)
        self.lop_table = QTableWidget(0, len(self.HEADERS))
        self.lop_table.setObjectName("lopTable")
        self.lop_table.setHorizontalHeaderLabels(self.HEADERS)
        self.lop_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.lop_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.lop_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        style_table(self.lop_table, stretch_column=1)
        layout.addWidget(self.lop_table, 1)

        footer = QHBoxLayout()
        self.count_label = QLabel("0 lớp")
        self.count_label.setProperty("muted", True)
        self.close_button = QPushButton("Đóng")
        self.close_button.setObjectName("closeLopButton")
        self.close_button.clicked.connect(lambda: self.accept() if self.can_leave() else None)
        footer.addWidget(self.count_label)
        footer.addStretch()
        footer.addWidget(self.close_button)
        layout.addLayout(footer)

        self._reset_to_add_mode()
        self._load_lops()

    def _on_malop_changed(self, text: str) -> None:
        uppercase = text.upper()
        if uppercase != text:
            cursor = self.malop_input.cursorPosition()
            self.malop_input.setText(uppercase)
            self.malop_input.setCursorPosition(min(cursor, len(uppercase)))
        self._update_button_states()

    def _load_lops(self) -> None:
        try:
            self._all_lops = self._service.find_all()
        except (LopServiceError, PermissionError) as error:
            show_feedback(self, "critical", "Lỗi tải danh sách lớp", str(error))
            self._all_lops = []
        self._render_table()

    def _render_table(self) -> None:
        keyword = self.search_input.text().strip().lower()
        if keyword:
            self._lops = [
                lop
                for lop in self._all_lops
                if keyword in lop.malop.lower() or keyword in lop.tenlop.lower()
            ]
        else:
            self._lops = list(self._all_lops)

        self.lop_table.blockSignals(True)
        self.lop_table.setRowCount(len(self._lops))
        for row, lop in enumerate(self._lops):
            for col, value in enumerate((lop.malop, lop.tenlop)):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.lop_table.setItem(row, col, item)
            action_cell = make_action_menu_button(
                self.lop_table,
                on_edit=lambda l=lop: self._start_edit(l),
                on_delete=lambda l=lop: self._delete_lop(l),
            )
            self.lop_table.setCellWidget(row, 2, action_cell)
        self.lop_table.setColumnWidth(2, 72)
        self.lop_table.clearSelection()
        self.lop_table.setCurrentCell(-1, -1)
        self.lop_table.blockSignals(False)
        self.count_label.setText(f"{len(self._lops)} lớp")

    def _reset_to_add_mode(self) -> None:
        self._editing_malop = None
        self.form_group.setTitle("Thêm lớp mới")
        self.save_button.setText("Thêm")
        self.malop_input.blockSignals(True)
        self.tenlop_input.blockSignals(True)
        self.malop_input.clear()
        self.tenlop_input.clear()
        self.malop_input.setReadOnly(False)
        self.tenlop_input.setReadOnly(False)
        self.malop_input.blockSignals(False)
        self.tenlop_input.blockSignals(False)
        self.lop_table.clearSelection()
        self.lop_table.setCurrentCell(-1, -1)
        self._update_button_states()

    def _start_edit(self, lop: Lop) -> None:
        self._editing_malop = lop.malop
        self.form_group.setTitle(f"Chỉnh sửa lớp — {lop.malop}")
        self.save_button.setText("Xác nhận")
        self.malop_input.blockSignals(True)
        self.tenlop_input.blockSignals(True)
        self.malop_input.setText(lop.malop)
        self.malop_input.setReadOnly(True)
        self.tenlop_input.setText(lop.tenlop)
        self.tenlop_input.setReadOnly(False)
        self.malop_input.blockSignals(False)
        self.tenlop_input.blockSignals(False)
        self.tenlop_input.setFocus()
        self._update_button_states()

    def _is_dirty(self) -> bool:
        if self._editing_malop is not None:
            current_lop = next((l for l in self._all_lops if l.malop == self._editing_malop), None)
            if current_lop is None:
                return False
            return self.tenlop_input.text().strip() != current_lop.tenlop
        return bool(self.malop_input.text().strip() or self.tenlop_input.text().strip())

    def can_leave(self) -> bool:
        return not self._is_dirty() or confirm_discard(self)

    def refresh_after_undo(self) -> None:
        self._load_lops()
        self._reset_to_add_mode()

    def _update_button_states(self) -> None:
        is_editing = self._editing_malop is not None
        self.undo_button.setVisible(is_editing or self._is_dirty())
        self.save_button.setEnabled(True)

    def _undo(self) -> None:
        self._reset_to_add_mode()

    def _save(self) -> None:
        malop = self.malop_input.text().strip().upper()
        tenlop = self.tenlop_input.text().strip()
        try:
            if self._editing_malop is None:
                self._service.create(malop, tenlop)
                show_feedback(self, "information", "Thành công", f"Đã thêm lớp '{malop}'.")
            else:
                self._service.update(self._editing_malop, tenlop)
                show_feedback(self, "information", "Thành công", f"Đã cập nhật lớp '{self._editing_malop}'.")
        except (LopServiceError, PermissionError) as error:
            show_feedback(self, "warning", "Không thể lưu lớp", str(error))
            return
        self._reset_to_add_mode()
        self._load_lops()

    def _delete_lop(self, lop: Lop) -> None:
        answer = QMessageBox.question(
            self,
            "Xác nhận xóa lớp",
            f"Bạn có chắc chắn muốn xóa lớp '{lop.malop} — {lop.tenlop}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.delete(lop.malop)
            show_feedback(self, "information", "Thành công", f"Đã xóa lớp '{lop.malop}'.")
        except (LopServiceError, PermissionError) as error:
            show_feedback(self, "warning", "Không thể xóa lớp", str(error))
            return
        if self._editing_malop == lop.malop:
            self._reset_to_add_mode()
        self._load_lops()
