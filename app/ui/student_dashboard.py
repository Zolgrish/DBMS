"""Student dashboard with access limited to own profile, class, subjects, scores, and password."""

from app.models.user import User
from app.services.role_portal_service import RolePortalService
from app.ui.dashboard_common import DashboardWindow
from app.ui.student_portal import StudentGradesDialog, StudentProfileDialog


class StudentDashboard(DashboardWindow):
    def __init__(
        self,
        user: User,
        portal_service: RolePortalService | None = None,
    ) -> None:
        super().__init__(
            user,
            "Bảng điều khiển sinh viên",
            ("Hồ sơ & Lớp học", "Bảng điểm cá nhân", "Đổi mật khẩu"),
        )
        self._portal_service = portal_service or RolePortalService()

    def _handle_action(self, action: str) -> None:
        if action == "Hồ sơ & Lớp học":
            dialog = StudentProfileDialog(portal_service=self._portal_service, parent=self)
            try:
                dialog.exec()
            finally:
                dialog.deleteLater()
            return
        if action == "Bảng điểm cá nhân":
            dialog = StudentGradesDialog(portal_service=self._portal_service, parent=self)
            try:
                dialog.exec()
            finally:
                dialog.deleteLater()
            return
        super()._handle_action(action)
