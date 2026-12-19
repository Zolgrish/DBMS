"""Admin Student (Sinhvien) management page: filter/search -> top form -> bottom full table with '...' actions."""

from datetime import date, datetime

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtGui import QFocusEvent, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCalendarWidget,
    QCheckBox,
    QComboBox,
    QCompleter,
    QDialog,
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
    QWidget,
)

from app.models.lop import Lop
from app.models.sinhvien import Sinhvien
from app.services.lop_service import LopService, LopServiceError
from app.services.sinhvien_service import SinhvienService, SinhvienServiceError
from app.ui.styles import (
    DIALOG_STYLE,
    WorkspacePage,
    confirm_discard,
    make_action_menu_button,
    page_layout,
    show_feedback,
    style_table,
)


VIETNAM_PROVINCES = (
    "An Giang", "Bà Rịa - Vũng Tàu", "Bắc Giang", "Bắc Kạn", "Bạc Liêu",
    "Bắc Ninh", "Bến Tre", "Bình Định", "Bình Dương", "Bình Phước",
    "Bình Thuận", "Cà Mau", "TP. Cần Thơ", "Cao Bằng", "TP. Đà Nẵng",
    "Đắk Lắk", "Đắk Nông", "Điện Biên", "Đồng Nai", "Đồng Tháp",
    "Gia Lai", "Hà Giang", "Hà Nam", "TP. Hà Nội", "Hà Tĩnh",
    "Hải Dương", "TP. Hải Phòng", "Hậu Giang", "Hòa Bình", "Hưng Yên",
    "Khánh Hòa", "Kiên Giang", "Kon Tum", "Lai Châu", "Lâm Đồng",
    "Lạng Sơn", "Lào Cai", "Long An", "Nam Định", "Nghệ An",
    "Ninh Bình", "Ninh Thuận", "Phú Thọ", "Phú Yên", "Quảng Bình",
    "Quảng Nam", "Quảng Ngãi", "Quảng Ninh", "Quảng Trị", "Sóc Trăng",
    "Sơn La", "Tây Ninh", "Thái Bình", "Thái Nguyên", "Thanh Hóa",
    "Thừa Thiên Huế", "Tiền Giang", "TP. Hồ Chí Minh", "Trà Vinh", "Tuyên Quang",
    "Vĩnh Long", "Vĩnh Phúc", "Yên Bái",
)


