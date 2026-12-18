"""Admin-only, connection-local undo of committed business changes."""

from dataclasses import dataclass
from datetime import date, datetime
import json

import pyodbc

from app.services.authorization import require_admin
from app.utils import session


class UndoError(Exception):
    """Safe, user-facing undo failure; the stack entry stays available."""


@dataclass(frozen=True)
class Table:
    columns: tuple[str, ...]
    primary: tuple[str, ...]
    scope: tuple[str, ...]
    label: str


# Identifiers never come from a user or from the stored JSON.
TABLES = {
    'Lop': Table(('MALOP', 'TENLOP'), ('MALOP',), ('MALOP',), 'Lớp học'),
    'Monhoc': Table(('MAMH', 'TENMH', 'SoTCLT', 'SoTCTH'), ('MAMH',), ('MAMH',), 'Môn học'),
    'Giangvien': Table(('MAGV', 'HO', 'TEN', 'PHAI'), ('MAGV',), ('MAGV',), 'Giảng viên'),
    'Sinhvien': Table(('MASV', 'HO', 'TEN', 'MALOP', 'PHAI', 'NGAYSINH', 'NOISINH', 'DIACHI', 'GHICHU', 'NGHIHOC', 'HINH'),
                     ('MASV',), ('MASV',), 'Sinh viên'),
    'PhanCong': Table(('MAGV', 'MALOP', 'MAMH'), ('MAGV', 'MALOP', 'MAMH'), ('MALOP', 'MAMH'), 'Phân công'),
    # Both attempts travel together to detect concurrent changes to eligibility.
    'Diem': Table(('MASV', 'MAMH', 'LAN', 'DIEM'), ('MASV', 'MAMH', 'LAN'), ('MASV', 'MAMH'), 'Điểm'),
}
ACTIONS = {'INSERT': 'Thêm', 'UPDATE': 'Sửa', 'DELETE': 'Xóa', 'SAVE': 'Lưu'}


@dataclass(frozen=True)
class UndoEntry:
    id: int
    table: str
    action: str
    keys: list[list[str]]
    created_at: datetime

    @property
    def description(self) -> str:
        first = ' / '.join(self.keys[0])
        extra = f' (+{len(self.keys) - 1})' if len(self.keys) > 1 else ''
        return f'{ACTIONS[self.action]} {TABLES[self.table].label} · {first}{extra}'


def _ensure_stack() -> None:
    require_admin()
    # CREATE at connection scope (not inside a stored procedure).
    with session.qldsv_cursor() as cursor:
        cursor.execute("""
            IF ISNULL(IS_ROLEMEMBER(N'QLDSV_ADMIN'), 0) <> 1
                THROW 56003, 'Admin role required for undo.', 1;
            IF OBJECT_ID('tempdb..#UndoStack') IS NULL
                CREATE TABLE #UndoStack (
                    UndoID BIGINT IDENTITY(1,1) PRIMARY KEY,
                    TableName VARCHAR(20) NOT NULL,
                    ActionType VARCHAR(10) NOT NULL,
                    ScopeKeys NVARCHAR(MAX) NOT NULL,
                    OldData NVARCHAR(MAX) NOT NULL,
                    NewData NVARCHAR(MAX) NOT NULL,
                    AccountData NVARCHAR(MAX) NULL,
                    CreatedAt DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
                );
        """)


def _dump(value):
    def encode(v):
        if isinstance(v, date):
            return v.isoformat()
        raise TypeError(f'Unsupported snapshot value: {type(v).__name__}')
    return json.dumps(value, ensure_ascii=False, default=encode)


def _where(columns):
    return ' AND '.join(f'{column} = ?' for column in columns)


def _snapshot(cursor, name, keys):
    table = TABLES[name]
    rows = []
    if name == 'Diem':
        # Match the lock order of sp_Diem_LuuDiem (student before grade).
        for masv in sorted({key[0] for key in keys}):
            cursor.execute('SELECT MASV FROM dbo.Sinhvien WITH (UPDLOCK,HOLDLOCK) WHERE MASV=?;', masv).fetchall()
    for key in keys:
        result = cursor.execute(
            f"SELECT {', '.join(table.columns)} FROM dbo.{name} WITH (UPDLOCK,HOLDLOCK) "
            f"WHERE {_where(table.scope)} ORDER BY {', '.join(table.primary)};", *key
        ).fetchall()
        rows.extend([list(row) for row in result])
    # JSON roundtrip gives snapshots comparable to those persisted in SQL.
    return json.loads(_dump(rows))


