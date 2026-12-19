"""Admin Subject (Monhoc) management page: search -> top form -> bottom full table with '...' actions."""

from PySide6.QtCore import Qt, Signal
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
    QWidget,
)

from app.models.monhoc import Monhoc
from app.services.monhoc_service import MonhocService, MonhocServiceError
from app.ui.styles import (
    DIALOG_STYLE,
    WorkspacePage,
    confirm_discard,
    make_action_menu_button,
    page_layout,
    show_feedback,
    style_table,
)


class CreditInput(QWidget):
    """Numeric input with vertically stacked +/- buttons and empty initial state."""

    valueChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)

        self.line_edit = QLineEdit()
        self.line_edit.setPlaceholderText("Nhập số >= 0")
        self.line_edit.textChanged.connect(lambda _t: self.valueChanged.emit())
        row.addWidget(self.line_edit, 1)

        btn_col = QVBoxLayout()
        btn_col.setContentsMargins(0, 0, 0, 0)
        btn_col.setSpacing(1)

        self.up_btn = QPushButton("▲")
        self.down_btn = QPushButton("▼")
        for btn in (self.up_btn, self.down_btn):
            btn.setFixedSize(26, 17)
            btn.setStyleSheet(
                "QPushButton { min-height: 0px; padding: 0px; font-size: 9px; border-radius: 4px; }"
            )
        self.up_btn.clicked.connect(self._increment)
        self.down_btn.clicked.connect(self._decrement)
        btn_col.addWidget(self.up_btn)
        btn_col.addWidget(self.down_btn)
        row.addLayout(btn_col)

    def _increment(self) -> None:
        text = self.line_edit.text().strip()
        if text == "":
            self.line_edit.setText("0")
            return
        try:
            val = int(text)
        except ValueError:
            self.line_edit.setText("0")
            return
        self.line_edit.setText(str(min(99, max(0, val + 1))))

    def _decrement(self) -> None:
        text = self.line_edit.text().strip()
        if text == "":
            self.line_edit.setText("0")
            return
        try:
            val = int(text)
        except ValueError:
            self.line_edit.setText("0")
            return
        self.line_edit.setText(str(max(0, val - 1)))

    def clear(self) -> None:
        self.line_edit.clear()

    def setValue(self, val: int) -> None:
        self.line_edit.setText(str(val))

    def text(self) -> str:
        return self.line_edit.text().strip()

    def value(self) -> int:
        text = self.line_edit.text().strip()
        if not text:
            raise MonhocServiceError("Vui lòng nhập đầy đủ Số tín chỉ lý thuyết và thực hành.")
        try:
            return int(text)
        except ValueError:
            raise MonhocServiceError("Số tín chỉ phải là số nguyên hợp lệ (>= 0).") from None

    def setEnabled(self, enabled: bool) -> None:
        self.line_edit.setEnabled(enabled)
        self.up_btn.setEnabled(enabled)
        self.down_btn.setEnabled(enabled)
        super().setEnabled(enabled)