class ProvinceComboBox(QComboBox):
    """Editable searchable ComboBox preloaded with Vietnam's 63 provinces/cities."""

    def __init__(self, placeholder: str, max_length: int, parent=None) -> None:
        super().__init__(parent)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.addItems(VIETNAM_PROVINCES)
        self.setCurrentIndex(-1)
        self.lineEdit().setPlaceholderText(placeholder)
        self.lineEdit().setMaxLength(max_length)

        completer = QCompleter(self.model(), self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.setCompleter(completer)

    def text(self) -> str:
        return self.currentText()

    def setText(self, value: str) -> None:
        self.setCurrentIndex(-1)
        self.setEditText(value)

    def clear(self) -> None:
        self.setCurrentIndex(-1)
        self.setEditText("")


class _DateLineEdit(QLineEdit):
    """Section-based dd/mm/yyyy QLineEdit with fixed slashes, auto-advance, and zero-padding."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._day = ""
        self._month = ""
        self._year = ""
        self._section = 0
        self.setPlaceholderText("dd/mm/yyyy")
        self.setMaxLength(10)

    def clear_date(self) -> None:
        self._day = ""
        self._month = ""
        self._year = ""
        self._section = 0
        self._render()

    def set_date_text(self, value: str) -> None:
        raw = value.strip()
        if not raw:
            self.clear_date()
            return
        parts = raw.split("/")
        if len(parts) == 3:
            d, m, y = ("".join(ch for ch in p if ch.isdigit()) for p in parts)
            self._day = d[:2]
            self._month = m[:2]
            self._year = y[:4]
            self._section = 2 if len(self._year) < 4 else 2
            self._render()
            return
        digits = "".join(ch for ch in raw if ch.isdigit())
        self._day = digits[:2]
        self._month = digits[2:4]
        self._year = digits[4:8]
        self._section = 2 if self._month else (1 if self._day else 0)
        self._render()

    def date_parts(self) -> tuple[str, str, str]:
        return self._day, self._month, self._year

    def _render(self) -> None:
        if not (self._day or self._month or self._year):
            if self.text() != "":
                super().setText("")
            return
        d_disp = self._day if self._day else "dd"
        m_disp = self._month if self._month else "mm"
        y_disp = self._year if self._year else "yyyy"
        rendered = f"{d_disp}/{m_disp}/{y_disp}"
        if self.text() != rendered:
            super().setText(rendered)

        s1 = len(d_disp)
        s2 = s1 + 1 + len(m_disp)
        if self._section == 0:
            pos = len(self._day) if self._day else 0
        elif self._section == 1:
            pos = s1 + 1 + (len(self._month) if self._month else 0)
        else:
            pos = s2 + 1 + (len(self._year) if self._year else 0)
        self.setCursorPosition(pos)

    def _advance_section(self) -> None:
        if self._section == 0:
            if len(self._day) == 1:
                self._day = f"0{self._day}"
            self._section = 1
        elif self._section == 1:
            if len(self._month) == 1:
                self._month = f"0{self._month}"
            self._section = 2

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        text = event.text()
        mods = event.modifiers()

        if mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier):
            if key == Qt.Key.Key_V and mods == Qt.KeyboardModifier.ControlModifier:
                clipboard = QApplication.clipboard()
                if clipboard is not None:
                    self.set_date_text(clipboard.text())
                return
            super().keyPressEvent(event)
            return

        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape, Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            super().keyPressEvent(event)
            return

        if len(text) == 1 and "0" <= text <= "9":
            if self.hasSelectedText() and len(self.selectedText()) == len(self.text()) and self.text():
                self._day = ""
                self._month = ""
                self._year = ""
                self._section = 0

            if self._section == 0:
                if len(self._day) >= 2:
                    self._day = text
                else:
                    self._day += text
                if len(self._day) == 2:
                    self._section = 1
                elif len(self._day) == 1 and int(self._day) >= 4:
                    self._day = f"0{self._day}"
                    self._section = 1
            elif self._section == 1:
                if len(self._month) >= 2:
                    self._month = text
                else:
                    self._month += text
                if len(self._month) == 2:
                    self._section = 2
                elif len(self._month) == 1 and int(self._month) >= 2:
                    self._month = f"0{self._month}"
                    self._section = 2
            else:
                if len(self._year) < 4:
                    self._year += text
            self._render()
            return

        if text in ("/", "-", ".", " ") or key == Qt.Key.Key_Right:
            if self._day or self._month or self._year:
                self._advance_section()
                self._render()
            return

        if key == Qt.Key.Key_Left:
            if self._day or self._month or self._year:
                if self._section > 0:
                    self._section -= 1
                self._render()
            return

        if key == Qt.Key.Key_Backspace:
            if self.hasSelectedText() and len(self.selectedText()) == len(self.text()):
                self.clear_date()
                return
            if self._section == 2:
                if self._year:
                    self._year = self._year[:-1]
                else:
                    self._section = 1
            elif self._section == 1:
                if self._month:
                    self._month = self._month[:-1]
                else:
                    self._section = 0
            else:
                if self._day:
                    self._day = self._day[:-1]
            self._render()
            return

        if key == Qt.Key.Key_Delete:
            if self.hasSelectedText() and len(self.selectedText()) == len(self.text()):
                self.clear_date()
                return
            if self._section == 0:
                self._day = ""
            elif self._section == 1:
                self._month = ""
            else:
                self._year = ""
            self._render()
            return

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        if self.hasSelectedText():
            return
        current = self.text()
        if not current:
            self._section = 0
            return
        pos = self.cursorPosition()
        first_slash = current.find("/")
        second_slash = current.find("/", first_slash + 1)
        if first_slash < 0 or pos <= first_slash:
            self._section = 0
        elif second_slash < 0 or pos <= second_slash:
            if len(self._day) == 1:
                self._day = f"0{self._day}"
            self._section = 1
        else:
            if len(self._day) == 1:
                self._day = f"0{self._day}"
            if len(self._month) == 1:
                self._month = f"0{self._month}"
            self._section = 2
        self._render()

    def focusOutEvent(self, event: QFocusEvent) -> None:
        if self._day or self._month or self._year:
            if len(self._day) == 1:
                self._day = f"0{self._day}"
            if len(self._month) == 1:
                self._month = f"0{self._month}"
            self._render()
        super().focusOutEvent(event)


class DateInput(QWidget):
    """Empty-by-default dd/mm/yyyy input with auto-advance, zero-padding, and calendar picker."""

    dateChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)

        self.line_edit = _DateLineEdit()
        self.line_edit.textChanged.connect(lambda _t: self.dateChanged.emit())
        row.addWidget(self.line_edit, 1)

        self.pick_btn = QPushButton("📅")
        self.pick_btn.setToolTip("Chọn ngày từ lịch")
        self.pick_btn.setFixedSize(34, 34)
        self.pick_btn.setStyleSheet("QPushButton { min-height: 0px; padding: 0px; }")
        self.pick_btn.clicked.connect(self._open_calendar)
        row.addWidget(self.pick_btn)

    def _open_calendar(self) -> None:
        popup = QDialog(self, Qt.WindowType.Popup)
        popup_layout = QVBoxLayout(popup)
        popup_layout.setContentsMargins(4, 4, 4, 4)
        cal = QCalendarWidget(popup)
        cal.setMaximumDate(QDate.currentDate())
        cal.setMinimumDate(QDate(1900, 1, 1))
        try:
            current = self.date_value()
            if current is not None:
                cal.setSelectedDate(QDate(current.year, current.month, current.day))
        except SinhvienServiceError:
            pass
        cal.clicked.connect(lambda qd: (self.setDate(qd), popup.accept()))
        popup_layout.addWidget(cal)
        pos = self.mapToGlobal(self.rect().bottomLeft())
        popup.move(pos)
        popup.exec()

    def clear(self) -> None:
        self.line_edit.clear_date()

    def text(self) -> str:
        return self.line_edit.text().strip()

    def setDate(self, qdate: QDate) -> None:
        self.line_edit.set_date_text(qdate.toString("dd/MM/yyyy"))

    def date_value(self) -> date | None:
        d_str, m_str, y_str = self.line_edit.date_parts()
        if not (d_str or m_str or y_str):
            return None
        if not d_str or not m_str or len(y_str) != 4:
            raise SinhvienServiceError(
                "Ngày sinh không hợp lệ. Vui lòng nhập đúng định dạng dd/mm/yyyy (VD: 15/01/2004)."
            )
        normalized = f"{d_str.zfill(2)}/{m_str.zfill(2)}/{y_str}"
        try:
            return datetime.strptime(normalized, "%d/%m/%Y").date()
        except ValueError:
            raise SinhvienServiceError(
                "Ngày sinh không hợp lệ. Vui lòng nhập đúng định dạng dd/mm/yyyy (VD: 15/01/2004)."
            ) from None

    def setEnabled(self, enabled: bool) -> None:
        self.line_edit.setEnabled(enabled)
        self.pick_btn.setEnabled(enabled)
        super().setEnabled(enabled)


class SinhvienManagementDialog(WorkspacePage):
    navigate_requested = Signal(str)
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
        self._editing_student: Sinhvien | None = None
        self._show_all_mode = False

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
        self.lop_combo.setMinimumWidth(250)
        self.lop_combo.setEditable(True)
        self.lop_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.lop_combo.lineEdit().setPlaceholderText("-- Chọn hoặc nhập lớp để tìm --")
        self.lop_combo.currentIndexChanged.connect(self._on_lop_changed)
        self.lop_combo.editTextChanged.connect(self._on_lop_changed)
        search_bar.addWidget(self.lop_combo)

        self.manage_lop_btn = QPushButton("Quản lý lớp")
        self.manage_lop_btn.setObjectName("manageLopFromSvButton")
        self.manage_lop_btn.clicked.connect(self._open_lop_management)
        search_bar.addWidget(self.manage_lop_btn)

        search_bar.addSpacing(8)
        search_bar.addWidget(QLabel("Tìm kiếm:"))
        self.search_input = QLineEdit()
        self.search_input.setObjectName("svSearchInput")
        self.search_input.setPlaceholderText("Nhập mã SV hoặc họ tên để tìm...")
        self.search_input.textChanged.connect(self._on_search_changed)
        self.search_input.returnPressed.connect(self._on_search_changed)
        search_bar.addWidget(self.search_input, 1)

        self.search_button = QPushButton("🔍")
        self.search_button.setObjectName("svSearchButton")
        self.search_button.setToolTip("Hiển thị toàn bộ sinh viên")
        self.search_button.setFixedSize(36, 34)
        self.search_button.setStyleSheet("QPushButton { min-height: 0px; padding: 0px; }")
        self.search_button.clicked.connect(self._show_all_students)
        search_bar.addWidget(self.search_button)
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
        self.form_lop_combo.setEditable(True)
        self.form_lop_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.form_lop_combo.lineEdit().setPlaceholderText("-- Chọn hoặc nhập lớp để tìm --")
        self.form_lop_combo.currentIndexChanged.connect(self._update_button_states)
        self.form_lop_combo.editTextChanged.connect(self._update_button_states)

        self.phai_combo = QComboBox()
        self.phai_combo.setObjectName("svPhaiCombo")
        self.phai_combo.setPlaceholderText("-- Chọn phái --")
        self.phai_combo.addItem("Nam", True)
        self.phai_combo.addItem("Nữ", False)
        self.phai_combo.setCurrentIndex(-1)
        self.phai_combo.currentIndexChanged.connect(self._update_button_states)

        self.ngaysinh_input = DateInput()
        self.ngaysinh_input.setObjectName("svNgaysinhInput")
        self.ngaysinh_input.dateChanged.connect(self._update_button_states)

        self.noisinh_input = ProvinceComboBox("Chọn hoặc nhập tỉnh/thành...", 40)
        self.noisinh_input.setObjectName("svNoisinhInput")
        self.noisinh_input.editTextChanged.connect(self._update_button_states)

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

        self.undo_button = QPushButton("Hủy chỉnh sửa")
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
        self.navigate_requested.emit("Quản lý lớp")

    def _load_lops(self, select_malop: str | None = None) -> None:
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
        filter_completer = QCompleter(self.lop_combo.model(), self.lop_combo)
        filter_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        filter_completer.setFilterMode(Qt.MatchFlag.MatchContains)
        filter_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.lop_combo.setCompleter(filter_completer)
        self.lop_combo.setCurrentIndex(-1)
        self.lop_combo.setEditText("")

        completer = QCompleter(self.form_lop_combo.model(), self.form_lop_combo)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.form_lop_combo.setCompleter(completer)
        if select_malop:
            index = self.lop_combo.findData(select_malop)
            if index >= 0:
                self.lop_combo.setCurrentIndex(index)
        self.lop_combo.blockSignals(False)
        self.form_lop_combo.blockSignals(False)

        self._load_students()
        self._reset_to_add_mode()

    def refresh_after_undo(self) -> None:
        self._load_lops(self._selected_filter_malop())

    def _on_lop_changed(self) -> None:
        self._show_all_mode = False
        self._load_students()

    def _on_search_changed(self) -> None:
        self._show_all_mode = False
        self._load_students()

    def _show_all_students(self) -> None:
        self._show_all_mode = True
        self.lop_combo.blockSignals(True)
        self.search_input.blockSignals(True)
        self.lop_combo.setCurrentIndex(-1)
        self.lop_combo.setEditText("")
        self.search_input.clear()
        self.lop_combo.blockSignals(False)
        self.search_input.blockSignals(False)
        self._load_students()

    def _selected_filter_malop(self) -> str:
        return self._resolve_malop_from_combo(self.lop_combo)

    def _selected_form_malop(self) -> str:
        return self._resolve_malop_from_combo(self.form_lop_combo)

    def _resolve_malop_from_combo(self, combo: QComboBox) -> str:
        text = combo.currentText().strip()
        if not text:
            return ""
        idx = combo.findText(text, Qt.MatchFlag.MatchFixedString)
        if idx >= 0:
            return str(combo.itemData(idx) or "").strip().upper()
        for lop in self._lops:
            if text.upper() == lop.malop.upper():
                return lop.malop
        return ""

    def _load_students(self) -> None:
        malop = self._selected_filter_malop()
        keyword = self.search_input.text().strip()
        if not self._show_all_mode and not malop and not keyword:
            self._students = []
            self.sv_table.setRowCount(0)
            self.count_label.setText("0 sinh viên")
            return

        try:
            if self._show_all_mode:
                self._students = self._service.find_all()
            elif malop:
                self._students = self._service.find_by_lop(malop, keyword=keyword)
            else:
                self._students = self._service.search_all(keyword)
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
        self._editing_student = None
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
        self.form_lop_combo.setCurrentIndex(-1)
        self.form_lop_combo.setEditText("")
        self.phai_combo.setCurrentIndex(-1)
        self.ngaysinh_input.clear()
        self.nghihoc_check.setChecked(False)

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
        self._editing_student = sv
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
            self.ngaysinh_input.clear()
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
            sv = self._editing_student
            if sv is None:
                return False
            sv_date_str = (
                sv.ngaysinh.strftime("%d/%m/%Y")
                if isinstance(sv.ngaysinh, (date, datetime))
                else ""
            )
            return (
                self.ho_input.text().strip() != (sv.ho or "")
                or self.ten_input.text().strip() != (sv.ten or "")
                or self._selected_form_malop() != sv.malop
                or self.phai_combo.currentData() != sv.phai
                or self.ngaysinh_input.text() != sv_date_str
                or self.noisinh_input.text().strip() != (sv.noisinh or "")
                or self.diachi_input.text().strip() != (sv.diachi or "")
                or self.ghichu_input.text().strip() != (sv.ghichu or "")
                or self.nghihoc_check.isChecked() != sv.nghihoc
            )
        return bool(
            self.ho_input.text().strip()
            or self.ten_input.text().strip()
            or self.form_lop_combo.currentText().strip()
            or self.phai_combo.currentIndex() >= 0
            or self.ngaysinh_input.text()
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
        malop = self._selected_form_malop()
        phai = self.phai_combo.currentData()
        noisinh = self.noisinh_input.text().strip()
        diachi = self.diachi_input.text().strip()
        ghichu = self.ghichu_input.text().strip()
        nghihoc = self.nghihoc_check.isChecked()

        if not malop:
            show_feedback(self, "warning", "Không thể lưu sinh viên", "Vui lòng chọn lớp hợp lệ cho sinh viên.")
            return
        if phai is None:
            show_feedback(self, "warning", "Không thể lưu sinh viên", "Vui lòng chọn Phái (Nam hoặc Nữ).")
            return

        try:
            ngaysinh = self.ngaysinh_input.date_value()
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
                    hinh=self._editing_student.hinh if self._editing_student else None,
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
