"""Regression checks for the approved desktop workspace and grade-filter safety."""

import os
import unittest
from datetime import date, datetime
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QMessageBox

from app.models.diem import DiemSinhvienRow
from app.models.lecturer import Lecturer
from app.models.lop import Lop
from app.models.monhoc import Monhoc
from app.models.sinhvien import Sinhvien
from app.models.user import User
from app.services import undo_service
from app.ui.admin_dashboard import AdminDashboard
from app.ui.lecturer_dashboard import LecturerDashboard
from app.ui.account_management import AccountFormDialog, AccountManagementDialog
from app.ui.lop_management import LopManagementDialog
from app.ui.diem_management import DiemManagementDialog
from app.ui.login import LoginWindow
from app.ui.lecturer_management import LecturerFormDialog, LecturerManagementDialog
from app.ui.phancong_management import PhanCongManagementDialog
from app.ui.sinhvien_management import SinhvienManagementDialog
from app.utils import session

APP = QApplication.instance() or QApplication([])
ADMIN = User("GV00000001", "Admin", None, "GV00000001", True)


class AcademicUiTests(unittest.TestCase):
    def setUp(self):
        session.set_current_user(ADMIN)
        self.lop = Mock()
        self.lop.find_all.return_value = [Lop("CNTT01", "Công nghệ thông tin")]
        self.sv = Mock()
        self.sv.find_by_lop.return_value = []
        self.diem = Mock()
        self.diem.get_lops_for_grading.return_value = self.lop.find_all.return_value
        self.diem.get_monhocs_for_grading.return_value = [
            Monhoc("CSDL", "Cơ sở dữ liệu", 3, 1), Monhoc("PY", "Python", 3, 1)
        ]
        self.diem.get_grading_list.return_value = [DiemSinhvienRow("SV00000001", "Nguyễn", "An", 7.5)]

    def tearDown(self):
        session.clear_session()

    def test_class_management_is_a_page_and_back_returns_to_overview(self):
        dashboard = AdminDashboard(ADMIN, lop_service=self.lop)
        self.addCleanup(dashboard.close)
        with patch.object(LopManagementDialog, "exec", return_value=0):
            dashboard._navigate("Quản lý lớp")
        page = dashboard.workspace.currentWidget()
        self.assertIsInstance(page, LopManagementDialog)
        self.assertFalse(page.isWindow())
        self.assertEqual(dashboard.breadcrumb.text(), "Quản lý lớp")
        page.tenlop_input.setText("Tên lớp chưa lưu")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            page.reject()
        self.assertIs(dashboard.workspace.currentWidget(), page)
        self.assertEqual(page.tenlop_input.text(), "Tên lớp chưa lưu")
        page.undo_button.click()
        page.close_button.click()
        self.assertIs(dashboard.workspace.currentWidget(), dashboard.overview)

    def test_committed_undo_preserves_filters_and_respects_unsaved_changes(self):
        entries = [undo_service.UndoEntry(12, "Diem", "SAVE", [["SV00000001", "PY"]], datetime(2026, 12, 18, 9))]

        def restore(entry_id):
            self.assertEqual(entry_id, 12)
            entry = entries.pop()
            self.diem.get_grading_list.return_value = [DiemSinhvienRow("SV00000001", "Nguyễn", "An", 4.0)]
            session.events.undo_changed.emit()
            return entry

        with patch.object(undo_service, "history", side_effect=lambda: list(entries)), \
             patch.object(undo_service, "undo_latest", side_effect=restore) as undo:
            dashboard = AdminDashboard(ADMIN, lop_service=self.lop, diem_service=self.diem)
            self.addCleanup(dashboard.close)
            dashboard._navigate("Nhập điểm")
            page = dashboard.workspace.currentWidget()
            page.monhoc_combo.setCurrentIndex(1)
            page._start_grading()
            self.assertTrue(dashboard.undo_committed_button.isEnabled())
            self.assertEqual(dashboard.undo_history_button.text(), "Lịch sử (1)")
            page.diem_table.item(0, 2).setText("8")
            with patch.object(QMessageBox, "question", side_effect=[QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No]):
                dashboard.undo_committed_button.click()
            undo.assert_not_called()
            self.assertEqual(page.diem_table.item(0, 2).text(), "8")
            with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
                dashboard.undo_committed_button.click()
            undo.assert_called_once_with(12)
            self.assertIs(dashboard.workspace.currentWidget(), page)
            self.assertEqual(page.monhoc_combo.currentData(), "PY")
            self.assertEqual(float(page.diem_table.item(0, 2).text()), 4.0)
            self.assertFalse(dashboard.undo_committed_button.isEnabled())
            self.assertEqual(dashboard.undo_history_button.text(), "Lịch sử (0)")

    def test_lecturer_has_no_committed_undo_controls(self):
        lecturer = User("GV00000002", "GiangVien", None, "GV00000002", True)
        session.set_current_user(lecturer)
        dashboard = LecturerDashboard(lecturer)
        self.addCleanup(dashboard.close)
        self.assertFalse(hasattr(dashboard, "undo_committed_button"))

    def test_account_create_form_is_inline_and_cancel_preserves_list(self):
        service = Mock()
        service.find_all_accounts.return_value = []
        page = AccountManagementDialog(service)
        self.addCleanup(page.close)
        with patch.object(AccountFormDialog, "exec", return_value=0):
            page.add_button.click()
        form = page.findChild(AccountFormDialog)
        self.assertIsNotNone(form)
        self.assertFalse(form.isWindow())
        form.reject()
        self.assertEqual(page.account_table.rowCount(), 0)
        self.assertFalse(page.account_table.isHidden())

    def test_new_lecturer_prefills_next_code_in_inline_form(self):
        service = Mock()
        service.find_all_lecturers.return_value = [
            Lecturer("GV00000004", "Nguyễn", "An", True),
            Lecturer("GV00000012", "Trần", "Bình", False),
        ]
        page = LecturerManagementDialog(service)
        self.addCleanup(page.close)
        with patch.object(LecturerFormDialog, "exec", return_value=0):
            page.add_button.click()
        form = page.findChild(LecturerFormDialog)
        self.assertEqual(form.magv_input.text(), "GV00000013")
        self.assertFalse(form.isWindow())
        form.ho_input.setText("Lê")
        form.ten_input.setText("Lan")
        form._save()
        service.create_lecturer.assert_called_once_with(magv="GV00000013", ho="Lê", ten="Lan", phai=True)

    def test_assignment_page_filters_assigns_and_reassigns_without_popup(self):
        portal = Mock()
        lecturers = Mock()
        lecturers.find_all_lecturers.return_value = [
            Lecturer("GV00000004", "Nguyễn", "An", True),
            Lecturer("GV00000005", "Trần", "Bình", False),
        ]
        course = {"malop": "CNTT01", "tenlop": "Công nghệ thông tin", "mamh": "PY", "tenmh": "Python"}
        assigned = dict(course, magv="GV00000004", hoten_gv="Nguyễn An", mamh="CSDL", tenmh="Cơ sở dữ liệu")
        portal.find_unassigned_phancong.return_value = [course]
        portal.find_all_phancong.return_value = [assigned]
        subjects = Mock()
        subjects.find_all.return_value = []
        dashboard = AdminDashboard(ADMIN, lop_service=self.lop, monhoc_service=subjects)
        self.addCleanup(dashboard.close)
        with patch("app.ui.phancong_management.RolePortalService", return_value=portal), patch.object(
            dashboard, "_lecturer_service", lecturers
        ):
            dashboard._handle_action("Phân công giảng dạy")
        page = dashboard.workspace.currentWidget()
        self.assertIsInstance(page, PhanCongManagementDialog)
        self.assertFalse(page.isWindow())
        self.assertIsNotNone(page.findChild(type(page.table), "unassignedPhanCongTable"))
        page.filter_lop_combo.setCurrentIndex(1)
        portal.find_all_phancong.assert_called_with(malop="CNTT01")
        portal.find_unassigned_phancong.assert_called_with(malop="CNTT01")
        page.unassigned_table.selectRow(0)
        page.assign_gv_combo.setCurrentIndex(1)
        with patch.object(QMessageBox, "information") as popup:
            page.add_button.click()
            portal.add_phancong.assert_called_once_with("GV00000005", "CNTT01", "PY")
            page.tabs.setCurrentIndex(1)
            page.table.selectRow(0)
            self.assertEqual(page.edit_gv_combo.currentData(), "GV00000004")
            page.edit_gv_combo.setCurrentIndex(1)
            page.edit_button.click()
            portal.update_phancong.assert_called_once_with("GV00000004", "GV00000005", "CNTT01", "CSDL")
            popup.assert_not_called()
        self.assertFalse(page.delete_button.isEnabled())
        page.table.selectRow(0)
        page.filter_lop_combo.setCurrentIndex(0)
        self.assertFalse(page.delete_button.isEnabled())
        page._delete_selected()
        portal.delete_phancong.assert_not_called()

    def test_password_success_is_visible_in_workspace_without_popup(self):
        dashboard = AdminDashboard(ADMIN, lop_service=self.lop)
        self.addCleanup(dashboard.close)
        with patch("app.ui.change_password.ChangePasswordService") as service:
            dashboard._navigate("Đổi mật khẩu")
            page = dashboard.workspace.currentWidget()
            page.current_password_input.setText("old")
            page.new_password_input.setText("new")
            page.confirm_password_input.setText("new")
            with patch.object(QMessageBox, "information") as info:
                page._change_password()
            info.assert_not_called()
            service.return_value.change_password.assert_called_once_with("old", "new", "new")
        self.assertIs(dashboard.workspace.currentWidget(), page)
        self.assertIn("thành công", page.findChild(QLabel, "pageFeedback").text())
        self.assertEqual(page.new_password_input.text(), "")

    def test_dashboard_opens_student_and_grading_inside_workspace(self):
        dashboard = AdminDashboard(ADMIN, lop_service=self.lop, sinhvien_service=self.sv, diem_service=self.diem)
        self.addCleanup(dashboard.close)
        with patch.object(SinhvienManagementDialog, "exec", return_value=0):
            dashboard._handle_action("Quản lý sinh viên")
        self.assertIsInstance(dashboard.workspace.currentWidget(), SinhvienManagementDialog)
        dashboard._handle_action("Nhập điểm")
        self.assertIsInstance(dashboard.workspace.currentWidget(), DiemManagementDialog)
        dashboard.workspace.currentWidget().close_button.click()
        self.assertIs(dashboard.workspace.currentWidget(), dashboard.overview)

    def test_grade_filter_changes_prevent_stale_save_and_delete(self):
        dialog = DiemManagementDialog(self.diem)
        self.addCleanup(dialog.close)
        dialog._start_grading()
        dialog.monhoc_combo.setCurrentIndex(1)
        self.assertFalse(dialog.save_button.isEnabled())
        self.assertFalse(dialog.delete_button.isEnabled())
        dialog._save_grades()
        dialog._delete_selected_grade()
        self.diem.save_grades.assert_not_called()
        self.diem.delete_grade.assert_not_called()
        dialog._start_grading()
        self.assertTrue(dialog.save_button.isEnabled())
        with patch.object(QMessageBox, "information"):
            dialog._save_grades()
        self.diem.save_grades.assert_called_once_with("PY", 1, [("SV00000001", "7.5")])

    def test_invalid_grade_stays_visible_and_cannot_be_saved(self):
        dialog = DiemManagementDialog(self.diem)
        self.addCleanup(dialog.close)
        dialog._start_grading()
        dialog.diem_table.item(0, 2).setText("11")
        self.assertFalse(dialog.save_button.isEnabled())
        dialog._save_grades()
        self.diem.save_grades.assert_not_called()
        self.assertEqual(dialog.diem_table.item(0, 2).text(), "11")
        dialog.diem_table.item(0, 2).setText("8,5")
        self.assertTrue(dialog.save_button.isEnabled())

    def test_login_reveal_resets_after_authentication_attempt(self):
        service = Mock()
        service.login.return_value = ADMIN
        window = LoginWindow(service)
        self.addCleanup(window.close)
        window.password_input.setText("demo")
        window.show_password_button.click()
        self.assertEqual(window.password_input.echoMode(), QLineEdit.EchoMode.Normal)
        window._login()
        self.assertEqual(window.password_input.echoMode(), QLineEdit.EchoMode.Password)
        self.assertEqual(window.password_input.text(), "")

    def test_overview_counts_are_from_existing_services(self):
        self.sv.find_by_lop.return_value = [
            Sinhvien("SV00000001", "Nguyễn", "An", "CNTT01", True, date(2004, 1, 1), "", "", "", False, None),
            Sinhvien("SV00000002", "Trần", "Bình", "CNTT01", True, date(2004, 1, 1), "", "", "", True, None),
        ]
        lecturers, subjects = Mock(), Mock()
        lecturers.find_all_lecturers.return_value = [object()]
        subjects.find_all.return_value = [Monhoc("CSDL", "Cơ sở dữ liệu", 3, 1)]
        dashboard = AdminDashboard(ADMIN, lop_service=self.lop, sinhvien_service=self.sv,
                                   lecturer_service=lecturers, monhoc_service=subjects)
        self.addCleanup(dashboard.close)
        dashboard._refresh_overview()
        self.assertEqual(dashboard._metrics["Sinh viên"].text(), "2")
        self.assertEqual(dashboard._metrics["Lớp học"].text(), "1")
        self.assertEqual(dashboard._overview_table.item(0, 2).text(), "2")

    def test_student_selection_does_not_discard_unsaved_edit_without_confirmation(self):
        self.sv.find_by_lop.return_value = [
            Sinhvien("SV00000001", "Nguyễn", "An", "CNTT01", True, date(2004, 1, 1), "", "", "", False, None),
            Sinhvien("SV00000002", "Trần", "Bình", "CNTT01", True, date(2004, 1, 1), "", "", "", False, None),
        ]
        dialog = SinhvienManagementDialog(self.sv, self.lop)
        self.addCleanup(dialog.close)
        dialog.ten_input.setText("An sửa")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            dialog.sv_table.selectRow(1)
        self.assertEqual(dialog.masv_input.text(), "SV00000001")
        self.assertEqual(dialog.ten_input.text(), "An sửa")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            dialog.sv_table.selectRow(1)
        self.assertEqual(dialog.masv_input.text(), "SV00000002")