class MonhocManagementDialog(WorkspacePage):
    HEADERS = ("Mã môn", "Tên môn học", "TC LT", "TC TH", "Thao tác")

    def __init__(self, monhoc_service: MonhocService | None = None, parent=None) -> None:
        super().__init__(parent)
        self._service = monhoc_service or MonhocService()
        self._all_monhocs: list[Monhoc] = []
        self._monhocs: list[Monhoc] = []
        self._editing_mamh: str | None = None

        self.setWindowTitle("Quản lý Môn học")
        self.resize(920, 640)
        self.setStyleSheet(DIALOG_STYLE)

        layout = page_layout(self, "Quản lý môn học", "Quản lý danh mục môn học và số tín chỉ.")

        # 1. Search bar (above the form)
        search_bar = QHBoxLayout()
        search_bar.addWidget(QLabel("Tìm kiếm:"))
        self.search_input = QLineEdit()
        self.search_input.setObjectName("monhocSearchInput")
        self.search_input.setPlaceholderText("Nhập mã môn hoặc tên môn học để tìm kiếm...")
        self.search_input.textChanged.connect(self._render_table)
        search_bar.addWidget(self.search_input, 1)
        layout.addLayout(search_bar)

        # 2. Top Form (Add / Edit)
        self.form_group = QGroupBox("Thêm môn học mới")
        form_outer = QVBoxLayout(self.form_group)
        form_grid = QGridLayout()
        form_grid.setHorizontalSpacing(14)
        form_grid.setVerticalSpacing(8)

        self.mamh_input = QLineEdit()
        self.mamh_input.setObjectName("mamhInput")
        self.mamh_input.setMaxLength(5)
        self.mamh_input.setPlaceholderText("VD: CSDL1 (tối đa 5 ký tự)")
        self.mamh_input.textChanged.connect(self._on_mamh_changed)

        self.tenmh_input = QLineEdit()
        self.tenmh_input.setObjectName("tenmhInput")
        self.tenmh_input.setMaxLength(40)
        self.tenmh_input.setPlaceholderText("VD: Cơ sở dữ liệu")
        self.tenmh_input.textChanged.connect(self._update_button_states)

        self.sotclt_spin = CreditInput()
        self.sotclt_spin.setObjectName("sotcltSpin")
        self.sotclt_spin.valueChanged.connect(self._update_button_states)

        self.sotcth_spin = CreditInput()
        self.sotcth_spin.setObjectName("sotcthSpin")
        self.sotcth_spin.valueChanged.connect(self._update_button_states)

        form_grid.addWidget(QLabel("Mã môn học (*)"), 0, 0)
        form_grid.addWidget(self.mamh_input, 0, 1)
        form_grid.addWidget(QLabel("Tên môn học (*)"), 0, 2)
        form_grid.addWidget(self.tenmh_input, 0, 3)
        form_grid.addWidget(QLabel("Số TC lý thuyết"), 1, 0)
        form_grid.addWidget(self.sotclt_spin, 1, 1)
        form_grid.addWidget(QLabel("Số TC thực hành"), 1, 2)
        form_grid.addWidget(self.sotcth_spin, 1, 3)
        form_grid.setColumnStretch(1, 1)
        form_grid.setColumnStretch(3, 2)
        form_outer.addLayout(form_grid)

        action_row = QHBoxLayout()
        action_row.addStretch()
        self.undo_button = QPushButton("Hủy chỉnh sửa")
        self.undo_button.setObjectName("undoMonhocButton")
        self.undo_button.setProperty("variant", "danger_solid")
        self.undo_button.clicked.connect(self._undo)

        self.save_button = QPushButton("Thêm")
        self.save_button.setObjectName("saveMonhocButton")
        self.save_button.setProperty("variant", "primary")
        self.save_button.clicked.connect(self._save)

        action_row.addWidget(self.undo_button)
        action_row.addWidget(self.save_button)
        form_outer.addLayout(action_row)
        layout.addWidget(self.form_group)

        # 3. Bottom Table (full info + '...' action column)
        self.monhoc_table = QTableWidget(0, len(self.HEADERS))
        self.monhoc_table.setObjectName("monhocTable")
        self.monhoc_table.setHorizontalHeaderLabels(self.HEADERS)
        self.monhoc_table.horizontalHeaderItem(2).setToolTip("Số tín chỉ lý thuyết")
        self.monhoc_table.horizontalHeaderItem(3).setToolTip("Số tín chỉ thực hành")
        self.monhoc_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.monhoc_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.monhoc_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        style_table(self.monhoc_table, stretch_column=1)
        layout.addWidget(self.monhoc_table, 1)

        footer = QHBoxLayout()
        self.count_label = QLabel("0 môn học")
        self.count_label.setProperty("muted", True)
        self.close_button = QPushButton("Đóng")
        self.close_button.setObjectName("closeMonhocButton")
        self.close_button.clicked.connect(lambda: self.accept() if self.can_leave() else None)
        footer.addWidget(self.count_label)
        footer.addStretch()
        footer.addWidget(self.close_button)
        layout.addLayout(footer)

        self._reset_to_add_mode()
        self._load_monhocs()

    def _on_mamh_changed(self, text: str) -> None:
        uppercase = text.upper()
        if uppercase != text:
            cursor = self.mamh_input.cursorPosition()
            self.mamh_input.setText(uppercase)
            self.mamh_input.setCursorPosition(min(cursor, len(uppercase)))
        self._update_button_states()

    def _load_monhocs(self) -> None:
        try:
            self._all_monhocs = self._service.find_all()
        except (MonhocServiceError, PermissionError) as error:
            show_feedback(self, "critical", "Lỗi tải danh sách môn học", str(error))
            self._all_monhocs = []
        self._render_table()

    def _render_table(self) -> None:
        keyword = self.search_input.text().strip().lower()
        if keyword:
            self._monhocs = [
                mh
                for mh in self._all_monhocs
                if keyword in mh.mamh.lower() or keyword in mh.tenmh.lower()
            ]
        else:
            self._monhocs = list(self._all_monhocs)

        self.monhoc_table.blockSignals(True)
        self.monhoc_table.setRowCount(len(self._monhocs))
        for row, mh in enumerate(self._monhocs):
            for col, value in enumerate((mh.mamh, mh.tenmh, str(mh.sotclt), str(mh.sotcth))):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if col >= 2:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.monhoc_table.setItem(row, col, item)
            action_cell = make_action_menu_button(
                self.monhoc_table,
                on_edit=lambda m=mh: self._start_edit(m),
                on_delete=lambda m=mh: self._delete_monhoc(m),
            )
            self.monhoc_table.setCellWidget(row, 4, action_cell)
        self.monhoc_table.setColumnWidth(4, 72)
        self.monhoc_table.clearSelection()
        self.monhoc_table.setCurrentCell(-1, -1)
        self.monhoc_table.blockSignals(False)
        self.count_label.setText(f"{len(self._monhocs)} môn học")

    def _reset_to_add_mode(self) -> None:
        self._editing_mamh = None
        self.form_group.setTitle("Thêm môn học mới")
        self.save_button.setText("Thêm")
        self.mamh_input.blockSignals(True)
        self.tenmh_input.blockSignals(True)
        self.sotclt_spin.blockSignals(True)
        self.sotcth_spin.blockSignals(True)
        self.mamh_input.clear()
        self.tenmh_input.clear()
        self.sotclt_spin.clear()
        self.sotcth_spin.clear()
        self.mamh_input.setReadOnly(False)
        self.tenmh_input.setReadOnly(False)
        self.sotclt_spin.setEnabled(True)
        self.sotcth_spin.setEnabled(True)
        self.mamh_input.blockSignals(False)
        self.tenmh_input.blockSignals(False)
        self.sotclt_spin.blockSignals(False)
        self.sotcth_spin.blockSignals(False)
        self.monhoc_table.clearSelection()
        self.monhoc_table.setCurrentCell(-1, -1)
        self._update_button_states()

    def _start_edit(self, mh: Monhoc) -> None:
        self._editing_mamh = mh.mamh
        self.form_group.setTitle(f"Chỉnh sửa môn học — {mh.mamh}")
        self.save_button.setText("Xác nhận")
        self.mamh_input.blockSignals(True)
        self.tenmh_input.blockSignals(True)
        self.sotclt_spin.blockSignals(True)
        self.sotcth_spin.blockSignals(True)
        self.mamh_input.setText(mh.mamh)
        self.mamh_input.setReadOnly(True)
        self.tenmh_input.setText(mh.tenmh)
        self.tenmh_input.setReadOnly(False)
        self.sotclt_spin.setValue(mh.sotclt)
        self.sotcth_spin.setValue(mh.sotcth)
        self.sotclt_spin.setEnabled(True)
        self.sotcth_spin.setEnabled(True)
        self.mamh_input.blockSignals(False)
        self.tenmh_input.blockSignals(False)
        self.sotclt_spin.blockSignals(False)
        self.sotcth_spin.blockSignals(False)
        self.tenmh_input.setFocus()
        self._update_button_states()

    def _is_dirty(self) -> bool:
        if self._editing_mamh is not None:
            current_mh = next((m for m in self._all_monhocs if m.mamh == self._editing_mamh), None)
            if current_mh is None:
                return False
            return (
                self.tenmh_input.text().strip() != current_mh.tenmh
                or self.sotclt_spin.text() != str(current_mh.sotclt)
                or self.sotcth_spin.text() != str(current_mh.sotcth)
            )
        return bool(
            self.mamh_input.text().strip()
            or self.tenmh_input.text().strip()
            or self.sotclt_spin.text()
            or self.sotcth_spin.text()
        )

    def can_leave(self) -> bool:
        return not self._is_dirty() or confirm_discard(self)

    def refresh_after_undo(self) -> None:
        self._load_monhocs()
        self._reset_to_add_mode()

    def _update_button_states(self) -> None:
        is_editing = self._editing_mamh is not None
        self.undo_button.setVisible(is_editing or self._is_dirty())
        self.save_button.setEnabled(True)

    def _undo(self) -> None:
        self._reset_to_add_mode()

    def _save(self) -> None:
        mamh = self.mamh_input.text().strip().upper()
        tenmh = self.tenmh_input.text().strip()
        try:
            sotclt = self.sotclt_spin.value()
            sotcth = self.sotcth_spin.value()
            if self._editing_mamh is None:
                self._service.create(mamh, tenmh, sotclt, sotcth)
                show_feedback(self, "information", "Thành công", f"Đã thêm môn học '{mamh}'.")
            else:
                self._service.update(self._editing_mamh, tenmh, sotclt, sotcth)
                show_feedback(self, "information", "Thành công", f"Đã cập nhật môn học '{self._editing_mamh}'.")
        except (MonhocServiceError, PermissionError) as error:
            show_feedback(self, "warning", "Không thể lưu môn học", str(error))
            return
        self._reset_to_add_mode()
        self._load_monhocs()

    def _delete_monhoc(self, mh: Monhoc) -> None:
        answer = QMessageBox.question(
            self,
            "Xác nhận xóa môn học",
            f"Bạn có chắc chắn muốn xóa môn học '{mh.mamh} — {mh.tenmh}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.delete(mh.mamh)
            show_feedback(self, "information", "Thành công", f"Đã xóa môn học '{mh.mamh}'.")
        except (MonhocServiceError, PermissionError) as error:
            show_feedback(self, "warning", "Không thể xóa môn học", str(error))
            return
        if self._editing_mamh == mh.mamh:
            self._reset_to_add_mode()
        self._load_monhocs()
