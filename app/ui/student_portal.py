"""Student self-service dialogs: Own Profile/Class/Subjects and Own Grades."""

from datetime import date, datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from app.services.role_portal_service import RolePortalService, RolePortalServiceError
from app.ui.styles import DIALOG_STYLE, page_layout, style_table, show_feedback


class StudentProfileDialog(QDialog):
    MH_HEADERS = ("Mã môn", "Tên môn học", "Số TC Lý thuyết", "Số TC Thực hành")

    def __init__(self, portal_service: RolePortalService | None = None, parent=None) -> None:
        super().__init__(parent)
        self._service = portal_service or RolePortalService()

        self.setWindowTitle("Hồ sơ bản thân, Lớp & Môn học")
        self.resize(720, 560)
        self.setStyleSheet(DIALOG_STYLE)

        layout = page_layout(self, "Hồ sơ & Lớp học", "Thông tin cá nhân và môn học của lớp hiện tại.")

        group = QGroupBox("Thông tin sinh viên & Lớp")
        form = QFormLayout(group)
        form.setContentsMargins(18, 16, 18, 16)
        form.setVerticalSpacing(7)
        try:
            profile = self._service.get_student_profile_and_class()
        except (RolePortalServiceError, PermissionError) as error:
            show_feedback(self, "critical", "Lỗi tải hồ sơ", str(error))
            profile = None

        if profile:
            ngaysinh_str = (
                profile["ngaysinh"].strftime("%d/%m/%Y")
                if isinstance(profile["ngaysinh"], (date, datetime))
                else "—"
            )
            ho_ten = " ".join(p for p in (profile["ho"], profile["ten"]) if p).strip()
            form.addRow("Mã sinh viên:", QLabel(profile["masv"]))
            form.addRow("Họ và tên:", QLabel(ho_ten))
            form.addRow("Lớp:", QLabel(f"{profile['malop']} — {profile['tenlop']}"))
            form.addRow("Phái:", QLabel(profile["phai"]))
            form.addRow("Ngày sinh:", QLabel(ngaysinh_str))
            form.addRow("Nơi sinh:", QLabel(profile["noisinh"] or "—"))
            form.addRow("Địa chỉ:", QLabel(profile["diachi"] or "—"))
            form.addRow("Trạng thái:", QLabel("Đã nghỉ học" if profile["nghihoc"] else "Đang học"))
        else:
            form.addRow(QLabel("Không tìm thấy thông tin sinh viên."))
        layout.addWidget(group)

        subjects_title = QLabel("Danh sách môn học")
        subjects_title.setProperty("section", True)
        layout.addWidget(subjects_title)
        self.mh_table = QTableWidget(0, len(self.MH_HEADERS))
        self.mh_table.setObjectName("svMonhocTable")
        self.mh_table.setHorizontalHeaderLabels(self.MH_HEADERS)
        self.mh_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.mh_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.mh_table.horizontalHeader().setStretchLastSection(True)
        style_table(self.mh_table, 1)
        layout.addWidget(self.mh_table)

        try:
            subjects = self._service.get_student_subjects()
        except (RolePortalServiceError, PermissionError):
            subjects = []

        self.mh_table.setRowCount(len(subjects))
        for r_idx, mh in enumerate(subjects):
            for c_idx, val in enumerate((mh["mamh"], mh["tenmh"], str(mh["sotclt"]), str(mh["sotcth"]))):
                cell = QTableWidgetItem(val)
                cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.mh_table.setItem(r_idx, c_idx, cell)
        self.mh_table.resizeColumnsToContents()

        buttons = QHBoxLayout()
        buttons.addStretch()
        close_btn = QPushButton("Đóng")
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)


class StudentGradesDialog(QDialog):
    HEADERS = ("Mã môn học", "Tên môn học", "Tín chỉ", "Lần thi", "Điểm")

    def __init__(self, portal_service: RolePortalService | None = None, parent=None) -> None:
        super().__init__(parent)
        self._service = portal_service or RolePortalService()

        self.setWindowTitle("Bảng điểm cá nhân")
        self.resize(680, 440)
        self.setStyleSheet(DIALOG_STYLE)

        layout = page_layout(self, "Bảng điểm cá nhân", "Kết quả điểm thi theo môn học và lần thi của bạn.")

        self.table = QTableWidget(0, len(self.HEADERS))
        self.table.setObjectName("svOwnGradesTable")
        self.table.setHorizontalHeaderLabels(self.HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        style_table(self.table, 1)
        layout.addWidget(self.table)

        try:
            grades = self._service.get_student_own_grades()
        except (RolePortalServiceError, PermissionError) as error:
            show_feedback(self, "warning", "Lỗi tải điểm", str(error))
            grades = []

        self.table.setRowCount(len(grades))
        for r_idx, g in enumerate(grades):
            diem_str = "Vắng" if g["diem"] is None else f"{g['diem']:g}"
            for c_idx, val in enumerate((g["mamh"], g["tenmh"], str(g["tinchi"]), str(g["lan"]), diem_str)):
                cell = QTableWidgetItem(val)
                cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
                if c_idx >= 2:
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(r_idx, c_idx, cell)
        self.table.resizeColumnsToContents()

        buttons = QHBoxLayout()
        buttons.addStretch()
        close_btn = QPushButton("Đóng")
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)