def _student_account(cursor, masv, sid):
    """Lock and read only non-secret metadata of the original auto-created account."""
    cursor.execute("""
        DECLARE @Resource nvarchar(255)=N'QLDSV:Account:'+UPPER(CONVERT(sysname,?)), @Result int;
        EXEC @Result=sys.sp_getapplock @Resource=@Resource, @LockMode='Exclusive',
             @LockOwner='Transaction', @LockTimeout=1000;
        IF @Result<0 THROW 52024, 'Account is busy; retry the operation.', 1;
    """, masv)
    hex_sid = sid.hex().upper()
    logins = cursor.execute("""
        SELECT sp.name, CONVERT(varchar(170),sp.sid,2), sp.principal_id, sp.type,
               sp.create_date, sp.modify_date, sp.is_disabled, sp.default_database_name,
               sp.default_language_name, sl.is_policy_checked, sl.is_expiration_checked,
               CONVERT(datetime, LOGINPROPERTY(sp.name,'PasswordLastSetTime'))
        FROM sys.server_principals sp
        LEFT JOIN sys.sql_logins sl ON sl.principal_id=sp.principal_id
        WHERE sp.name=? OR sp.sid=?;
    """, masv, sid).fetchall()
    users = cursor.execute("""
        SELECT name, CONVERT(varchar(170),sid,2), principal_id, type, authentication_type,
               create_date, modify_date, default_schema_name
        FROM sys.database_principals WHERE name=? OR sid=?;
    """, masv, sid).fetchall()
    if not logins and not users:
        return None
    message = 'Tài khoản SQL của sinh viên đã thay đổi. Không thể tự động xóa khi hoàn tác.'
    if len(logins) != 1 or len(users) != 1:
        raise UndoError(message)
    login, user = logins[0], users[0]
    if (login[0] != masv or login[1] != hex_sid or login[3] != 'S' or login[-1] is None
            or user[0] != masv or user[1] != hex_sid or user[3] != 'S' or user[4] != 1):
        raise UndoError(message)
    roles = cursor.execute("""
        SELECT r.name FROM sys.database_role_members rm
        JOIN sys.database_principals r ON r.principal_id=rm.role_principal_id
        WHERE rm.member_principal_id=? ORDER BY r.name;
    """, user[2]).fetchall()
    if [row[0] for row in roles] != ['QLDSV_SINHVIEN']:
        raise UndoError(message)
    # Include explicit grants/denials so an account with altered access is never silently dropped.
    db_permissions = cursor.execute("""
        SELECT class,major_id,minor_id,state,permission_name,grantor_principal_id
        FROM sys.database_permissions
        WHERE grantee_principal_id=? ORDER BY class,major_id,minor_id,permission_name,state,grantor_principal_id;
    """, user[2]).fetchall()
    server_permissions = cursor.execute("""
        SELECT class,major_id,state,permission_name,grantor_principal_id
        FROM sys.server_permissions
        WHERE grantee_principal_id=? ORDER BY class,major_id,permission_name,state,grantor_principal_id;
    """, login[2]).fetchall()
    return json.loads(_dump({
        'sid': hex_sid, 'login': list(login), 'user': list(user),
        'db_permissions': [list(row) for row in db_permissions],
        'server_permissions': [list(row) for row in server_permissions],
    }))


def _grade_action(before, after):
    old = {tuple(row[:3]): row for row in before}
    new = {tuple(row[:3]): row for row in after}
    if old.keys() == new.keys():
        return 'UPDATE'
    if old.keys() < new.keys() and all(new[key] == row for key, row in old.items()):
        return 'INSERT'
    return 'SAVE'  # One batch can insert and update different grade rows.


