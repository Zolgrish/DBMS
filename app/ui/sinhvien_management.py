"""Admin Student (Sinhvien) management page: filter/search -> top form -> bottom full table with '...' actions."""

from datetime import date, datetime

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.models.lop import Lop
from app.models.sinhvien import Sinhvien
from app.services.lop_service import LopService, LopServiceError
from app.services.sinhvien_service import SinhvienService, SinhvienServiceError
from app.ui.lop_management import LopManagementDialog
from app.ui.styles import (
    DIALOG_STYLE,
    WorkspacePage,
    confirm_discard,
    make_action_menu_button,
    page_layout,
    show_feedback,
    style_table,
)


class SinhvienManagementDialog(WorkspacePage):
    HEADERS = (
        "Mã SV",
        "Họ",
        "Tên",
        "Lớp",
        "Phái",
        "Ngày sinh",
        "Nơi sinh",
        "Địa chỉ",
        "Ghi chú",
        "Trạng thái",
        "Thao tác",
    )

    def __init__(
        self,
        sinhvien_service: SinhvienService | None = None,
        lop_service: LopService | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._service = sinhvien_service or SinhvienService()
        self._lop_service = lop_service or LopService()
        self._lops: list[Lop] = []
        self._students: list[Sinhvien] = []
        self._editing_masv: str | None = None

        self.setWindowTitle("Quản lý Sinh viên")
        self.resize(1120, 720)
        self.setStyleSheet(DIALOG_STYLE)

        layout = page_layout(self, "Quản lý sinh viên", "Quản lý hồ sơ và thông tin sinh viên theo lớp.")

        # 1. Top Filter & Search Bar (above the form)
        search_bar = QHBoxLayout()
        search_bar.setSpacing(10)
        search_bar.addWidget(QLabel("Lớp:"))
        self.lop_combo = QComboBox()
        self.lop_combo.setObjectName("svLopFilterCombo")
        self.lop_combo.setMinimumWidth(220)
        self.lop_combo.currentIndexChanged.connect(self._on_lop_changed)
        search_bar.addWidget(self.lop_combo)

        self.manage_lop_btn = QPushButton("Quản lý lớp")
        self.manage_lop_btn.setObjectName("manageLopFromSvButton")
        self.manage_lop_btn.clicked.connect(self._open_lop_management)
        search_bar.addWidget(self.manage_lop_btn)

        search_bar.addSpacing(8)
        search_bar.addWidget(QLabel("Tìm kiếm:"))
        self.search_input = QLineEdit()
        self.search_input.setObjectName("svSearchInput")
        self.search_input.setPlaceholderText("Nhập mã SV hoặc họ tên để lọc...")
        self.search_input.textChanged.connect(self._load_students)
        search_bar.addWidget(self.search_input, 1)
        layout.addLayout(search_bar)

        # 2. Top Form (Add / Edit)
        self.form_group = QGroupBox("Thêm sinh viên mới")
        form_outer = QVBoxLayout(self.form_group)
        form_grid = QGridLayout()
        form_grid.setHorizontalSpacing(12)
        form_grid.setVerticalSpacing(8)

        self.masv_input = QLineEdit()
        self.masv_input.setObjectName("svMasvInput")
        self.masv_input.setMaxLength(10)
        self.masv_input.setPlaceholderText("10 ký tự (VD: SV00000010)")
        self.masv_input.textChanged.connect(self._on_masv_changed)

        self.ho_input = QLineEdit()
        self.ho_input.setObjectName("svHoInput")
        self.ho_input.setMaxLength(40)
        self.ho_input.setPlaceholderText("VD: Nguyễn Văn")
        self.ho_input.textChanged.connect(self._update_button_states)

        self.ten_input = QLineEdit()
        self.ten_input.setObjectName("svTenInput")
        self.ten_input.setMaxLength(10)
        self.ten_input.setPlaceholderText("VD: An")
        self.ten_input.textChanged.connect(self._update_button_states)

        self.form_lop_combo = QComboBox()
        self.form_lop_combo.setObjectName("svFormLopCombo")
        self.form_lop_combo.currentIndexChanged.connect(self._update_button_states)

        self.phai_combo = QComboBox()
        self.phai_combo.setObjectName("svPhaiCombo")
        self.phai_combo.addItem("Nam", True)
        self.phai_combo.addItem("Nữ", False)
        self.phai_combo.currentIndexChanged.connect(self._update_button_states)

        self.ngaysinh_input = QDateEdit()
        self.ngaysinh_input.setObjectName("svNgaysinhInput")
        self.ngaysinh_input.setCalendarPopup(True)
        self.ngaysinh_input.setDisplayFormat("dd/MM/yyyy")
        self.ngaysinh_input.setDate(QDate(2004, 1, 1))
        self.ngaysinh_input.setMaximumDate(QDate.currentDate())
        self.ngaysinh_input.setMinimumDate(QDate(1900, 1, 1))
        self.ngaysinh_input.dateChanged.connect(self._update_button_states)

        self.noisinh_input = QLineEdit()
        self.noisinh_input.setObjectName("svNoisinhInput")
        self.noisinh_input.setMaxLength(40)
        self.noisinh_input.setPlaceholderText("VD: TP. Hồ Chí Minh")
        self.noisinh_input.textChanged.connect(self._update_button_states)

        self.diachi_input = QLineEdit()
        self.diachi_input.setObjectName("svDiachiInput")
        self.diachi_input.setMaxLength(80)
        self.diachi_input.setPlaceholderText("VD: Quận 1, TP. Hồ Chí Minh")
        self.diachi_input.textChanged.connect(self._update_button_states)

        self.ghichu_input = QLineEdit()
        self.ghichu_input.setObjectName("svGhichuInput")
        self.ghichu_input.setPlaceholderText("Ghi chú (nếu có)")
        self.ghichu_input.textChanged.connect(self._update_button_states)

        self.nghihoc_check = QCheckBox("Đã nghỉ học")
        self.nghihoc_check.setObjectName("svNghihocCheck")
        self.nghihoc_check.stateChanged.connect(self._update_button_states)

        # Row 0: MASV, Họ, Tên
        form_grid.addWidget(QLabel("Mã SV (*)"), 0, 0)
        form_grid.addWidget(self.masv_input, 0, 1)
        form_grid.addWidget(QLabel("Họ (*)"), 0, 2)
        form_grid.addWidget(self.ho_input, 0, 3)
        form_grid.addWidget(QLabel("Tên (*)"), 0, 4)
        form_grid.addWidget(self.ten_input, 0, 5)

        # Row 1: Lớp, Phái, Ngày sinh
        form_grid.addWidget(QLabel("Lớp (*)"), 1, 0)
        form_grid.addWidget(self.form_lop_combo, 1, 1)
        form_grid.addWidget(QLabel("Phái"), 1, 2)
        form_grid.addWidget(self.phai_combo, 1, 3)
        form_grid.addWidget(QLabel("Ngày sinh"), 1, 4)
        form_grid.addWidget(self.ngaysinh_input, 1, 5)

        # Row 2: Nơi sinh, Địa chỉ, Ghi chú
        form_grid.addWidget(QLabel("Nơi sinh"), 2, 0)
        form_grid.addWidget(self.noisinh_input, 2, 1)
        form_grid.addWidget(QLabel("Địa chỉ"), 2, 2)
        form_grid.addWidget(self.diachi_input, 2, 3)
        form_grid.addWidget(QLabel("Ghi chú"), 2, 4)
        form_grid.addWidget(self.ghichu_input, 2, 5)

        for col in (1, 3, 5):
            form_grid.setColumnStretch(col, 1)
        form_outer.addLayout(form_grid)

        action_row = QHBoxLayout()
        action_row.addWidget(self.nghihoc_check)
        action_row.addStretch()

        self.undo_button = QPushButton("Hủy")
        self.undo_button.setObjectName("undoSvButton")
        self.undo_button.setProperty("variant", "danger_solid")
        self.undo_button.clicked.connect(self._undo)

        self.save_button = QPushButton("Thêm")
        self.save_button.setObjectName("saveSvButton")
        self.save_button.setProperty("variant", "primary")
        self.save_button.clicked.connect(self._save)

        action_row.addWidget(self.undo_button)
        action_row.addWidget(self.save_button)
        form_outer.addLayout(action_row)
        layout.addWidget(self.form_group)

        # 3. Bottom Table (ALL student fields + '...' action column)
        self.sv_table = QTableWidget(0, len(self.HEADERS))
        self.sv_table.setObjectName("svTable")
        self.sv_table.setHorizontalHeaderLabels(self.HEADERS)
        self.sv_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.sv_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.sv_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        style_table(self.sv_table, stretch_column=7)
        self.sv_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.sv_table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.sv_table, 1)

        footer = QHBoxLayout()
        self.count_label = QLabel("0 sinh viên")
        self.count_label.setProperty("muted", True)
        self.close_button = QPushButton("Đóng")
        self.close_button.setObjectName("closeSvButton")
        self.close_button.clicked.connect(lambda: self.accept() if self.can_leave() else None)
        footer.addWidget(self.count_label)
        footer.addStretch()
        footer.addWidget(self.close_button)
        layout.addLayout(footer)

        self._load_lops()

    def _on_masv_changed(self, text: str) -> None:
        uppercase = text.upper()
        if uppercase != text:
            cursor = self.masv_input.cursorPosition()
            self.masv_input.setText(uppercase)
            self.masv_input.setCursorPosition(min(cursor, len(uppercase)))
        self._update_button_states()

    def _open_lop_management(self) -> None:
        current_malop = self.lop_combo.currentData()
        dialog = LopManagementDialog(lop_service=self._lop_service, parent=self)
        try:
            dialog.exec()
        finally:
            dialog.deleteLater()
        self._load_lops()
        if current_malop:
            idx = self.lop_combo.findData(current_malop)
            if idx >= 0:
                self.lop_combo.setCurrentIndex(idx)

    def _load_lops(self) -> None:
        try:
            self._lops = self._lop_service.find_all()
        except (LopServiceError, PermissionError) as error:
            show_feedback(self, "critical", "Lỗi tải danh sách lớp", str(error))
            self._lops = []

        self.lop_combo.blockSignals(True)
        self.form_lop_combo.blockSignals(True)
        self.lop_combo.clear()
        self.form_lop_combo.clear()
        for lop in self._lops:
            label = f"{lop.malop} - {lop.tenlop}"
            self.lop_combo.addItem(label, lop.malop)
            self.form_lop_combo.addItem(label, lop.malop)
        self.lop_combo.blockSignals(False)
        self.form_lop_combo.blockSignals(False)

        self._load_students()
        self._reset_to_add_mode()

    def _on_lop_changed(self) -> None:
        self._load_students()
        if self._editing_masv is None:
            lop_idx = self.form_lop_combo.findData(self.lop_combo.currentData())
            if lop_idx >= 0:
                self.form_lop_combo.setCurrentIndex(lop_idx)

    def _load_students(self) -> None:
        malop = self.lop_combo.currentData()
        if not malop:
            self._students = []
            self.sv_table.setRowCount(0)
            self.count_label.setText("0 sinh viên")
            return

        keyword = self.search_input.text().strip()
        try:
            self._students = self._service.find_by_lop(malop, keyword=keyword)
        except (SinhvienServiceError, PermissionError) as error:
            show_feedback(self, "critical", "Lỗi tải danh sách sinh viên", str(error))
            self._students = []

        self.sv_table.blockSignals(True)
        self.sv_table.setRowCount(len(self._students))
        for row, sv in enumerate(self._students):
            ngaysinh_str = (
                sv.ngaysinh.strftime("%d/%m/%Y")
                if isinstance(sv.ngaysinh, (date, datetime))
                else ""
            )
            values = (
                sv.masv,
                sv.ho or "",
                sv.ten or "",
                sv.malop,
                "Nam" if sv.phai else "Nữ",
                ngaysinh_str,
                sv.noisinh or "",
                sv.diachi or "",
                sv.ghichu or "",
                "Đã nghỉ học" if sv.nghihoc else "Đang học",
            )
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.sv_table.setItem(row, col, item)
            action_cell = make_action_menu_button(
                self.sv_table,
                on_edit=lambda s=sv: self._start_edit(s),
                on_delete=lambda s=sv: self._delete_student(s),
            )
            self.sv_table.setCellWidget(row, 10, action_cell)
        self.sv_table.setColumnWidth(10, 72)
        self.sv_table.clearSelection()
        self.sv_table.setCurrentCell(-1, -1)
        self.sv_table.blockSignals(False)
        self.count_label.setText(f"{len(self._students)} sinh viên")

    def _reset_to_add_mode(self) -> None:
        self._editing_masv = None
        self.form_group.setTitle("Thêm sinh viên mới")
        self.save_button.setText("Thêm")

        try:
            next_masv = self._service.next_masv()
        except Exception:
            next_masv = ""

        for w in (
            self.masv_input, self.ho_input, self.ten_input, self.noisinh_input,
            self.diachi_input, self.ghichu_input, self.form_lop_combo,
            self.phai_combo, self.ngaysinh_input, self.nghihoc_check,
        ):
            w.blockSignals(True)

        if isinstance(next_masv, str) and next_masv:
            self.masv_input.setText(next_masv)
        else:
            self.masv_input.clear()
        self.masv_input.setReadOnly(False)
        self.ho_input.clear()
        self.ten_input.clear()
        self.noisinh_input.clear()
        self.diachi_input.clear()
        self.ghichu_input.clear()
        self.phai_combo.setCurrentIndex(0)
        self.ngaysinh_input.setDate(QDate(2004, 1, 1))
        self.nghihoc_check.setChecked(False)
        lop_idx = self.form_lop_combo.findData(self.lop_combo.currentData())
        if lop_idx >= 0:
            self.form_lop_combo.setCurrentIndex(lop_idx)

        for w in (
            self.masv_input, self.ho_input, self.ten_input, self.noisinh_input,
            self.diachi_input, self.ghichu_input, self.form_lop_combo,
            self.phai_combo, self.ngaysinh_input, self.nghihoc_check,
        ):
            w.blockSignals(False)

        self.sv_table.clearSelection()
        self.sv_table.setCurrentCell(-1, -1)
        self._update_button_states()

    def _start_edit(self, sv: Sinhvien) -> None:
        self._editing_masv = sv.masv
        self.form_group.setTitle(f"Chỉnh sửa sinh viên — {sv.masv}")
        self.save_button.setText("Xác nhận")

        for w in (
            self.masv_input, self.ho_input, self.ten_input, self.noisinh_input,
            self.diachi_input, self.ghichu_input, self.form_lop_combo,
            self.phai_combo, self.ngaysinh_input, self.nghihoc_check,
        ):
            w.blockSignals(True)

        self.masv_input.setText(sv.masv)
        self.masv_input.setReadOnly(True)
        self.ho_input.setText(sv.ho or "")
        self.ten_input.setText(sv.ten or "")
        lop_idx = self.form_lop_combo.findData(sv.malop)
        if lop_idx >= 0:
            self.form_lop_combo.setCurrentIndex(lop_idx)
        self.phai_combo.setCurrentIndex(0 if sv.phai else 1)
        if isinstance(sv.ngaysinh, (date, datetime)):
            self.ngaysinh_input.setDate(
                QDate(sv.ngaysinh.year, sv.ngaysinh.month, sv.ngaysinh.day)
            )
        else:
            self.ngaysinh_input.setDate(QDate(2004, 1, 1))
        self.noisinh_input.setText(sv.noisinh or "")
        self.diachi_input.setText(sv.diachi or "")
        self.ghichu_input.setText(sv.ghichu or "")
        self.nghihoc_check.setChecked(sv.nghihoc)

        for w in (
            self.masv_input, self.ho_input, self.ten_input, self.noisinh_input,
            self.diachi_input, self.ghichu_input, self.form_lop_combo,
            self.phai_combo, self.ngaysinh_input, self.nghihoc_check,
        ):
            w.blockSignals(False)

        self.ho_input.setFocus()
        self._update_button_states()

    def _is_dirty(self) -> bool:
        if self._editing_masv is not None:
            sv = next((s for s in self._students if s.masv == self._editing_masv), None)
            if sv is None:
                return False
            qdate = self.ngaysinh_input.date()
            cur_date = date(qdate.year(), qdate.month(), qdate.day())
            sv_date = sv.ngaysinh.date() if isinstance(sv.ngaysinh, datetime) else sv.ngaysinh
            return (
                self.ho_input.text().strip() != (sv.ho or "")
                or self.ten_input.text().strip() != (sv.ten or "")
                or self.form_lop_combo.currentData() != sv.malop
                or bool(self.phai_combo.currentData()) != sv.phai
                or cur_date != sv_date
                or self.noisinh_input.text().strip() != (sv.noisinh or "")
                or self.diachi_input.text().strip() != (sv.diachi or "")
                or self.ghichu_input.text().strip() != (sv.ghichu or "")
                or self.nghihoc_check.isChecked() != sv.nghihoc
            )
        return bool(
            self.ho_input.text().strip()
            or self.ten_input.text().strip()
            or self.noisinh_input.text().strip()
            or self.diachi_input.text().strip()
            or self.ghichu_input.text().strip()
            or self.nghihoc_check.isChecked()
        )

    def can_leave(self) -> bool:
        return not self._is_dirty() or confirm_discard(self)

    def _update_button_states(self) -> None:
        is_editing = self._editing_masv is not None
        self.undo_button.setVisible(is_editing or self._is_dirty())
        self.save_button.setEnabled(bool(self._lops))

    def _undo(self) -> None:
        self._reset_to_add_mode()

    def _save(self) -> None:
        masv = self._editing_masv if self._editing_masv is not None else self.masv_input.text().strip().upper()
        ho = self.ho_input.text().strip()
        ten = self.ten_input.text().strip()
        malop = self.form_lop_combo.currentData() or ""
        phai = bool(self.phai_combo.currentData())
        qdate = self.ngaysinh_input.date()
        ngaysinh = date(qdate.year(), qdate.month(), qdate.day())
        noisinh = self.noisinh_input.text().strip()
        diachi = self.diachi_input.text().strip()
        ghichu = self.ghichu_input.text().strip()
        nghihoc = self.nghihoc_check.isChecked()

        try:
            if self._editing_masv is None:
                warning = self._service.create(
                    masv=masv,
                    ho=ho,
                    ten=ten,
                    malop=malop,
                    phai=phai,
                    ngaysinh=ngaysinh,
                    noisinh=noisinh,
                    diachi=diachi,
                    ghichu=ghichu,
                    nghihoc=nghihoc,
                    hinh=None,
                )
                if warning:
                    show_feedback(self, "warning", "Lưu ý tài khoản tự động", warning)
                else:
                    show_feedback(
                        self,
                        "information",
                        "Thành công",
                        f"Đã thêm sinh viên '{masv}' và tự động tạo tài khoản (Mật khẩu mặc định: 123456).",
                    )
            else:
                self._service.update(
                    masv=masv,
                    ho=ho,
                    ten=ten,
                    malop=malop,
                    phai=phai,
                    ngaysinh=ngaysinh,
                    noisinh=noisinh,
                    diachi=diachi,
                    ghichu=ghichu,
                    nghihoc=nghihoc,
                    hinh=None,
                )
                show_feedback(self, "information", "Thành công", f"Đã cập nhật sinh viên '{masv}'.")
        except (SinhvienServiceError, PermissionError) as error:
            show_feedback(self, "warning", "Không thể lưu sinh viên", str(error))
            return

        filter_idx = self.lop_combo.findData(malop)
        if filter_idx >= 0 and self.lop_combo.currentIndex() != filter_idx:
            self.lop_combo.setCurrentIndex(filter_idx)
        else:
            self._load_students()
        self._reset_to_add_mode()

    def _delete_student(self, sv: Sinhvien) -> None:
        answer = QMessageBox.question(
            self,
            "Xác nhận xóa sinh viên",
            f"Bạn có chắc chắn muốn xóa sinh viên '{sv.masv} — {sv.ho_ten}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.delete(sv.masv)
            show_feedback(self, "information", "Thành công", f"Đã xóa sinh viên '{sv.masv}'.")
        except (SinhvienServiceError, PermissionError) as error:
            show_feedback(self, "warning", "Không thể xóa sinh viên", str(error))
            return
        if self._editing_masv == sv.masv:
            self._reset_to_add_mode()
        self._load_students()
