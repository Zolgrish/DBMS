"""Grading (Nhap diem) dialog for Admin and Lecturer (Lan 1 & Lan 2)."""

import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QGroupBox,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.models.diem import DiemSinhvienRow
from app.services.diem_service import DiemService, DiemServiceError
from app.services.role_portal_service import RolePortalService
from app.ui.styles import DIALOG_STYLE, WorkspacePage, heading, muted, panel, show_feedback
from app.utils import session


class DiemManagementDialog(WorkspacePage):
    navigate_requested = Signal(str)
    HEADERS = ("Mã SV", "Họ và tên", "Điểm", "Trạng thái")

    def __init__(
        self,
        diem_service: DiemService | None = None,
        portal_service: RolePortalService | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._service = diem_service or DiemService()
        self._portal_service = portal_service or RolePortalService()
        self._rows: list[DiemSinhvienRow] = []
        self._active_malop: str | None = None
        self._active_mamh: str | None = None
        self._active_lan: int | None = None
        self._original_grades: list[str] = []
        self._assignments_by_mamh: dict[str, list[tuple[str, str]]] = {}
        self._assignment_lookup_ok = False

        self.setWindowTitle("Nhập điểm sinh viên")
        self.resize(820, 560)
        self.setStyleSheet(DIALOG_STYLE)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)
        layout.addWidget(heading("Nhập điểm sinh viên"))
        layout.addWidget(muted("Nhập và cập nhật kết quả thi theo lớp, môn học và lần thi."))

        # Selection Bar: Lớp -> Môn học -> Lần thi -> Bắt đầu
        filter_group = QGroupBox("Thông tin môn thi")
        filter_layout = QHBoxLayout(filter_group)

        filter_layout.addWidget(QLabel("Lớp:"))
        self.lop_combo = QComboBox()
        self.lop_combo.setObjectName("diemLopCombo")
        self.lop_combo.setAccessibleName("Lớp học")
        self.lop_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.lop_combo.setMinimumContentsLength(12)
        self.lop_combo.currentIndexChanged.connect(self._on_lop_changed)
        filter_layout.addWidget(self.lop_combo, 1)

        filter_layout.addSpacing(10)
        filter_layout.addWidget(QLabel("Môn học:"))
        self.monhoc_combo = QComboBox()
        self.monhoc_combo.setObjectName("diemMonhocCombo")
        self.monhoc_combo.setAccessibleName("Môn học")
        self.monhoc_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.monhoc_combo.setMinimumContentsLength(14)
        self.monhoc_combo.currentIndexChanged.connect(self._filters_changed)
        filter_layout.addWidget(self.monhoc_combo, 2)

        filter_layout.addSpacing(10)
        filter_layout.addWidget(QLabel("Lần thi:"))
        self.lan_combo = QComboBox()
        self.lan_combo.setObjectName("diemLanCombo")
        self.lan_combo.addItem("Lần 1", 1)
        self.lan_combo.addItem("Lần 2", 2)
        self.lan_combo.setAccessibleName("Lần thi")
        self.lan_combo.currentIndexChanged.connect(self._filters_changed)
        filter_layout.addWidget(self.lan_combo)

        filter_layout.addSpacing(12)
        self.start_button = QPushButton("Tải danh sách")
        self.start_button.setObjectName("diemStartButton")
        self.start_button.setProperty("variant", "primary")
        self.start_button.clicked.connect(self._start_grading)
        filter_layout.addWidget(self.start_button)

        layout.addWidget(filter_group)

        hint = muted(
            "Lưu ý: Chỉ hiển thị sinh viên còn đang học. "
            "Nhập điểm từ 0 đến 10; ô trống được lưu NULL theo quy ước hiện tại."
        )
        layout.addWidget(hint)

        self.assignment_status_label = QLabel("")
        self.assignment_status_label.setObjectName("diemAssignmentStatusLabel")
        self.assignment_status_label.setWordWrap(True)
        self.assignment_status_label.setVisible(False)
        layout.addWidget(self.assignment_status_label)

        # Grading Grid
        table_panel = panel()
        table_layout = QVBoxLayout(table_panel)
        table_layout.setContentsMargins(16, 14, 16, 14)
        table_layout.setSpacing(12)
        grid_header = QHBoxLayout()
        self.context_label = QLabel("Danh sách nhập điểm")
        self.context_label.setProperty("section", True)
        grid_header.addWidget(self.context_label)
        grid_header.addStretch()
        self.progress = QProgressBar()
        self.progress.setFixedSize(90, 8)
        self.progress.setTextVisible(False)
        grid_header.addWidget(self.progress)
        self.progress_label = muted("0/0 có điểm")
        grid_header.addWidget(self.progress_label)
        table_layout.addLayout(grid_header)
        self.diem_table = QTableWidget(0, len(self.HEADERS))
        self.diem_table.setObjectName("diemTable")
        self.diem_table.setHorizontalHeaderLabels(self.HEADERS)
        self.diem_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.diem_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.diem_table.setAlternatingRowColors(True)
        self.diem_table.verticalHeader().setDefaultSectionSize(40)
        self.diem_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.diem_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.diem_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.diem_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.diem_table.itemChanged.connect(self._grade_changed)
        table_layout.addWidget(self.diem_table, 1)
        self.status_label = muted("Chọn lớp, môn học và lần thi rồi tải danh sách.")
        table_layout.addWidget(self.status_label)

        # Action Buttons
        buttons = QHBoxLayout()
        self.save_button = QPushButton("Ghi điểm")
        self.delete_button = QPushButton("Xóa điểm")
        self.undo_button = QPushButton("Hủy chỉnh sửa")
        self.phancong_button = QPushButton("Quản lý Phân công...")
        self.close_button = QPushButton("Đóng")

        self.save_button.setObjectName("saveDiemButton")
        self.delete_button.setObjectName("deleteDiemButton")
        self.undo_button.setObjectName("undoDiemButton")
        self.phancong_button.setObjectName("openPhanCongButton")
        self.close_button.setObjectName("closeDiemButton")
        self.save_button.setProperty("variant", "primary")
        self.delete_button.setProperty("variant", "danger")

        self.save_button.clicked.connect(self._save_grades)
        self.delete_button.clicked.connect(self._delete_selected_grade)
        self.undo_button.clicked.connect(self._reload_grid)
        self.phancong_button.clicked.connect(self._open_phancong)
        self.close_button.clicked.connect(self._close_requested)

        self.save_button.setEnabled(False)
        self.delete_button.setEnabled(False)
        self.undo_button.setEnabled(False)

        is_admin = bool(session.current_user and session.current_user.get("role") == "Admin")
        self.delete_button.setVisible(is_admin)
        self.phancong_button.setVisible(is_admin)

        buttons.addWidget(self.save_button)
        buttons.addWidget(self.delete_button)
        buttons.addWidget(self.undo_button)
        buttons.addWidget(self.phancong_button)
        buttons.addStretch()
        buttons.addWidget(self.close_button)
        table_layout.addLayout(buttons)
        layout.addWidget(table_panel, 1)

        self._load_lops()

    def _load_lops(self) -> None:
        try:
            lops = self._service.get_lops_for_grading()
        except (DiemServiceError, PermissionError) as error:
            show_feedback(self, "critical", "Lỗi tải danh sách lớp", str(error))
            lops = []

        self.lop_combo.blockSignals(True)
        self.lop_combo.clear()
        for lop in lops:
            self.lop_combo.addItem(f"{lop.malop} - {lop.tenlop}", lop.malop)
        self.lop_combo.blockSignals(False)

        self._on_lop_changed()

    def _is_admin(self) -> bool:
        return bool(session.current_user and session.current_user.get("role") == "Admin")

    def _load_assignments_for_lop(self, malop: str | None) -> None:
        self._assignments_by_mamh = {}
        self._assignment_lookup_ok = False
        if not malop or not self._is_admin():
            return
        try:
            items = self._portal_service.find_all_phancong(str(malop).strip().upper())
        except Exception:
            return
        for item in items:
            mamh = str(item.get("mamh", "")).strip().upper()
            magv = str(item.get("magv", "")).strip()
            hoten = str(item.get("hoten_gv", "")).strip()
            if mamh:
                self._assignments_by_mamh.setdefault(mamh, []).append((magv, hoten))
        self._assignment_lookup_ok = True

    def _update_assignment_status_label(self) -> None:
        if not self._is_admin() or not self._assignment_lookup_ok or self.monhoc_combo.currentData() is None:
            self.assignment_status_label.setVisible(False)
            self.assignment_status_label.setText("")
            return
        mamh = str(self.monhoc_combo.currentData()).strip().upper()
        assigned = self._assignments_by_mamh.get(mamh, [])
        if assigned:
            gv_text = ", ".join(f"{name} ({magv})" if name else magv for magv, name in assigned)
            self.assignment_status_label.setText(f"GV phụ trách: {gv_text}")
            self.assignment_status_label.setStyleSheet("color: #0f766e; font-size: 12px; font-weight: 500;")
        else:
            self.assignment_status_label.setText(
                "Lưu ý: Môn này chưa phân công giảng viên cho lớp (Admin vẫn có thể xem/nhập/xóa điểm)."
            )
            self.assignment_status_label.setStyleSheet("color: #b45309; font-size: 12px; font-weight: 500;")
        self.assignment_status_label.setVisible(True)

    def _on_lop_changed(self) -> None:
        malop = self.lop_combo.currentData()
        self._load_assignments_for_lop(malop)
        self.monhoc_combo.blockSignals(True)
        self.monhoc_combo.clear()
        if malop:
            try:
                monhocs = self._service.get_monhocs_for_grading(malop)
            except (DiemServiceError, PermissionError) as error:
                show_feedback(self, "critical", "Lỗi tải môn học", str(error))
                monhocs = []
            for mh in monhocs:
                label = f"{mh.mamh} - {mh.tenmh}"
                if self._is_admin() and self._assignment_lookup_ok:
                    assigned = self._assignments_by_mamh.get(mh.mamh.strip().upper(), [])
                    if assigned:
                        gv_names = ", ".join(name or magv for magv, name in assigned)
                        label = f"{label} (GV: {gv_names})"
                    else:
                        label = f"{label} (Chưa phân công GV)"
                self.monhoc_combo.addItem(label, mh.mamh)
        self.monhoc_combo.blockSignals(False)
        self._filters_changed()

    def _filters_changed(self) -> None:
        self._update_start_button()
        self._update_assignment_status_label()
        self._update_grid_state()

    def _update_start_button(self) -> None:
        ready = (
            self.lop_combo.currentData() is not None
            and self.monhoc_combo.currentData() is not None
            and self.lan_combo.currentData() in (1, 2)
        )
        self.start_button.setEnabled(ready)

    def _clear_grid(self) -> None:
        self._rows = []
        self._active_malop = None
        self._active_mamh = None
        self._active_lan = None
        self._original_grades = []
        self.diem_table.setRowCount(0)
        self.context_label.setText("Danh sách nhập điểm")
        self._update_grid_state()

    def _filters_match(self) -> bool:
        return bool(self._rows) and (
            self.lop_combo.currentData(), self.monhoc_combo.currentData(), self.lan_combo.currentData()
        ) == (self._active_malop, self._active_mamh, self._active_lan)

    def _grade_texts(self) -> list[str]:
        return [self.diem_table.item(row, 2).text() for row in range(self.diem_table.rowCount())]

    def _is_dirty(self) -> bool:
        return self._grade_texts() != self._original_grades

    def can_leave(self) -> bool:
        if not self._is_dirty():
            return True
        return QMessageBox.question(
            self, "Điểm chưa lưu", "Bạn có muốn bỏ các điểm chưa lưu?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) == QMessageBox.StandardButton.Yes

    def _close_requested(self) -> None:
        if self.can_leave():
            self.accept()

    def _grade_changed(self, item: QTableWidgetItem) -> None:
        if item.column() == 2:
            self._update_grid_state()

    @staticmethod
    def _valid_grade(text: str) -> bool:
        try:
            value = DiemService.parse_grade(text)
            return value is None or math.isfinite(value)
        except DiemServiceError:
            return False

    def _update_grid_state(self) -> None:
        active = self._filters_match()
        valid = True
        filled = 0
        self.diem_table.blockSignals(True)
        for row in range(self.diem_table.rowCount()):
            cell = self.diem_table.item(row, 2)
            status = self.diem_table.item(row, 3)
            if cell is None or status is None:
                continue
            text = cell.text()
            good = self._valid_grade(text)
            valid = valid and good
            filled += int(good and bool(text.strip()))
            cell.setBackground(QColor("#FFFFFF") if good else QColor("#FEE2E2"))
            status.setText("Không hợp lệ" if not good else "Có điểm" if text.strip() else "Trống")
            status.setForeground(QColor("#B91C1C" if not good else "#15803D" if text.strip() else "#64748B"))
        self.diem_table.blockSignals(False)
        self.progress.setRange(0, max(1, len(self._rows)))
        self.progress.setValue(filled)
        self.progress_label.setText(f"{filled}/{len(self._rows)} có điểm")
        self.diem_table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.AnyKeyPressed if active else QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.save_button.setEnabled(active and valid)
        self.delete_button.setEnabled(active)
        self.undo_button.setEnabled(active)
        if not self._rows:
            message = "Chọn lớp, môn học và lần thi rồi tải danh sách."
        elif not active:
            message = "Bộ lọc đã thay đổi. Tải lại danh sách trước khi thao tác."
        elif not valid:
            message = "Điểm không hợp lệ. Kiểm tra các ô màu đỏ (0–10)."
        elif self._is_dirty():
            message = "Có thay đổi chưa lưu."
        else:
            message = f"{len(self._rows)} sinh viên đang học."
        self.status_label.setText(message)

    def _start_grading(self) -> None:
        malop = self.lop_combo.currentData()
        mamh = self.monhoc_combo.currentData()
        lan = self.lan_combo.currentData()
        if not malop or not mamh or lan not in (1, 2):
            return
        if not self.can_leave():
            return

        self._load_grading_grid(malop, mamh, lan)

    def _reload_grid(self) -> None:
        if self._filters_match():
            self._load_grading_grid(self._active_malop, self._active_mamh, self._active_lan)

    def refresh_after_undo(self) -> None:
        malop, mamh, lan = self.lop_combo.currentData(), self.monhoc_combo.currentData(), self.lan_combo.currentData()
        was_loaded = self._filters_match()
        self._clear_grid()
        self._load_lops()
        lop_index = self.lop_combo.findData(malop)
        if lop_index < 0:
            return
        self.lop_combo.setCurrentIndex(lop_index)
        subject_index = self.monhoc_combo.findData(mamh)
        if subject_index < 0:
            return
        self.monhoc_combo.setCurrentIndex(subject_index)
        self.lan_combo.setCurrentIndex(self.lan_combo.findData(lan))
        if was_loaded:
            self._load_grading_grid(malop, mamh, lan)

    def _load_grading_grid(self, malop: str, mamh: str, lan: int) -> None:
        try:
            rows = self._service.get_grading_list(malop, mamh, lan)
        except (DiemServiceError, PermissionError) as error:
            show_feedback(self, "warning", "Không thể mở danh sách nhập điểm", str(error))
            self._clear_grid()
            return

        if not rows:
            msg = (
                "Không có sinh viên nào cần nhập điểm lần 2 (tất cả sinh viên đã đạt >= 5)."
                if lan == 2
                else "Lớp này hiện chưa có sinh viên đang học."
            )
            show_feedback(self, "information", "Thông báo", msg)
            self._clear_grid()
            return

        self._active_malop = malop
        self._active_mamh = mamh
        self._active_lan = lan
        self._rows = rows
        self.diem_table.blockSignals(True)

        self.diem_table.setRowCount(len(rows))
        for row_idx, sv in enumerate(rows):
            masv_item = QTableWidgetItem(sv.masv)
            masv_item.setFlags(masv_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.diem_table.setItem(row_idx, 0, masv_item)

            name_item = QTableWidgetItem(sv.ho_ten)
            name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.diem_table.setItem(row_idx, 1, name_item)

            diem_text = "" if sv.diem is None else f"{sv.diem:g}"
            diem_item = QTableWidgetItem(diem_text)
            diem_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.diem_table.setItem(row_idx, 2, diem_item)
            status = QTableWidgetItem()
            status.setFlags(status.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.diem_table.setItem(row_idx, 3, status)
        self.diem_table.blockSignals(False)
        self._original_grades = self._grade_texts()
        self.context_label.setText(f"{malop} · {mamh} · Lần {lan}")
        self._update_grid_state()

    def _save_grades(self) -> None:
        if not self._filters_match() or not all(self._valid_grade(text) for text in self._grade_texts()):
            return

        items: list[tuple[str, str]] = []
        for row_idx, sv in enumerate(self._rows):
            cell = self.diem_table.item(row_idx, 2)
            raw_text = cell.text() if cell is not None else ""
            items.append((sv.masv, raw_text))

        try:
            self._service.save_grades(self._active_mamh, self._active_lan, items)
        except (DiemServiceError, PermissionError) as error:
            show_feedback(self, "warning", "Lỗi nhập điểm", str(error))
            return

        saved_context = f"Đã lưu điểm lần {self._active_lan} cho lớp {self._active_malop} - môn {self._active_mamh}."
        self._reload_grid()
        if self._rows:
            self.status_label.setText(saved_context)

    def _delete_selected_grade(self) -> None:
        if not self._filters_match() or not session.current_user or session.current_user.get("role") != "Admin":
            return
        row_idx = self.diem_table.currentRow()
        if row_idx < 0 or row_idx >= len(self._rows):
            show_feedback(self, "information", "Chọn sinh viên", "Hãy chọn một dòng sinh viên cần xóa điểm.")
            return
        sv = self._rows[row_idx]
        if not self.can_leave():
            return
        answer = QMessageBox.question(
            self,
            "Xác nhận xóa điểm",
            f"Xóa điểm lần {self._active_lan} môn {self._active_mamh} của sinh viên {sv.masv} — {sv.ho_ten}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.delete_grade(sv.masv, self._active_mamh, self._active_lan)
        except (DiemServiceError, PermissionError) as error:
            show_feedback(self, "warning", "Không thể xóa điểm", str(error))
            return
        show_feedback(self, "information", "Thành công", f"Đã xóa điểm của sinh viên {sv.masv}.")
        self._reload_grid()

    def _open_phancong(self) -> None:
        self.navigate_requested.emit("Phân công giảng dạy")