def _run(name, action, keys, operation, *args):
    if not session.current_user or session.current_user.get('role') != 'Admin':
        return operation(*args)
    _ensure_stack()
    keys = [list(key) for key in sorted(set(tuple(key) for key in keys))]
    changed = False
    with session.qldsv_transaction() as cursor:
        before = _snapshot(cursor, name, keys)
        result = operation(*args)
        after = _snapshot(cursor, name, keys)
        if before != after:
            account = None
            if name == 'Sinhvien' and action == 'INSERT':
                if not isinstance(result, bytes) or not result:
                    raise UndoError('Không thể xác minh SID của tài khoản sinh viên vừa tạo.')
                account = _student_account(cursor, keys[0][0], result)
                if account is None:
                    raise UndoError('Không tìm thấy tài khoản sinh viên vừa tạo.')
            if name == 'Diem' and action == 'SAVE':
                action = _grade_action(before, after)
            cursor.execute(
                'INSERT #UndoStack (TableName,ActionType,ScopeKeys,OldData,NewData,AccountData) VALUES (?,?,?,?,?,?);',
                name, action, _dump(keys), _dump(before), _dump(after), _dump(account) if account else None,
            )
            changed = True
    if changed:
        session.events.undo_changed.emit()
    return result


def sql_writer(repository, sql_type):
    """Only the SQL-backed repository participates; injected alternate stores own their writes."""
    if issubclass(type(repository), sql_type):
        return _run
    return lambda _name, _action, _keys, operation, *args: operation(*args)


def history() -> list[UndoEntry]:
    try:
        _ensure_stack()
        with session.qldsv_cursor() as cursor:
            rows = cursor.execute('SELECT UndoID,TableName,ActionType,ScopeKeys,CreatedAt FROM #UndoStack ORDER BY UndoID DESC;').fetchall()
        return [UndoEntry(row[0], row[1], row[2], json.loads(row[3]), row[4]) for row in rows]
    except (pyodbc.Error, session.SessionRequiredError) as error:
        raise UndoError('Không thể tải lịch sử hoàn tác. Kiểm tra phiên SQL hoặc đăng nhập lại.') from error


def _delete(cursor, name, row, key):
    if name == 'Giangvien':
        cursor.execute('EXEC dbo.sp_XoaGiangVien @MAGV=?;', *key)
    elif name == 'PhanCong':
        cursor.execute('EXEC dbo.sp_PhanCong_Xoa @MAGV=?,@MALOP=?,@MAMH=?;', *key)
    elif name == 'Diem':
        cursor.execute('EXEC dbo.sp_Diem_XoaDiem @MASV=?,@MAMH=?,@LAN=?;', *key)
    else:
        if name == 'Sinhvien':
            _check_student_account(cursor, row[0])
        cursor.execute(f'DELETE FROM dbo.{name} WHERE {_where(TABLES[name].primary)};', *key)


def _check_student_account(cursor, masv):
    if cursor.execute('SELECT 1 FROM sys.database_principals WHERE name=?;', masv.rstrip()).fetchone():
        raise UndoError('Sinh viên còn tài khoản SQL. Hãy xóa tài khoản trong Quản lý tài khoản trước khi hoàn tác.')


def _remove_created_student_account(cursor, masv, account):
    if not account:
        raise UndoError('Thiếu định danh tài khoản sinh viên đã tạo; không thể tự động hoàn tác.')
    sid = bytes.fromhex(account['sid'])
    current = _student_account(cursor, masv, sid)
    if current is None:
        # The exact account was already removed separately. Never drop a replacement.
        return
    if current != account:
        raise UndoError('Tài khoản SQL của sinh viên đã thay đổi. Không thể tự động xóa khi hoàn tác.')
    cursor.execute('EXEC dbo.sp_XoaTaiKhoan @LoginName=?, @ExpectedSid=?;', masv, sid)


