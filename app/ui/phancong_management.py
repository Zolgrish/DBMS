"""Admin-only Teaching Assignment (PhanCong) management dialog."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.services.lecturer_service import LecturerService, LecturerServiceError
from app.services.lop_service import LopService, LopServiceError
from app.services.monhoc_service import MonhocService, MonhocServiceError
from app.services.role_portal_service import RolePortalService, RolePortalServiceError
from app.ui.styles import DIALOG_STYLE


class PhanCongManagementDialog(QDialog):
    UNASSIGNED_HEADERS = ("Mã lớp", "Tên lớp", "Mã MH", "Tên môn học")
    ASSIGNED_HEADERS = ("Mã GV", "Họ tên giảng viên", "Mã lớp", "Tên lớp", "Mã MH", "Tên môn học")

    def __init__(
        self,
        portal_service: RolePortalService | None = None,
        lecturer_service: LecturerService | None = None,
        lop_service: LopService | None = None,
        monhoc_service: MonhocService | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._service = portal_service or RolePortalService()
        self._lecturer_service = lecturer_service or LecturerService()
        self._lop_service = lop_service or LopService()
        self._monhoc_service = monhoc_service or MonhocService()
        self._unassigned_items: list[dict] = []
        self._assigned_items: list[dict] = []

        self.setWindowTitle("Quản lý Phân công giảng dạy")
        self.resize(960, 680)
        self.setStyleSheet(DIALOG_STYLE)

        layout = QVBoxLayout(self)

        # Filter bar by Class
        filter_bar = QHBoxLayout()
        filter_bar.addWidget(QLabel("Lọc theo lớp:"))
        self.filter_lop_combo = QComboBox()
        self.filter_lop_combo.setObjectName("phanCongFilterLopCombo")
        self.filter_lop_combo.setMinimumWidth(260)
        self.filter_lop_combo.currentIndexChanged.connect(self._reload_tables)
        filter_bar.addWidget(self.filter_lop_combo)
        filter_bar.addStretch()
        layout.addLayout(filter_bar)

        # --- UPPER SECTION: Unassigned (Lop, Monhoc) ---
        unassigned_group = QGroupBox("Các môn học chưa được phân công giảng viên")
        unassigned_layout = QVBoxLayout(unassigned_group)

        self.unassigned_table = QTableWidget(0, len(self.UNASSIGNED_HEADERS))
        self.unassigned_table.setObjectName("unassignedPhanCongTable")
        self.unassigned_table.setHorizontalHeaderLabels(self.UNASSIGNED_HEADERS)
        self.unassigned_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.unassigned_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.unassigned_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.unassigned_table.horizontalHeader().setStretchLastSection(True)
        unassigned_layout.addWidget(self.unassigned_table)

        assign_bar = QHBoxLayout()
        assign_bar.addWidget(QLabel("Chọn giảng viên phụ trách:"))
        self.assign_gv_combo = QComboBox()
        self.assign_gv_combo.setObjectName("assignGvCombo")
        self.assign_gv_combo.setMinimumWidth(260)
        assign_bar.addWidget(self.assign_gv_combo)

        self.add_button = QPushButton("Phân công cho dòng đang chọn")
        self.add_button.setObjectName("addPhanCongButton")
        self.add_button.clicked.connect(self._assign_selected)
        assign_bar.addWidget(self.add_button)
        assign_bar.addStretch()
        unassigned_layout.addLayout(assign_bar)

        layout.addWidget(unassigned_group, 1)

        # --- LOWER SECTION: Assigned PhanCong ---
        assigned_group = QGroupBox("Danh sách phân công hiện tại")
        assigned_layout = QVBoxLayout(assigned_group)

        self.table = QTableWidget(0, len(self.ASSIGNED_HEADERS))
        self.table.setObjectName("phanCongTable")
        self.table.setHorizontalHeaderLabels(self.ASSIGNED_HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemSelectionChanged.connect(self._on_assigned_selection_changed)
        assigned_layout.addWidget(self.table)

        edit_bar = QHBoxLayout()
        edit_bar.addWidget(QLabel("Đổi sang giảng viên:"))
        self.edit_gv_combo = QComboBox()
        self.edit_gv_combo.setObjectName("editGvCombo")
        self.edit_gv_combo.setMinimumWidth(260)
        edit_bar.addWidget(self.edit_gv_combo)

        self.edit_button = QPushButton("Sửa phân công")
        self.edit_button.setObjectName("editPhanCongButton")
        self.edit_button.clicked.connect(self._edit_selected)
        edit_bar.addWidget(self.edit_button)

        self.delete_button = QPushButton("Xóa phân công")
        self.delete_button.setObjectName("deletePhanCongButton")
        self.delete_button.clicked.connect(self._delete_selected)
        edit_bar.addWidget(self.delete_button)

        edit_bar.addStretch()
        close_button = QPushButton("Thoát")
        close_button.clicked.connect(self.accept)
        edit_bar.addWidget(close_button)
        assigned_layout.addLayout(edit_bar)

        layout.addWidget(assigned_group, 1)

        self._load_combos()
        self._reload_tables()

    def _load_combos(self) -> None:
        self.filter_lop_combo.blockSignals(True)
        self.filter_lop_combo.clear()
        self.filter_lop_combo.addItem("Tất cả các lớp", None)
        self.assign_gv_combo.clear()
        self.edit_gv_combo.clear()
        try:
            for lop in self._lop_service.find_all():
                self.filter_lop_combo.addItem(f"{lop.malop} - {lop.tenlop}", lop.malop)
            for gv in self._lecturer_service.find_all_lecturers():
                name = " ".join(p for p in (gv.ho, gv.ten) if p).strip()
                label = f"{gv.magv} - {name}" if name else gv.magv
                self.assign_gv_combo.addItem(label, gv.magv)
                self.edit_gv_combo.addItem(label, gv.magv)
        except (LecturerServiceError, LopServiceError, MonhocServiceError, PermissionError) as error:
            QMessageBox.critical(self, "Lỗi tải dữ liệu", str(error))
        self.filter_lop_combo.blockSignals(False)

    def _reload_tables(self) -> None:
        malop = self.filter_lop_combo.currentData()
        try:
            self._unassigned_items = self._service.find_unassigned_phancong(malop=malop)
            self._assigned_items = self._service.find_all_phancong(malop=malop)
        except (RolePortalServiceError, PermissionError) as error:
            QMessageBox.critical(self, "Lỗi tải phân công", str(error))
            self._unassigned_items = []
            self._assigned_items = []

        self.unassigned_table.setRowCount(len(self._unassigned_items))
        for row, item in enumerate(self._unassigned_items):
            values = (item["malop"], item["tenlop"], item["mamh"], item["tenmh"])
            for col, val in enumerate(values):
                cell = QTableWidgetItem(val)
                cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.unassigned_table.setItem(row, col, cell)
        self.unassigned_table.resizeColumnsToContents()

        self.table.setRowCount(len(self._assigned_items))
        for row, item in enumerate(self._assigned_items):
            values = (
                item["magv"],
                item["hoten_gv"],
                item["malop"],
                item["tenlop"],
                item["mamh"],
                item["tenmh"],
            )
            for col, val in enumerate(values):
                cell = QTableWidgetItem(val)
                cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.table.setItem(row, col, cell)
        self.table.resizeColumnsToContents()

    def _on_assigned_selection_changed(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self._assigned_items):
            magv = self._assigned_items[row]["magv"]
            idx = self.edit_gv_combo.findData(magv)
            if idx >= 0:
                self.edit_gv_combo.setCurrentIndex(idx)

    def _assign_selected(self) -> None:
        row = self.unassigned_table.currentRow()
        if row < 0 or row >= len(self._unassigned_items):
            QMessageBox.information(
                self,
                "Chọn môn học",
                "Hãy chọn một dòng môn học chưa phân công ở bảng phía trên.",
            )
            return
        magv = self.assign_gv_combo.currentData() or ""
        if not magv:
            QMessageBox.warning(self, "Thiếu giảng viên", "Vui lòng chọn giảng viên để phân công.")
            return
        item = self._unassigned_items[row]
        try:
            self._service.add_phancong(magv, item["malop"], item["mamh"])
        except (RolePortalServiceError, PermissionError) as error:
            QMessageBox.warning(self, "Không thể thêm phân công", str(error))
            return
        self._reload_tables()

    def _edit_selected(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._assigned_items):
            QMessageBox.information(
                self,
                "Chọn phân công",
                "Hãy chọn một dòng phân công ở bảng phía dưới để đổi giảng viên.",
            )
            return
        new_magv = self.edit_gv_combo.currentData() or ""
        if not new_magv:
            QMessageBox.warning(self, "Thiếu giảng viên", "Vui lòng chọn giảng viên mới.")
            return
        item = self._assigned_items[row]
        if item["magv"] == new_magv:
            QMessageBox.information(self, "Không có thay đổi", "Giảng viên mới trùng với giảng viên hiện tại.")
            return
        try:
            self._service.update_phancong(item["magv"], new_magv, item["malop"], item["mamh"])
        except (RolePortalServiceError, PermissionError) as error:
            QMessageBox.warning(self, "Không thể sửa phân công", str(error))
            return
        QMessageBox.information(
            self,
            "Thành công",
            f"Đã đổi giảng viên môn {item['mamh']} lớp {item['malop']} sang {new_magv}.",
        )
        self._reload_tables()

    def _delete_selected(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._assigned_items):
            QMessageBox.information(self, "Chọn phân công", "Hãy chọn một dòng phân công để xóa.")
            return
        item = self._assigned_items[row]
        answer = QMessageBox.question(
            self,
            "Xác nhận xóa phân công",
            f"Xóa phân công {item['magv']} dạy {item['mamh']} cho lớp {item['malop']}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.delete_phancong(item["magv"], item["malop"], item["mamh"])
        except (RolePortalServiceError, PermissionError) as error:
            QMessageBox.warning(self, "Không thể xóa phân công", str(error))
            return
        self._reload_tables()
