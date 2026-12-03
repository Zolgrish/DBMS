import unittest
from decimal import Decimal
from app.services.reporting_service import weighted_average, classification, render_report, Report
from app.services.reporting_service import ReportingService
from app.models.user import User
from app.utils import session
from unittest.mock import Mock


class ReportingTests(unittest.TestCase):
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
