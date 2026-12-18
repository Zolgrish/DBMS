"""Five report layouts, weighted calculations and escaped printable HTML."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from html import escape
import pyodbc
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from app.repositories.reporting_repository import ReportingRepository
from app.utils import session

TITLES = {'students':'Danh sách sinh viên', 'exam':'Danh sách thi hết môn', 'subject':'Bảng điểm môn học',
          'transcript':'Phiếu điểm sinh viên', 'summary':'Bảng điểm tổng kết lớp'}


@dataclass
class Report:
    title: str
    headers: list
    rows: list
    footer: str = ''
    subtitle: str = ''
    landscape: bool = False


def _excel_safe_value(value):
    """Keep user-controlled text literal when Excel opens the workbook."""
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub('', value)
        if value.startswith(('=', '+', '-', '@')):
            return "'" + value
    return value


def export_report_xlsx(report: Report, path: str) -> None:
    """Export the already-authorized Report payload to a formatted XLSX workbook."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Báo cáo'
    sheet.sheet_view.showGridLines = False

    column_count = max(1, len(report.headers))
    last_column = get_column_letter(column_count)

    sheet['A1'] = _excel_safe_value(report.title)
    sheet['A1'].font = Font(size=16, bold=True)
    sheet['A1'].alignment = Alignment(vertical='center')
    if column_count > 1:
        sheet.merge_cells(f'A1:{last_column}1')

    sheet['A2'] = _excel_safe_value(report.subtitle)
    sheet['A2'].alignment = Alignment(wrap_text=True, vertical='top')
    if column_count > 1:
        sheet.merge_cells(f'A2:{last_column}2')

    header_row = 4
    data_start_row = 5
    header_fill = PatternFill(fill_type='solid', fgColor='DCE6F1')
    thin = Side(style='thin', color='AAB7C4')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for column, header in enumerate(report.headers, 1):
        cell = sheet.cell(header_row, column, _excel_safe_value(header))
        cell.font = Font(bold=True)
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    for row_index, row in enumerate(report.rows, data_start_row):
        for column, value in enumerate(row, 1):
            cell = sheet.cell(row_index, column, _excel_safe_value(value))
            cell.border = border
            cell.alignment = Alignment(vertical='top', wrap_text=True)

    footer_row = data_start_row + len(report.rows) + 1
    if report.footer:
        sheet.cell(footer_row, 1, _excel_safe_value(report.footer))
        sheet.cell(footer_row, 1).font = Font(italic=True)
        sheet.cell(footer_row, 1).alignment = Alignment(wrap_text=True)
        if column_count > 1:
            sheet.merge_cells(start_row=footer_row, start_column=1, end_row=footer_row, end_column=column_count)

    filter_end_row = max(header_row, data_start_row + len(report.rows) - 1)
    if report.headers:
        sheet.auto_filter.ref = f'A{header_row}:{last_column}{filter_end_row}'
    sheet.freeze_panes = f'A{data_start_row}'

    for column in range(1, column_count + 1):
        values = [report.headers[column - 1] if column <= len(report.headers) else '']
        values.extend(row[column - 1] for row in report.rows if column <= len(row))
        width = max((len(str(value)) for value in values if value is not None), default=0) + 2
        sheet.column_dimensions[get_column_letter(column)].width = min(max(width, 10), 40)

    sheet.page_setup.orientation = 'landscape' if report.landscape else 'portrait'
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.print_title_rows = f'{header_row}:{header_row}'

    workbook.save(path)


def weighted_average(items):
    valid = [(Decimal(str(score)), Decimal(str(credits))) for score, credits in items if score is not None and credits > 0]
    total = sum((c for _, c in valid), Decimal(0))
    return sum((s*c for s,c in valid), Decimal(0))/total if total else None


def classification(value):
    if value is None:
        return 'Chưa có ĐTB'
    for limit, label in [(5,'Yếu'),(7,'Trung bình'),(8,'Khá'),(9,'Giỏi')]:
        if value < limit:
            return label
    return 'Xuất sắc'


def render_report(report):
    e = lambda x: escape(str(x) if x is not None else '—')
    bands = [list(range(len(report.headers)))]
    if report.landscape and len(report.headers) > 8:
        bands = [list(range(3))+list(range(start,min(start+5,len(report.headers)))) for start in range(3,len(report.headers),5)]
    tables = []
    for indexes in bands:
        head = ''.join('<th>'+e(report.headers[i])+'</th>' for i in indexes)
        rows = ''.join('<tr>'+''.join('<td>'+e(row[i])+'</td>' for i in indexes)+'</tr>' for row in report.rows)
        if not rows:
            rows = '<tr><td colspan="'+str(len(indexes))+'">Không có dữ liệu phù hợp.</td></tr>'
        tables.append('<table><thead><tr>'+head+'</tr></thead><tbody>'+rows+'</tbody></table>')
    return ('<html><head><meta charset="utf-8"><style>body{font-family:Arial;font-size:10pt;color:#18283d;} '
            'h1{font-size:18pt;} table{border-collapse:collapse;width:100%;} th,td{border:1px solid #9baec0;padding:5px;} '
            'th{background:#e4edf7;} p{line-height:1.4;}</style></head><body><h1>'+e(report.title)+'</h1><p>'
            +e(report.subtitle)+'</p>'+'<p style="page-break-before:always">Tiếp theo</p>'.join(tables)+'<p>'+e(report.footer)+'</p></body></html>')


