"""Admin-only Teaching Assignment (PhanCong) management dialog."""

from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.services.lecturer_service import LecturerService, LecturerServiceError
from app.services.lop_service import LopService, LopServiceError
from app.services.monhoc_service import MonhocService
from app.services.role_portal_service import RolePortalService, RolePortalServiceError
from app.ui.styles import DIALOG_STYLE, page_layout, style_table, show_feedback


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
        self._unassigned_items: list[dict] = []
        self._assigned_items: list[dict] = []

        self.setWindowTitle("Quản lý Phân công giảng dạy")
        self.resize(960, 680)
        self.setStyleSheet(DIALOG_STYLE)

        layout = page_layout(self, "Phân công giảng dạy", "Gán giảng viên cho từng lớp và môn học.")

        filters = QHBoxLayout()
        filters.addWidget(QLabel("Lọc theo lớp"))
        self.filter_lop_combo = QComboBox()
        self.filter_lop_combo.setObjectName("phanCongFilterLopCombo")
        self.filter_lop_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.filter_lop_combo.setMinimumContentsLength(20)
        filters.addWidget(self.filter_lop_combo, 1)
        filters.addStretch(1)
        layout.addLayout(filters)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("assignmentTabs")
        self.tabs.setStyleSheet("""
            QTabWidget#assignmentTabs::pane { background: white; border: 1px solid #E2E8F0; border-radius: 6px; }
            QTabBar::tab { background: #F1F5F9; color: #475569; padding: 10px 18px; border: 1px solid #E2E8F0; }
            QTabBar::tab:selected { background: white; color: #1D4ED8; border-bottom: 2px solid #2563EB; font-weight: 600; }
        """)
        unassigned_group = QWidget()
        unassigned_layout = QVBoxLayout(unassigned_group)
        self.unassigned_table = self._make_table(self.UNASSIGNED_HEADERS, "unassignedPhanCongTable")
        unassigned_layout.addWidget(self.unassigned_table, 1)
        assign_bar = QHBoxLayout()
        assign_bar.addWidget(QLabel("Giảng viên phụ trách"))
        self.assign_gv_combo = self._make_lecturer_combo("assignGvCombo")
        assign_bar.addWidget(self.assign_gv_combo, 1)
        self.add_button = QPushButton("Phân công")
        self.add_button.setObjectName("addPhanCongButton")
        self.add_button.setProperty("variant", "primary")
        self.add_button.clicked.connect(self._assign_selected)
        assign_bar.addWidget(self.add_button)
        unassigned_layout.addLayout(assign_bar)
        self.tabs.addTab(unassigned_group, "Chưa phân công")

        assigned_group = QWidget()
        assigned_layout = QVBoxLayout(assigned_group)
        self.table = self._make_table(self.ASSIGNED_HEADERS, "phanCongTable")
        assigned_layout.addWidget(self.table, 1)
        edit_bar = QHBoxLayout()
        edit_bar.addWidget(QLabel("Đổi giảng viên"))
        self.edit_gv_combo = self._make_lecturer_combo("editGvCombo")
        edit_bar.addWidget(self.edit_gv_combo, 1)
        self.edit_button = QPushButton("Sửa phân công")
        self.edit_button.setObjectName("editPhanCongButton")
        self.edit_button.setProperty("variant", "primary")
        self.edit_button.clicked.connect(self._edit_selected)
        edit_bar.addWidget(self.edit_button)
        self.delete_button = QPushButton("Xóa phân công")
        self.delete_button.setObjectName("deletePhanCongButton")
        self.delete_button.setProperty("variant", "danger")
        self.delete_button.clicked.connect(self._delete_selected)
        edit_bar.addWidget(self.delete_button)
        assigned_layout.addLayout(edit_bar)
        self.tabs.addTab(assigned_group, "Đã phân công")
        layout.addWidget(self.tabs, 1)
        buttons = QHBoxLayout()
        buttons.addStretch()
        close_button = QPushButton("Đóng")
        close_button.clicked.connect(self.accept)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

        self._load_combos()
        self.filter_lop_combo.currentIndexChanged.connect(self._reload_tables)
        self.unassigned_table.itemSelectionChanged.connect(self._sync_actions)
        self.table.itemSelectionChanged.connect(self._on_assigned_selection_changed)
        self.assign_gv_combo.currentIndexChanged.connect(self._sync_actions)
        self.edit_gv_combo.currentIndexChanged.connect(self._sync_actions)
        self._reload_tables()

    @staticmethod
    def _make_table(headers, name):
        table = QTableWidget(0, len(headers))
        table.setObjectName(name)
        table.setHorizontalHeaderLabels(headers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        style_table(table, 1)
        return table

    @staticmethod
    def _make_lecturer_combo(name):
        combo = QComboBox()
        combo.setObjectName(name)
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(14)
        return combo

    def _load_combos(self) -> None:
        self.filter_lop_combo.addItem("Tất cả các lớp", None)
        try:
            for lop in self._lop_service.find_all():
                self.filter_lop_combo.addItem(f"{lop.malop} - {lop.tenlop}", lop.malop)
            for gv in self._lecturer_service.find_all_lecturers():
                name = " ".join(p for p in (gv.ho, gv.ten) if p).strip()
                label = f"{gv.magv} - {name}" if name else gv.magv
                self.assign_gv_combo.addItem(label, gv.magv)
                self.edit_gv_combo.addItem(label, gv.magv)
        except (LecturerServiceError, LopServiceError, PermissionError) as error:
            show_feedback(self, "critical", "Lỗi tải dữ liệu", str(error))

    def _reload_tables(self) -> None:
        malop = self.filter_lop_combo.currentData()
        try:
            self._unassigned_items = self._service.find_unassigned_phancong(malop=malop)
            self._assigned_items = self._service.find_all_phancong(malop=malop)
        except (RolePortalServiceError, PermissionError) as error:
            show_feedback(self, "critical", "Lỗi tải phân công", str(error))
            self._unassigned_items = []
            self._assigned_items = []
        self._fill_table(self.unassigned_table, self._unassigned_items,
                         ("malop", "tenlop", "mamh", "tenmh"))
        self._fill_table(self.table, self._assigned_items,
                         ("magv", "hoten_gv", "malop", "tenlop", "mamh", "tenmh"))
        self._on_assigned_selection_changed()

    def refresh_after_undo(self) -> None:
        malop = self.filter_lop_combo.currentData()
        with QSignalBlocker(self.filter_lop_combo), QSignalBlocker(self.assign_gv_combo), QSignalBlocker(self.edit_gv_combo):
            self.filter_lop_combo.clear()
            self.assign_gv_combo.clear()
            self.edit_gv_combo.clear()
            self._load_combos()
            self.filter_lop_combo.setCurrentIndex(max(0, self.filter_lop_combo.findData(malop)))
        self._reload_tables()

    @staticmethod
    def _fill_table(table, items, fields):
        with QSignalBlocker(table):
            table.clearSelection()
            table.setCurrentCell(-1, -1)
            table.setRowCount(len(items))
            for row, item in enumerate(items):
                for col, field in enumerate(fields):
                    cell = QTableWidgetItem(str(item[field]))
                    cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    table.setItem(row, col, cell)
        table.resizeColumnsToContents()

    @staticmethod
    def _selected_item(table, items):
        selected = table.selectionModel().selectedRows()
        row = selected[0].row() if selected else -1
        return items[row] if 0 <= row < len(items) else None

    def _sync_actions(self) -> None:
        unassigned = self._selected_item(self.unassigned_table, self._unassigned_items)
        assigned = self._selected_item(self.table, self._assigned_items)
        new_magv = self.edit_gv_combo.currentData()
        self.add_button.setEnabled(unassigned is not None and bool(self.assign_gv_combo.currentData()))
        self.edit_button.setEnabled(assigned is not None and bool(new_magv) and new_magv != assigned["magv"])
        self.delete_button.setEnabled(assigned is not None)

    def _on_assigned_selection_changed(self) -> None:
        item = self._selected_item(self.table, self._assigned_items)
        self.edit_gv_combo.setCurrentIndex(self.edit_gv_combo.findData(item["magv"]) if item else -1)
        self._sync_actions()

    def _assign_selected(self) -> None:
        item = self._selected_item(self.unassigned_table, self._unassigned_items)
        magv = self.assign_gv_combo.currentData()
        if item is None or not magv:
            return
        try:
            self._service.add_phancong(magv, item["malop"], item["mamh"])
        except (RolePortalServiceError, PermissionError) as error:
            show_feedback(self, "warning", "Không thể thêm phân công", str(error))
            return
        self._reload_tables()

    def _edit_selected(self) -> None:
        item = self._selected_item(self.table, self._assigned_items)
        new_magv = self.edit_gv_combo.currentData()
        if item is None or not new_magv or new_magv == item["magv"]:
            return
        try:
            self._service.update_phancong(item["magv"], new_magv, item["malop"], item["mamh"])
        except (RolePortalServiceError, PermissionError) as error:
            show_feedback(self, "warning", "Không thể sửa phân công", str(error))
            return
        show_feedback(self, "information", "Thành công",
                      f"Đã đổi giảng viên môn {item['mamh']} lớp {item['malop']} sang {new_magv}.")
        self._reload_tables()

    def _delete_selected(self) -> None:
        item = self._selected_item(self.table, self._assigned_items)
        if item is None:
            return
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
            show_feedback(self, "warning", "Không thể xóa phân công", str(error))
            return
        self._reload_tables()
