import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from decimal import Decimal
from app.services import reporting_service
from app.services.reporting_service import weighted_average, classification, render_report, Report
from app.services.reporting_service import ReportingService
from app.models.user import User
from app.utils import session
from unittest.mock import Mock


class ReportingTests(unittest.TestCase):
    def test_excel_export_preserves_report_payload_and_formula_text_as_literal(self):
        self.assertTrue(
            hasattr(reporting_service, 'export_report_xlsx'),
            'reporting_service.export_report_xlsx is required',
        )
        from openpyxl import load_workbook

        report = Report(
            'Danh sách sinh viên',
            ['STT', 'Mã SV', 'Họ tên'],
            [[1, 'SV00000001', '=HYPERLINK("https://example.invalid","name")']],
            footer='Tổng số sinh viên: 1',
            subtitle='Lớp: CNTT01 | Ngày in: 04/12/2026',
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'students.xlsx'
            reporting_service.export_report_xlsx(report, str(path))
            workbook = load_workbook(path, data_only=False)
            sheet = workbook.active

            self.assertEqual(sheet['A1'].value, report.title)
            self.assertEqual(sheet['A2'].value, report.subtitle)
            self.assertEqual([sheet.cell(4, col).value for col in range(1, 4)], report.headers)
            self.assertEqual(sheet['A5'].value, 1)
            self.assertEqual(sheet['B5'].value, 'SV00000001')
            self.assertEqual(sheet['C5'].value, "'=HYPERLINK(\"https://example.invalid\",\"name\")")
            self.assertEqual(sheet['A7'].value, report.footer)
            self.assertEqual(sheet.freeze_panes, 'A5')
            self.assertEqual(sheet.auto_filter.ref, 'A4:C5')

    def test_excel_export_removes_invalid_xml_control_characters(self):
        self.assertTrue(hasattr(reporting_service, 'export_report_xlsx'))
        from openpyxl import load_workbook

        report = Report('Test', ['Ghi chú'], [['Hợp lệ\x00vẫn đọc được']])
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'control-char.xlsx'
            reporting_service.export_report_xlsx(report, str(path))
            sheet = load_workbook(path).active
            self.assertEqual(sheet['A5'].value, 'Hợp lệvẫn đọc được')

    def test_credit_weighted_average_excludes_missing_and_zero_credits(self):
        self.assertEqual(weighted_average([(8, 3), (6, 2), (None, 4), (10, 0)]), Decimal('7.2'))
        self.assertIsNone(weighted_average([(None, 3), (8, 0)]))

    def test_classification_uses_unrounded_average(self):
        self.assertEqual(classification(Decimal('6.999')), 'Trung bình')
        for score, label in [(0,'Yếu'),(5,'Trung bình'),(7,'Khá'),(8,'Giỏi'),(9,'Xuất sắc'),(10,'Xuất sắc')]:
            self.assertEqual(classification(Decimal(score)), label)

    def test_html_escapes_all_user_content(self):
        html = render_report(Report('<title>', ['<head>'], [['<script>']], '<footer>'))
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)
        self.assertIn('&lt;title&gt;', html)

    def test_summary_preserves_students_when_no_subjects_exist(self):
        session.set_current_user(User('GV00000001','Admin',None,'GV00000001',True))
        try:
            repo=Mock(); repo.fetch.return_value=[[('SV00000001','Test',None,None,None,None)]]
            report=ReportingService(repo).build('summary','CNTT01')
            self.assertEqual(report.headers,['STT','Mã SV','Họ tên'])
            self.assertEqual(report.rows,[[1,'SV00000001','Test']])
        finally: session.clear_session()

    def test_wide_summary_repeats_identity_in_print_bands(self):
        html=render_report(Report('Summary',['STT','ID','Name']+[str(i) for i in range(12)],[[1,'S','Name']+list(range(12))],landscape=True))
        self.assertEqual(html.count('<table>'),3)
        self.assertEqual(html.count('<th>ID</th>'),3)

    def test_ungraded_transcript_keeps_student_name(self):
        session.set_current_user(User('GV00000001','Admin',None,'GV00000001',True))
        try:
            repo=Mock()
            repo.fetch.side_effect=[[[]],[[],[],[('CNTT01','SV00000001','Nguyễn An')]]]
            report=ReportingService(repo).build('transcript','CNTT01',masv='SV00000001')
            self.assertIn('Nguyễn An',report.subtitle)
            self.assertIn('Chưa có ĐTB',report.footer)
        finally: session.clear_session()

    def test_exam_report_leaves_exam_sheet_columns_blank(self):
        session.set_current_user(User('GV00000001','Admin',None,'GV00000001',True))
        self.addCleanup(session.clear_session)
        repo = Mock()
        repo.fetch.return_value = [[('SV00000001', 'Nguyễn An', 8, 1)]]
        report = ReportingService(repo).build('exam', 'CNTT01', mamh='CSDL')
        self.assertEqual(report.headers, ['STT', 'Mã SV', 'Họ tên', 'Số tờ', 'Điểm', 'Chữ ký'])
        self.assertEqual(report.rows, [[1, 'SV00000001', 'Nguyễn An', '', '', '']])

    def test_subject_and_transcript_distinguish_missing_grades(self):
        session.set_current_user(User('GV00000001','Admin',None,'GV00000001',True))
        self.addCleanup(session.clear_session)
        repo = Mock()
        repo.fetch.side_effect = [
            [[('SV00000001', 'Nguyễn An', None, 1), ('SV00000002', 'Trần Bình', None, 0)]],
            [[('SV00000001', 'Nguyễn An', 'CSDL', 'Cơ sở dữ liệu', 3, None),
              ('SV00000001', 'Nguyễn An', 'PY', 'Python', 2, 8)]],
        ]
        service = ReportingService(repo)
        subject = service.build('subject', 'CNTT01', mamh='CSDL')
        self.assertEqual([row[-1] for row in subject.rows], ['Vắng', 'Chưa nhập'])
        transcript = service.build('transcript', 'CNTT01', masv='SV00000001')
        self.assertEqual(transcript.headers[-1], 'Ghi chú')
        self.assertEqual(transcript.rows[0][-2:], ['Vắng', 'Vắng thi'])
        self.assertEqual(transcript.rows[1][-2:], ['8', ''])
        self.assertIn('ĐTB: 8.00', transcript.footer)


class ReportingUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])

    def test_filter_change_invalidates_print_and_pdf(self):
        from app.ui.reporting import ReportingDialog
        service=Mock()
        service.options.return_value=[[('C1','Class')],[('C1','M1','Subject')],[('C1','SV00000001','Student')]]
        service.build.return_value=Report('Test',['ID'],[['SV00000001']])
        dialog=ReportingDialog(service)
        try:
            self.assertFalse(dialog.print_button.isEnabled())
            dialog.build()
            self.assertTrue(dialog.print_button.isEnabled())
            self.assertTrue(dialog.pdf_button.isEnabled())
            dialog.kind.setCurrentIndex(1)
            self.assertTrue(dialog.exam_date.isEnabled())
            self.assertFalse(dialog.print_button.isEnabled())
            self.assertFalse(dialog.pdf_button.isEnabled())
        finally: dialog.close()

    def test_unused_report_parameters_are_visually_disabled(self):
        from app.ui.reporting import ReportingDialog
        service=Mock()
        service.options.return_value=[[('C1','Class')],[('C1','M1','Subject')],[('C1','SV00000001','Student')]]
        dialog=ReportingDialog(service)
        try:
            self.assertFalse(dialog.subjects.isEnabled())
            self.assertFalse(dialog.attempt.isEnabled())
            self.assertFalse(dialog.students.isEnabled())
            self.assertFalse(dialog.exam_date.isEnabled())
            self.assertIn('QComboBox:disabled', dialog.styleSheet())
            self.assertIn('QDateEdit:disabled', dialog.styleSheet())

            dialog.kind.setCurrentIndex(1)  # Danh sách thi hết môn
            self.assertTrue(dialog.subjects.isEnabled())
            self.assertTrue(dialog.attempt.isEnabled())
            self.assertTrue(dialog.exam_date.isEnabled())
            self.assertFalse(dialog.students.isEnabled())
        finally:
            dialog.close()

    def test_excel_button_follows_report_lifecycle(self):
        from app.ui.reporting import ReportingDialog
        service=Mock()
        service.options.return_value=[[('C1','Class')],[('C1','M1','Subject')],[('C1','SV00000001','Student')]]
        service.build.return_value=Report('Test',['ID'],[['SV00000001']])
        dialog=ReportingDialog(service)
        try:
            self.assertTrue(hasattr(dialog, 'excel_button'), 'ReportingDialog.excel_button is required')
            self.assertFalse(dialog.excel_button.isEnabled())
            dialog.build()
            self.assertTrue(dialog.excel_button.isEnabled())
            dialog.kind.setCurrentIndex(1)
            self.assertFalse(dialog.excel_button.isEnabled())
        finally:
            dialog.close()

    def test_build_uses_names_without_repeating_codes_in_subtitle(self):
        from app.ui.reporting import ReportingDialog

        class Repository:
            def fetch(self, kind, *args):
                if kind == 'options':
                    return [[('C1','Class')],[('C1','M1','Subject')],[('C1','SV00000001','Student')]]
                if kind == 'subject':
                    return [[('SV00000001','Student',8,1)]]
                raise AssertionError(f'Unexpected report kind: {kind}')

        session.set_current_user(User('GV00000001','Admin',None,'GV00000001',True))
        dialog=ReportingDialog(ReportingService(Repository()))
        try:
            dialog.kind.setCurrentIndex(2)
            dialog.build()
            self.assertIn('Lớp: C1 — Class',dialog.report.subtitle)
            self.assertIn('Môn: M1 — Subject',dialog.report.subtitle)
            self.assertNotIn('C1 — C1 — Class',dialog.report.subtitle)
            self.assertNotIn('M1 — M1 — Subject',dialog.report.subtitle)
        finally:
            dialog.close()
            session.clear_session()

    def test_print_preview_keeps_printer_alive_until_dialog_returns(self):
        import weakref
        from unittest.mock import patch
        from app.ui.reporting import ReportingDialog
        service=Mock(); service.options.return_value=[[],[],[]]
        dialog=ReportingDialog(service)
        dialog.report=Report('Test',['ID'],[['S1']])
        references=[]
        class Preview:
            def __init__(self, printer, parent):
                references.append(weakref.ref(printer))
                self.paintRequested=Mock()
            def exec(self):
                if references[0]() is None:
                    raise AssertionError('Printer destroyed while preview still uses it')
        try:
            with patch('app.ui.reporting.QPrintPreviewDialog',Preview):
                dialog.print_preview()
        finally: dialog.close()


if __name__ == '__main__':
    unittest.main()
