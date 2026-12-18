"""Report selection, HTML preview and Qt native print/PDF support."""
from PySide6.QtCore import QDate
from PySide6.QtGui import QPageLayout, QPageSize, QTextDocument
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PySide6.QtWidgets import (QComboBox, QDateEdit, QDialog, QGridLayout, QHBoxLayout,
    QLabel, QPushButton, QTextBrowser, QFileDialog)
from app.services.reporting_service import (
    ReportingService,
    ReportingError,
    TITLES,
    export_report_xlsx,
    render_report,
)
from app.ui.styles import DIALOG_STYLE, page_layout, panel, show_feedback


REPORTING_STYLE = DIALOG_STYLE


class ReportingDialog(QDialog):
    def __init__(self, service=None, parent=None):
        super().__init__(parent)
        self.service = service or ReportingService()
        self.report = None
        self.setWindowTitle('Báo cáo / In ấn')
        self.resize(1000, 740)
        self.setStyleSheet(REPORTING_STYLE)
        layout = page_layout(self, "Báo cáo / In ấn", "Chọn loại báo cáo và tham số để xem trước, in hoặc xuất file.")
        filters = panel()
        form = QGridLayout(filters)
        form.setContentsMargins(16, 12, 16, 12)
        self.kind, self.classes, self.subjects, self.students, self.attempt = [QComboBox() for _ in range(5)]
        for kind, title in TITLES.items():
            self.kind.addItem(title, kind)
        self.attempt.addItem('Lần 1', 1)
        self.attempt.addItem('Lần 2', 2)
        self.exam_date = QDateEdit(QDate.currentDate())
        self.exam_date.setCalendarPopup(True)
        self.exam_date.setDisplayFormat('dd/MM/yyyy')
        for index, (name, control) in enumerate([('Loại báo cáo',self.kind),('Lớp',self.classes),('Môn học',self.subjects),
                              ('Lần thi',self.attempt),('Sinh viên',self.students),('Ngày thi',self.exam_date)]):
            control.setAccessibleName(name)
            row, col = divmod(index, 3)
            form.addWidget(QLabel(name), row * 2, col)
            form.addWidget(control, row * 2 + 1, col)
            form.setColumnStretch(col, 1)
        layout.addWidget(filters)
        buttons = QHBoxLayout()
        self.generate = QPushButton('Tạo báo cáo')
        self.generate.setProperty("variant", "primary")
        self.print_button = QPushButton('Xem trước / In')
        self.pdf_button = QPushButton('Xuất PDF')
        self.excel_button = QPushButton('Xuất Excel')
        self.excel_button.setObjectName('exportExcelButton')
        close = QPushButton('Đóng')
        for button in (self.generate,self.print_button,self.pdf_button,self.excel_button):
            buttons.addWidget(button)
        buttons.addStretch()
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.preview = QTextBrowser()
        self.preview.setAccessibleName('Nội dung báo cáo')
        self.preview.setOpenExternalLinks(False)
        layout.addWidget(self.preview, 1)
        self.generate.clicked.connect(self.build)
        self.print_button.clicked.connect(self.print_preview)
        self.pdf_button.clicked.connect(self.export_pdf)
        self.excel_button.clicked.connect(self.export_excel)
        close.clicked.connect(self.accept)
        self.kind.currentIndexChanged.connect(self.changed)
        self.classes.currentIndexChanged.connect(self.class_changed)
        for control in (self.subjects,self.students,self.attempt):
            control.currentIndexChanged.connect(self.invalidate)
        self.exam_date.dateChanged.connect(self.invalidate)
        try:
            self.options = self.service.options()
        except (ReportingError, PermissionError) as error:
            self.options = [[],[],[]]
            show_feedback(self, "warning",'Không tải được báo cáo',str(error))
        for code, name in self.options[0]:
            self.classes.addItem(f'{str(code).strip()} — {name}', str(code).strip())
        self.class_changed()

    def invalidate(self, *_):
        self.report = None
        self.print_button.setEnabled(False)
        self.pdf_button.setEnabled(False)
        self.excel_button.setEnabled(False)
        self.preview.setPlainText('Chọn tham số rồi nhấn Tạo báo cáo.')

    def class_changed(self, *_):
        self.subjects.clear()
        self.students.clear()
        code = self.classes.currentData()
        if hasattr(self, 'options'):
            for cl, mh, name in self.options[1]:
                if str(cl).strip() == code:
                    self.subjects.addItem(f'{str(mh).strip()} — {name}', str(mh).strip())
            for cl, sv, name in self.options[2]:
                if str(cl).strip() == code:
                    self.students.addItem(f'{str(sv).strip()} — {name}', str(sv).strip())
        self.changed()

    def changed(self, *_):
        kind = self.kind.currentData()
        self.subjects.setEnabled(kind in ('exam','subject'))
        self.attempt.setEnabled(kind in ('exam','subject'))
        self.exam_date.setEnabled(kind=='exam')
        self.students.setEnabled(kind=='transcript')
        self.generate.setEnabled(bool(self.classes.currentData()))
        self.invalidate()

    @staticmethod
    def selected_name(control):
        text = control.currentText()
        code = control.currentData()
        prefix = f'{code} — ' if code else ''
        return text[len(prefix):] if prefix and text.startswith(prefix) else text

    def build(self):
        self.invalidate()
        try:
            report = self.service.build(self.kind.currentData(), self.classes.currentData(), self.subjects.currentData(),
                self.attempt.currentData(), self.students.currentData(), self.exam_date.date().toPython(),
                self.selected_name(self.classes),self.selected_name(self.subjects))
        except (ReportingError, PermissionError) as error:
            show_feedback(self, "warning",'Không tạo được báo cáo',str(error))
            return
        self.report = report
        self.preview.setHtml(render_report(report))
        self.print_button.setEnabled(True)
        self.pdf_button.setEnabled(True)
        self.excel_button.setEnabled(True)

    def printer(self):
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        printer.setPageOrientation(QPageLayout.Orientation.Landscape if self.report.landscape else QPageLayout.Orientation.Portrait)
        return printer

    def print_document(self, printer):
        document = QTextDocument()
        document.setHtml(render_report(self.report))
        document.print_(printer)
        if printer.printerState() == QPrinter.PrinterState.Error:
            show_feedback(self, "warning",'Không in được báo cáo','Kiểm tra máy in hoặc quyền ghi file PDF rồi thử lại.')

    def print_preview(self):
        if self.report is None:
            return
        # Qt keeps a borrowed pointer; retain Python ownership through exec().
        printer = self.printer()
        dialog = QPrintPreviewDialog(printer, self)
        dialog.paintRequested.connect(self.print_document)
        dialog.exec()

    def export_pdf(self):
        if self.report is None:
            return
        path, _ = QFileDialog.getSaveFileName(self,'Xuất báo cáo PDF','','PDF (*.pdf)')
        if path:
            if not path.lower().endswith('.pdf'):
                path += '.pdf'
            printer = self.printer()
            printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            printer.setOutputFileName(path)
            self.print_document(printer)

    def export_excel(self):
        if self.report is None:
            return
        path, _ = QFileDialog.getSaveFileName(self,'Xuất báo cáo Excel','','Excel Workbook (*.xlsx)')
        if not path:
            return
        if not path.lower().endswith('.xlsx'):
            path += '.xlsx'
        try:
            export_report_xlsx(self.report, path)
        except (OSError, ValueError) as error:
            show_feedback(
                self, "warning",
                'Không xuất được Excel',
                f'Không thể ghi file Excel. Kiểm tra đường dẫn/quyền ghi rồi thử lại.\n\n{error}',
            )
            return
        show_feedback(self, "information", 'Xuất Excel thành công', f'Đã lưu báo cáo Excel tại:\n{path}')
