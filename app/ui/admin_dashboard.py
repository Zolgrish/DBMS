"""Admin dashboard and its role-specific menu."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QProgressBar, QTableWidget, QTableWidgetItem, QVBoxLayout,
)

from app.models.user import User
from app.services.account_service import AccountService
from app.services.backup_restore_service import BackupRestoreService
from app.services.diem_service import DiemService
from app.services.lecturer_service import LecturerService
from app.services.lop_service import LopService
from app.services.monhoc_service import MonhocService
from app.services.sinhvien_service import SinhvienService
from app.ui.account_management import AccountManagementDialog
from app.ui.backup_restore import BackupRestoreDialog
from app.ui.dashboard_common import DashboardWindow
from app.ui.diem_management import DiemManagementDialog
from app.ui.lecturer_management import LecturerManagementDialog
from app.ui.lop_management import LopManagementDialog
from app.ui.monhoc_management import MonhocManagementDialog
from app.ui.phancong_management import PhanCongManagementDialog
from app.ui.sinhvien_management import SinhvienManagementDialog
from app.ui.reporting import ReportingDialog
from app.ui.styles import muted, panel
from app.services.lop_service import LopServiceError
from app.services.sinhvien_service import SinhvienServiceError
from app.services.lecturer_service import LecturerServiceError
from app.services.monhoc_service import MonhocServiceError
from app.utils import session


class AdminDashboard(DashboardWindow):
    def __init__(
        self,
        user: User,
        account_service: AccountService | None = None,
        backup_service: BackupRestoreService | None = None,
        lecturer_service: LecturerService | None = None,
        lop_service: LopService | None = None,
        sinhvien_service: SinhvienService | None = None,
        monhoc_service: MonhocService | None = None,
        diem_service: DiemService | None = None,
    ) -> None:
        super().__init__(
            user,
            "Bảng điều khiển quản trị",
            (
                "Quản lý lớp",
                "Quản lý sinh viên",
                "Quản lý giảng viên",
                "Quản lý môn học",
                "Phân công giảng dạy",
                "Quản lý tài khoản",
                "Nhập điểm",
                "Báo cáo / In ấn",
                "Đổi mật khẩu",
                "Sao lưu / Phục hồi",
            ),
        )
        self._account_service = account_service or AccountService()
        self._backup_service = backup_service or BackupRestoreService()
        self._lecturer_service = lecturer_service or LecturerService()
        self._lop_service = lop_service or LopService()
        self._sinhvien_service = sinhvien_service or SinhvienService(account_service=self._account_service)
        self._monhoc_service = monhoc_service or MonhocService()
        self._diem_service = diem_service or DiemService()
        self._overview_loaded = False
        self._build_overview()

    def _build_overview(self) -> None:
        self._metrics = {}
        grid = QGridLayout()
        grid.setSpacing(12)
        for index, name in enumerate(("Sinh viên", "Giảng viên", "Lớp học", "Môn học")):
            frame = panel()
            layout = QVBoxLayout(frame)
            layout.setContentsMargins(16, 16, 16, 16)
            layout.addWidget(muted(name))
            value = QLabel("—")
            value.setProperty("metric", True)
            layout.addWidget(value)
            self._metrics[name] = value
            grid.addWidget(frame, 0, index)
            grid.setColumnStretch(index, 1)
        self.overview_layout.addLayout(grid)

        middle = QHBoxLayout()
        summary = panel()
        self._chart_layout = QVBoxLayout(summary)
        self._chart_layout.setContentsMargins(16, 16, 16, 16)
        self._chart_title = QLabel("Sinh viên theo lớp")
        self._chart_title.setProperty("section", True)
        self._chart_layout.addWidget(self._chart_title)
        self._chart_layout.addWidget(muted("Nhấn Làm mới để tải danh sách."))
        middle.addWidget(summary, 3)
        quick = panel()
        shortcuts = QVBoxLayout(quick)
        shortcuts.setContentsMargins(16, 16, 16, 16)
        quick_title = QLabel("Thao tác nhanh")
        quick_title.setProperty("section", True)
        shortcuts.addWidget(quick_title)
        for action in ("Quản lý sinh viên", "Nhập điểm"):
            button = QPushButton(action)
            button.clicked.connect(lambda _checked=False, name=action: self._navigate(name))
            shortcuts.addWidget(button)
        shortcuts.addStretch()
        middle.addWidget(quick, 2)
        self.overview_layout.addLayout(middle)

        classes = panel()
        classes_layout = QVBoxLayout(classes)
        classes_layout.setContentsMargins(16, 16, 16, 16)
        toolbar = QHBoxLayout()
        title = QLabel("Danh sách lớp")
        title.setProperty("section", True)
        toolbar.addWidget(title)
        toolbar.addStretch()
        refresh = QPushButton("Làm mới")
        refresh.clicked.connect(self._refresh_overview)
        toolbar.addWidget(refresh)
        classes_layout.addLayout(toolbar)
        self._overview_table = QTableWidget(0, 3)
        self._overview_table.setHorizontalHeaderLabels(("Mã lớp", "Tên lớp", "Sinh viên"))
        self._overview_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._overview_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._overview_table.verticalHeader().hide()
        self._overview_table.verticalHeader().setDefaultSectionSize(38)
        self._overview_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self._overview_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._overview_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        classes_layout.addWidget(self._overview_table)
        self._overview_status = muted("")
        classes_layout.addWidget(self._overview_status)
        self.overview_layout.addWidget(classes, 1)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._overview_loaded:
            QTimer.singleShot(0, self._load_overview_if_visible)

    def _load_overview_if_visible(self) -> None:
        current = session.current_user
        if (self.isVisible() and not self._overview_loaded and current
                and current.get("role") == "Admin" and current.get("username") == self.user.username):
            self._refresh_overview()

    def _show_overview(self) -> None:
        super()._show_overview()
        if self._active_action is None and not self._overview_loaded:
            self._refresh_overview()

    def _refresh_overview(self) -> None:
        """Read only with the existing authenticated Admin services."""
        self._overview_loaded = True
        self._chart_title.setText("Sinh viên theo lớp")
        for value in self._metrics.values():
            value.setText("—")
        self._overview_table.setRowCount(0)
        while self._chart_layout.count() > 1:
            item = self._chart_layout.takeAt(1)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        try:
            classes = self._lop_service.find_all()
            counts = [(lop, len(self._sinhvien_service.find_by_lop(lop.malop))) for lop in classes]
            self._metrics["Sinh viên"].setText(str(sum(count for _, count in counts)))
            self._metrics["Lớp học"].setText(str(len(classes)))
            self._metrics["Giảng viên"].setText(str(len(self._lecturer_service.find_all_lecturers())))
            self._metrics["Môn học"].setText(str(len(self._monhoc_service.find_all())))
        except (LopServiceError, SinhvienServiceError, LecturerServiceError, MonhocServiceError, PermissionError) as error:
            self._overview_status.setText(f"Không tải được dữ liệu tổng quan: {error}")
            self._chart_layout.addWidget(muted("Chưa tải được dữ liệu."))
            return
        self._overview_table.setRowCount(len(counts))
        for row, (lop, count) in enumerate(counts):
            for col, value in enumerate((lop.malop, lop.tenlop, str(count))):
                cell = QTableWidgetItem(value)
                if col == 2:
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self._overview_table.setItem(row, col, cell)
        maximum = max((count for _, count in counts), default=1) or 1
        if len(counts) > 5:
            self._chart_title.setText("5 lớp có nhiều sinh viên nhất")
        for lop, count in sorted(counts, key=lambda entry: -entry[1])[:5]:
            label = QLabel(f"{lop.malop}  ·  {count} sinh viên")
            bar = QProgressBar()
            bar.setRange(0, maximum)
            bar.setValue(count)
            bar.setTextVisible(False)
            bar.setFixedHeight(10)
            self._chart_layout.addWidget(label)
            self._chart_layout.addWidget(bar)
        if not counts:
            self._chart_layout.addWidget(muted("Chưa có lớp học."))
        self._overview_status.setText(f"{len(counts)} lớp học")

    def _handle_action(self, action: str) -> None:
        if action == "Báo cáo / In ấn":
            self._open_workspace(action, lambda: ReportingDialog(parent=self))
            return
        if action == "Quản lý lớp":
            self._open_workspace(action, lambda: LopManagementDialog(lop_service=self._lop_service, parent=self))
            return
        if action == "Quản lý sinh viên":
            self._open_workspace(action, lambda: SinhvienManagementDialog(
                sinhvien_service=self._sinhvien_service,
                lop_service=self._lop_service,
                parent=self,
            ))
            return
        if action == "Quản lý môn học":
            self._open_workspace(action, lambda: MonhocManagementDialog(monhoc_service=self._monhoc_service, parent=self))
            return
        if action == "Phân công giảng dạy":
            self._open_workspace(action, lambda: PhanCongManagementDialog(
                lecturer_service=self._lecturer_service, lop_service=self._lop_service,
                monhoc_service=self._monhoc_service, parent=self))
            return
        if action == "Nhập điểm":
            self._open_workspace(action, lambda: DiemManagementDialog(diem_service=self._diem_service, parent=self))
            return
        if action == "Quản lý giảng viên":
            self._open_workspace(action, lambda: LecturerManagementDialog(lecturer_service=self._lecturer_service, parent=self))
            return
        if action == "Quản lý tài khoản":
            self._open_workspace(action, lambda: AccountManagementDialog(
                account_service=self._account_service,
                parent=self,
            ))
            return
        if action == "Sao lưu / Phục hồi":
            self._open_workspace(action, lambda: BackupRestoreDialog(backup_service=self._backup_service, parent=self))
            # Repository invalidation routes both successful and failed restore
            # attempts back to Login. Do not emit a second logout transition.
            return
        super()._handle_action(action)
