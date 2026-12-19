"""Regression checks for the approved desktop workspace and grade-filter safety."""

import os
import unittest
from datetime import date, datetime
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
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
from app.ui.monhoc_management import MonhocManagementDialog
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

    def test_catalog_pages_refresh_after_undo_with_new_inline_forms(self):
        lecturers, subjects = Mock(), Mock()
        lecturers.find_all_lecturers.return_value = [Lecturer("GV00000001", "Nguyễn", "An", True)]
        subjects.find_all.return_value = [Monhoc("PY", "Python", 3, 1)]
        cases = [
            (LopManagementDialog, self.lop, "find_all", "lop_table", "CNTT"),
            (MonhocManagementDialog, subjects, "find_all", "monhoc_table", "PY"),
            (LecturerManagementDialog, lecturers, "find_all_lecturers", "lecturer_table", "GV"),
        ]
        # Each page has a row in edit mode before a successful global undo.
        for page_type, service, method, table_name, keyword in cases:
            with self.subTest(page=page_type.__name__):
                loader = getattr(service, method)
                page = page_type(service)
                self.addCleanup(page.close)
                page.search_input.setText(keyword)
                page._start_edit(loader.return_value[0])
                loader.return_value = []
                page.refresh_after_undo()
                self.assertEqual(getattr(page, table_name).rowCount(), 0)
                self.assertEqual(page.search_input.text(), keyword)
                self.assertEqual(page.save_button.text(), "Thêm")

    def test_student_refresh_after_undo_preserves_filters_and_show_all(self):
        sv = Sinhvien("SV00000001", "Nguyễn", "An", "CNTT01", True, date(2004, 1, 1), "", "", "", False, None)
        self.sv.find_by_lop.return_value = [sv]
        self.sv.find_all.return_value = [sv]
        self.sv.next_masv.return_value = "SV00000002"
        page = SinhvienManagementDialog(self.sv, self.lop)
        self.addCleanup(page.close)
        page.lop_combo.setCurrentIndex(0)
        page._start_edit(sv)
        self.sv.find_by_lop.return_value = []
        page.refresh_after_undo()
        self.assertEqual(page.lop_combo.currentData(), "CNTT01")
        self.assertEqual(page.sv_table.rowCount(), 0)
        self.assertEqual(page.save_button.text(), "Thêm")
        page.search_button.click()
        self.assertEqual(page.sv_table.rowCount(), 1)
        self.sv.find_all.return_value = []
        page.refresh_after_undo()
        self.assertEqual(page.lop_combo.currentIndex(), -1)
        self.assertEqual(page.sv_table.rowCount(), 0)
        self.assertTrue(page._show_all_mode)

    def test_student_edit_preserves_photo_and_dirty_state_after_filter_change(self):
        sv = Sinhvien("SV00000001", "Nguyễn", "An", "CNTT01", True, date(2004, 1, 1), "", "", "", False, "photo.jpg")
        self.sv.find_by_lop.return_value = [sv]
        self.sv.next_masv.return_value = "SV00000002"
        page = SinhvienManagementDialog(self.sv, self.lop)
        self.addCleanup(page.close)
        page.lop_combo.setCurrentIndex(0)
        page._start_edit(sv)
        page.ten_input.setText("Bình")
        self.sv.find_by_lop.return_value = []
        page.search_input.setText("other")
        self.assertTrue(page._is_dirty())
        with patch.object(QMessageBox, "information"):
            page._save()
        self.assertEqual(self.sv.update.call_args.kwargs["hinh"], "photo.jpg")

    def test_student_manage_class_stays_in_dashboard_workspace(self):
        dashboard = AdminDashboard(ADMIN, lop_service=self.lop, sinhvien_service=self.sv)
        self.addCleanup(dashboard.close)
        dashboard._navigate("Quản lý sinh viên")
        dashboard.workspace.currentWidget().manage_lop_btn.click()
        self.assertIsInstance(dashboard.workspace.currentWidget(), LopManagementDialog)
        self.assertFalse(dashboard.workspace.currentWidget().isWindow())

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
        self.assertEqual(page.magv_input.text(), "GV00000013")
        self.assertEqual(page.save_button.text(), "Thêm")
        self.assertEqual(page.lecturer_table.currentRow(), -1)
        page.ho_input.setText("Lê")
        page.ten_input.setText("Lan")
        page.phai_combo.setCurrentIndex(0)
        with patch.object(QMessageBox, "information"):
            page._save()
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
        sv1 = Sinhvien("SV00000001", "Nguyễn", "An", "CNTT01", True, date(2004, 1, 1), "", "", "", False, None)
        sv2 = Sinhvien("SV00000002", "Trần", "Bình", "CNTT01", True, date(2004, 1, 1), "", "", "", False, None)
        self.sv.find_by_lop.return_value = [sv1, sv2]
        self.sv.next_masv.return_value = "SV00000003"
        dialog = SinhvienManagementDialog(self.sv, self.lop)
        self.addCleanup(dialog.close)
        # No class or row selected by default; ready to add SV00000003
        self.assertEqual(dialog.lop_combo.currentIndex(), -1)
        self.assertEqual(dialog.sv_table.currentRow(), -1)
        self.assertEqual(dialog.masv_input.text(), "SV00000003")
        self.assertEqual(dialog.save_button.text(), "Thêm")
        dialog.lop_combo.setCurrentIndex(0)
        # Trigger Edit from '...' action menu -> loads sv1 and switches button to 'Xác nhận'
        dialog._start_edit(sv1)
        self.assertEqual(dialog.masv_input.text(), "SV00000001")
        self.assertEqual(dialog.save_button.text(), "Xác nhận")
        dialog.ten_input.setText("An sửa")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            self.assertFalse(dialog.can_leave())
        # Clicking red Cancel resets back to Add mode
        dialog._undo()
        self.assertEqual(dialog.masv_input.text(), "SV00000003")
        self.assertEqual(dialog.save_button.text(), "Thêm")

    def test_student_search_button_shows_all_only_on_click(self):
        self.lop.find_all.return_value = [Lop("CNTT01", "CNTT 1"), Lop("QTKD01", "QTKD 1")]
        sv1 = Sinhvien("SV00000001", "Nguyễn", "An", "CNTT01", True, date(2004, 1, 1), "", "", "", False, None)
        sv2 = Sinhvien("SV00000002", "Trần", "Bình", "QTKD01", False, date(2004, 2, 2), "", "", "", False, None)
        self.sv.find_all.return_value = [sv1, sv2]
        self.sv.search_all.return_value = [sv1]
        self.sv.find_by_lop.return_value = [sv2]
        self.sv.next_masv.return_value = "SV00000003"

        dialog = SinhvienManagementDialog(self.sv, self.lop)
        self.addCleanup(dialog.close)
        # Initially empty
        self.assertEqual(dialog.sv_table.rowCount(), 0)
        self.sv.find_all.assert_not_called()

        # Typing keyword searches normally, not all
        dialog.search_input.setText("An")
        self.assertEqual(dialog.sv_table.rowCount(), 1)
        self.sv.search_all.assert_called_with("An")
        self.sv.find_all.assert_not_called()

        # Clicking magnifying glass shows all students across classes
        dialog.search_button.click()
        self.sv.find_all.assert_called_once()
        self.assertEqual(dialog.sv_table.rowCount(), 2)
        self.assertEqual(dialog.search_input.text(), "")
        self.assertEqual(dialog.lop_combo.currentIndex(), -1)

        # Selecting a class returns to normal class filtering
        dialog.lop_combo.setCurrentIndex(1)
        self.sv.find_by_lop.assert_called_with("QTKD01", keyword="")
        self.assertEqual(dialog.sv_table.rowCount(), 1)

    def test_student_date_input_auto_advance_and_padding(self):
        self.lop.find_all.return_value = [Lop("CNTT01", "CNTT 1")]
        self.sv.next_masv.return_value = "SV00000003"
        dialog = SinhvienManagementDialog(self.sv, self.lop)
        self.addCleanup(dialog.close)

        le = dialog.ngaysinh_input.line_edit
        le.setFocus()
        # Type 27 -> auto advances to month; type 1 + '/' -> pads to 01 and advances to year; type 2004
        QTest.keyClicks(le, "271/2004")
        self.assertEqual(dialog.ngaysinh_input.text(), "27/01/2004")
        self.assertEqual(dialog.ngaysinh_input.date_value(), date(2004, 1, 27))

        # Clear and test 1-digit month >= 2 (e.g. 5 -> 05 automatically)
        dialog.ngaysinh_input.clear()
        self.assertEqual(dialog.ngaysinh_input.text(), "")
        QTest.keyClicks(le, "2752004")
        self.assertEqual(dialog.ngaysinh_input.text(), "27/05/2004")
        self.assertEqual(dialog.ngaysinh_input.date_value(), date(2004, 5, 27))

    def test_admin_grading_shows_assignment_status_without_blocking_unassigned(self):
        self.diem.get_lops_for_grading.return_value = [Lop("CNTT01", "CNTT 1")]
        self.diem.get_monhocs_for_grading.return_value = [
            Monhoc("CSDL1", "Cơ sở dữ liệu", 3, 1),
            Monhoc("KTL01", "Kinh tế lượng", 3, 0),
        ]
        portal = Mock()
        portal.find_all_phancong.return_value = [
            {
                "magv": "GV00000003",
                "hoten_gv": "Lê Hoàng Minh",
                "malop": "CNTT01",
                "tenlop": "CNTT 1",
                "mamh": "CSDL1",
                "tenmh": "Cơ sở dữ liệu",
            }
        ]
        dialog = DiemManagementDialog(self.diem, portal_service=portal)
        self.addCleanup(dialog.close)

        self.assertEqual(dialog.monhoc_combo.count(), 2)
        self.assertIn("GV: Lê Hoàng Minh", dialog.monhoc_combo.itemText(0))
        self.assertIn("Chưa phân công GV", dialog.monhoc_combo.itemText(1))
        self.assertFalse(dialog.assignment_status_label.isHidden())
        self.assertIn("Lê Hoàng Minh (GV00000003)", dialog.assignment_status_label.text())

        dialog.monhoc_combo.setCurrentIndex(1)
        self.assertIn("chưa phân công giảng viên", dialog.assignment_status_label.text().lower())
        self.assertTrue(dialog.start_button.isEnabled())