def _restore(cursor, name, row, key, exists):
    table = TABLES[name]
    if name == 'Giangvien':
        procedure = 'sp_CapNhatGiangVien' if exists else 'sp_ThemGiangVien'
        cursor.execute(f'EXEC dbo.{procedure} @MAGV=?,@HO=?,@TEN=?,@PHAI=?;', *row)
    elif name == 'PhanCong':
        cursor.execute('EXEC dbo.sp_PhanCong_Them @MAGV=?,@MALOP=?,@MAMH=?;', *row)
    elif name == 'Diem':
        cursor.execute('EXEC dbo.sp_Diem_LuuDiem @MASV=?,@MAMH=?,@LAN=?,@DIEM=?;', *row)
    elif exists:
        updates = [(col, val) for col, val in zip(table.columns, row) if col not in table.primary]
        cursor.execute(f"UPDATE dbo.{name} SET {', '.join(col + '=?' for col, _ in updates)} WHERE {_where(table.primary)};",
                       *(val for _, val in updates), *key)
    else:
        if name == 'Sinhvien':
            _check_student_account(cursor, row[0])
        cursor.execute(f"INSERT dbo.{name} ({', '.join(table.columns)}) VALUES ({', '.join('?' for _ in row)});", *row)


def _reverse(cursor, name, before, after):
    table = TABLES[name]
    indices = [table.columns.index(col) for col in table.primary]
    old = {tuple(row[i] for i in indices): row for row in before}
    new = {tuple(row[i] for i in indices): row for row in after}
    # Delete higher attempts first; restore attempt 1 before attempt 2.
    for key in sorted(new.keys() - old.keys(), reverse=True):
        _delete(cursor, name, new[key], key)
    for key in sorted(old):
        if old[key] != new.get(key):
            _restore(cursor, name, old[key], key, key in new)


def undo_latest(expected_id: int | None = None) -> UndoEntry:
    """Pop exactly one LIFO item only after successful, atomic restoration."""
    try:
        _ensure_stack()
        with session.qldsv_transaction() as cursor:
            row = cursor.execute('SELECT TOP 1 UndoID,TableName,ActionType,ScopeKeys,OldData,NewData,CreatedAt,AccountData '
                                 'FROM #UndoStack ORDER BY UndoID DESC;').fetchone()
            if row is None:
                raise UndoError('Không có thao tác nào để hoàn tác.')
            entry = UndoEntry(row[0], row[1], row[2], json.loads(row[3]), row[6])
            if expected_id is not None and entry.id != expected_id:
                raise UndoError('Lịch sử đã thay đổi. Vui lòng chọn lại thao tác.')
            before, after = json.loads(row[4]), json.loads(row[5])
            if _snapshot(cursor, entry.table, entry.keys) != after:
                raise UndoError('Dữ liệu đã thay đổi sau lần lưu. Không thể hoàn tác để tránh ghi đè.')
            if entry.table == 'Sinhvien' and entry.action == 'INSERT':
                _remove_created_student_account(cursor, entry.keys[0][0], json.loads(row[7]) if row[7] else None)
            _reverse(cursor, entry.table, before, after)
            if _snapshot(cursor, entry.table, entry.keys) != before:
                raise UndoError('Không thể phục hồi đúng trạng thái cũ. Thao tác đã được hủy.')
            cursor.execute('DELETE FROM #UndoStack WHERE UndoID=?;', entry.id)
    except session.SessionRequiredError as error:
        raise UndoError('Phiên SQL không còn hiệu lực. Vui lòng đăng nhập lại.') from error
    except pyodbc.Error as error:
        detail = str(error)
        if '53006' in detail or '56001' in detail:
            message = 'Hãy xóa tài khoản SQL liên quan trước khi hoàn tác.'
        elif '52015' in detail:
            message = 'Không thể xóa tài khoản sinh viên. Hãy kiểm tra phiên đăng nhập đang hoạt động và thử lại.'
        elif '52016' in detail:
            message = 'Định danh tài khoản sinh viên đã thay đổi; không thể hoàn tác.'
        elif '52024' in detail:
            message = 'Tài khoản đang được xử lý ở phiên khác. Vui lòng thử lại.'
        else:
            message = 'Không thể hoàn tác vì ràng buộc dữ liệu hoặc lỗi SQL. Lịch sử vẫn được giữ nếu phiên còn hiệu lực.'
        raise UndoError(message) from error
    session.events.undo_changed.emit()
    return entry