class ReportingError(Exception):
    pass


class ReportingService:
    def __init__(self, repository=None):
        self.repository = repository or ReportingRepository()

    def _fetch(self, *args):
        if not session.current_user or session.current_user.get('role') not in ('Admin','GiangVien'):
            raise PermissionError('Chỉ Admin hoặc Giảng viên được sử dụng báo cáo.')
        try:
            return self.repository.fetch(*args)
        except session.SessionRequiredError:
            raise ReportingError('Phiên đã hết hiệu lực. Vui lòng đăng nhập lại.') from None
        except pyodbc.Error as err:
            text = str(err)
            if '57003' in text:
                raise ReportingError('Lớp hoặc môn nằm ngoài phân công giảng dạy.') from None
            if '57004' in text:
                raise ReportingError('Chưa nhập điểm lần 1 cho lớp và môn này.') from None
            raise ReportingError('Không tải được báo cáo. Kiểm tra tham số, quyền và kết nối SQL.') from None

    def options(self):
        return self._fetch('options')

    def build(self, kind, malop, mamh=None, lan=1, masv=None, exam_date=None, class_name='', subject_name=''):
        if kind not in TITLES or not malop or (kind in ('exam','subject') and (not mamh or lan not in (1,2))) or (kind=='transcript' and not masv):
            raise ReportingError('Vui lòng chọn đầy đủ tham số báo cáo.')
        rows = self._fetch(kind, malop, mamh, lan, masv)[0]
        result = Report(TITLES[kind], [], [], subtitle=f'Lớp: {malop} — {class_name} | Ngày in: {date.today():%d/%m/%Y}')
        score = lambda v: 'Vắng' if v is None else f'{v:g}'
        if kind == 'students':
            result.headers = ['STT','Mã SV','Họ tên','Phái','Ngày sinh','Ghi chú']
            result.rows = [[i,str(r[0]).strip(),r[1],'Nam' if r[2] else 'Nữ',r[3].strftime('%d/%m/%Y') if r[3] else '—',r[4] or ''] for i,r in enumerate(rows,1)]
        elif kind == 'exam':
            result.subtitle += f' | Môn: {mamh} — {subject_name} | Lần thi: {lan} | Ngày thi: {(exam_date or date.today()):%d/%m/%Y}'
            result.headers = ['STT','Mã SV','Họ tên','Số tờ','Điểm','Chữ ký']
            result.rows = [[i,str(r[0]).strip(),r[1],'','',''] for i,r in enumerate(rows,1)]
        elif kind == 'subject':
            result.subtitle += f' | Môn: {mamh} — {subject_name} | Lần thi: {lan}'
            result.headers = ['STT','Mã SV','Họ tên','Điểm']
            result.rows = [[i,str(r[0]).strip(),r[1],score(r[2]) if r[3] else 'Chưa nhập'] for i,r in enumerate(rows,1)]
        elif kind=='transcript':
            name = rows[0][1] if rows else next((r[2] for r in self.options()[2]
                if str(r[0]).strip()==malop and str(r[1]).strip()==masv), '')
            result.subtitle += f' | Sinh viên: {masv} — {name}'
            result.headers = ['STT','Mã môn','Tên môn học','Tín chỉ','Điểm cao nhất','Ghi chú']
            result.rows = [[i,str(r[2]).strip(),r[3],r[4],score(r[5]),'Vắng thi' if r[5] is None else ''] for i,r in enumerate(rows,1)]
            avg = weighted_average([(r[5],r[4]) for r in rows])
            result.footer = f'ĐTB: {avg:.2f} | Xếp loại: {classification(avg)}' if avg is not None else 'Chưa có ĐTB'
            result.footer += '. ĐTB theo SoTCLT + SoTCTH; chỉ tính môn có điểm số và tín chỉ > 0. Xếp loại theo ĐTB chưa làm tròn.'
        else:
            subjects = sorted({(str(r[2]).strip(),r[3]) for r in rows if r[2] is not None})
            data = {}
            for r in rows:
                values = data.setdefault((str(r[0]).strip(),r[1]), {})
                if r[2] is not None:
                    values[str(r[2]).strip()] = r[5]
            result.headers = ['STT','Mã SV','Họ tên']+[f'{m} — {n}' for m,n in subjects]
            result.rows = [[i,sv,name]+['—' if values[m] is None else f'{values[m]:g}' for m,_ in subjects] for i,((sv,name),values) in enumerate(data.items(),1)]
            result.landscape = True
        if kind != 'transcript':
            result.footer = f'Tổng số sinh viên: {len(result.rows)}'
        return result
