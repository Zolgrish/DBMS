"""Live regressions using current application Admin and owned disposable data.

Supply current QLDSV_ADMIN_PASSWORD in the process environment. No restore,
password resets, shared SA connection or modification of existing business rows.
"""
import os
from pathlib import Path
import secrets
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config.database import open_sql_connection
from app.repositories.diem_repository import DiemRepository
from app.services.account_service import AccountService, AccountServiceError
from app.services.auth_service import AuthService
from app.services.sinhvien_service import SinhvienService, SinhvienServiceError
from app.utils import session


def query(c, sql, *args):
    cur = c.cursor()
    try:
        cur.execute(sql, *args)
        rows = []
        while True:
            if cur.description:
                rows = cur.fetchall()
            if not cur.nextset():
                return rows
    finally:
        cur.close()


def require(value, message):
    if not value:
        raise AssertionError(message)


def rejected(operation):
    try:
        operation()
    except Exception as error:
        return error
    raise AssertionError('Expected operation rejection')


def main():
    admin = os.getenv('QLDSV_ADMIN_LOGIN', 'GV00000001')
    password = os.environ['QLDSV_ADMIN_PASSWORD']
    user = AuthService().login(admin, password)
    require(user.role == 'Admin', 'Real application Admin required')
    c = open_sql_connection(admin, password)
    token = secrets.token_hex(5).upper()
    lop, mh = 'C' + token[:7], 'M' + token[:4]
    students = ['S' + token[:8] + str(i) for i in range(3)]
    gv = 'G' + token[:9]
    lecturer_login = 'e2e_p2_' + token
    owned_students, owned_class, owned_subject, owned_gv = [], False, False, False
    sids = {}
    try:
        for sv in students:
            require(query(c, 'SELECT COUNT(*) FROM dbo.Sinhvien WHERE MASV=?;', sv)[0][0] == 0, 'Student fixture collision')
            require(query(c, 'SELECT COUNT(*) FROM sys.server_principals WHERE name=?;', sv)[0][0] == 0, 'Login fixture collision')
        query(c, 'INSERT dbo.Lop(MALOP,TENLOP) VALUES(?,?);', lop, 'E2E ' + token)
        owned_class = True
        query(c, 'INSERT dbo.Monhoc(MAMH,TENMH,SoTCLT,SoTCTH) VALUES(?,?,1,0);', mh, 'E2E ' + token)
        owned_subject = True
        # Real SQL account creation must roll back with the enclosing entity.
        class LateFailure(AccountService):
            def create_student_account(self, masv):
                super().create_student_account(masv)
                raise AccountServiceError('Injected failure after account creation')
        rejected(lambda: SinhvienService(account_service=LateFailure()).create(students[0], 'E2E', 'Test', lop))
        require(query(c, 'SELECT COUNT(*) FROM dbo.Sinhvien WHERE MASV=?;', students[0])[0][0] == 0, 'Student insert was not rolled back')
        require(query(c, 'SELECT COUNT(*) FROM sys.server_principals WHERE name=?;', students[0])[0][0] == 0, 'Login creation was not rolled back')
        print('PASS student and real SQL account roll back together', flush=True)
        for sv in students:
            SinhvienService().create(sv, 'E2E', 'Test', lop)
            # Atomic creation failed => no ownership, even on a name collision.
            owned_students.append(sv)
            sids[sv] = bytes(query(c, 'SELECT sid FROM sys.server_principals WHERE name=?;', sv)[0][0])
        query(c, 'EXEC dbo.sp_ThemGiangVien @MAGV=?,@HO=?,@TEN=?,@PHAI=1;', gv, 'E2E', 'Test')
        owned_gv = True
        sids[lecturer_login] = AccountService().create_account('GiangVien', magv=gv, login_name=lecturer_login)
        query(c, 'INSERT dbo.PhanCong(MAGV,MALOP,MAMH) VALUES(?,?,?);', gv, lop, mh)
        # Verify the deletion guard against a Login whose name differs from MASV.
        alias = 'e2e_student_' + token
        AccountService().delete_account(students[0], sids[students[0]])
        del sids[students[0]]
        sids[alias] = AccountService().create_account('SinhVien', masv=students[0], login_name=alias)
        err = rejected(lambda: SinhvienService().delete(students[0]))
        require(isinstance(err, SinhvienServiceError), 'Deletion guard did not return safe service error')
        require(query(c, 'SELECT COUNT(*) FROM dbo.Sinhvien WHERE MASV=?;', students[0])[0][0] == 1, 'Account-backed student was deleted')
        AccountService().delete_account(alias, sids[alias])
        del sids[alias]
        sids[students[0]] = AccountService().create_student_account(students[0])
        print('PASS student deletion blocked while account exists', flush=True)
        repo = DiemRepository()
        for login, pw in [(admin, password), (lecturer_login, 'Qldsv@123456')]:
            AuthService().login(login, pw)
            repo.save_grades(mh, 1, [(students[0], 4), (students[1], 8)])
            rejected(lambda: repo.save_grades(mh, 1, [(students[0], 9), ('NOTEXIST00', 3)]))
            require(query(c, 'SELECT DIEM FROM dbo.Diem WHERE MASV=? AND MAMH=? AND LAN=1;', students[0], mh)[0][0] == 4, 'Partial grade batch committed')
            require(query(session.require_qldsv_connection(), 'SELECT @@TRANCOUNT;')[0][0] == 0, 'Open transaction leaked')
            for sv in students[1:]:
                err = rejected(lambda: repo.save_grades(mh, 2, [(sv, 6)]))
                require('54009' in str(err), 'Missing SQL attempt-2 eligibility rejection')
            listed = repo.get_grading_list(lop, mh, 2)
            require([r.masv for r in listed] == [students[0]], 'Attempt-2 list includes passed or ungraded student')
            repo.save_grades(mh, 2, [(students[0], 7)])
            print('PASS ' + login + ': atomic batch rollback, reusable session, attempt-2 allow/deny and list', flush=True)
        AuthService().login(students[0], '123456')
        err = rejected(lambda: repo.save_grades(mh, 1, [(students[0], 10)]))
        require('229' in str(err), 'Student write did not fail at the SQL permission boundary')
        print('PASS real Student cannot write grades', flush=True)
        AuthService().login(admin, password)
        repo.save_grades(mh, 1, [(students[2], None)])
        repo.save_grades(mh, 2, [(students[2], 6)])
        print('PASS existing NULL-score attempt-1 representation remains eligible', flush=True)
        query(c, 'DELETE dbo.Diem WHERE MAMH=?;', mh)
        for sv in students:
            AccountService().delete_account(sv, sids[sv])
            del sids[sv]
            SinhvienService().delete(sv)
            require(query(c, 'SELECT COUNT(*) FROM dbo.Sinhvien WHERE MASV=?;', sv)[0][0] == 0, 'Student deletion failed after account removal')
        print('PASS account-first student deletion', flush=True)
    finally:
        session.clear_session()
        # All names are random fixtures owned by this invocation; preserve SQL SID guards.
        for login, sid in list(sids.items()):
            query(c, 'EXEC dbo.sp_XoaTaiKhoan @LoginName=?,@ExpectedSid=?;', login, sid)
        if owned_subject:
            query(c, 'DELETE dbo.Diem WHERE MAMH=?;', mh)
        for sv in owned_students:
            query(c, "IF EXISTS(SELECT 1 FROM sys.database_principals WHERE name=?) THROW 56001, 'Uncertain account cleanup; retain student fixture.', 1; DELETE dbo.Sinhvien WHERE MASV=?;", sv, sv)
        if owned_gv:
            query(c, 'DELETE dbo.PhanCong WHERE MAGV=?;', gv)
            query(c, 'EXEC dbo.sp_XoaGiangVien @MAGV=?;', gv)
        if owned_subject:
            query(c, 'DELETE dbo.Monhoc WHERE MAMH=?;', mh)
        if owned_class:
            query(c, 'DELETE dbo.Lop WHERE MALOP=?;', lop)
        c.close()
        print('PASS disposable fixture cleanup', flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # No driver diagnostics/credentials in output.
        print('FAIL Person 2 integrity: ' + type(error).__name__, file=sys.stderr)
        raise SystemExit(1) from None
