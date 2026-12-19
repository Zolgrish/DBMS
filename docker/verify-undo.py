"""Live Undo regressions using the current Admin and disposable fixtures only."""
import os
from datetime import date
from pathlib import Path
import secrets
import sys
import pyodbc

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config.database import open_sql_connection
from app.services.account_service import AccountService
from app.services.auth_service import AuthService
from app.services.diem_service import DiemService, DiemServiceError
from app.services.lecturer_service import LecturerService
from app.services.lop_service import LopService, LopServiceError
from app.services.monhoc_service import MonhocService
from app.services.role_portal_service import RolePortalService
from app.services.sinhvien_service import SinhvienService
from app.services import undo_service as undo
from app.utils import session


def query(connection, sql, *args):
    cursor = connection.cursor()
    try:
        cursor.execute(sql, *args)
        return cursor.fetchall() if cursor.description else []
    finally:
        cursor.close()


def rejected(operation, kind):
    try:
        operation()
    except kind:
        return
    raise AssertionError('Expected rejection')


def main():
    login = os.getenv('QLDSV_ADMIN_LOGIN', 'GV00000001')
    password = os.environ['QLDSV_ADMIN_PASSWORD']
    auth = AuthService()
    assert auth.login(login, password).role == 'Admin'
    external = open_sql_connection(login, password)
    token = secrets.token_hex(5).upper()
    lop, mh, gv, sv = 'U' + token[:7], 'U' + token[:4], 'U' + token[:9], 'S' + token[:9]
    gv2, sv2 = 'V' + token[:9], 'T' + token[:9]
    label = 'Undo ' + token
    owned_lop = owned_mh = owned_gv = owned_sv = owned_gv2 = owned_sv2 = False
    sid = None
    lecturer_sid = None
    lecturer_login = 'undo_gv_' + token
    classes, subjects = LopService(), MonhocService()
    lecturers, students = LecturerService(), SinhvienService()
    assignments, grades = RolePortalService(), DiemService()
    try:
        assert not undo.history()
        classes.create(lop, label)
        owned_lop = True
        assert undo.undo_latest().action == 'INSERT'
        assert not query(external, 'SELECT MALOP FROM dbo.Lop WHERE MALOP=?', lop)
        classes.create(lop, label)
        subjects.create(mh, label, 2, 1)
        owned_mh = True
        classes.update(lop, label + ' edit')
        assert len(undo.history()) == 3
        classes.update(lop, label + ' edit')
        rejected(lambda: classes.create(lop, label), LopServiceError)
        assert len(undo.history()) == 3
        assert query(external, "SELECT OBJECT_ID('tempdb..#UndoStack')")[0][0] is None
        query(external, 'UPDATE dbo.Lop SET TENLOP=? WHERE MALOP=?', label + ' external', lop)
        rejected(undo.undo_latest, undo.UndoError)
        assert len(undo.history()) == 3
        assert query(external, 'SELECT TENLOP FROM dbo.Lop WHERE MALOP=?', lop)[0][0] == label + ' external'
        query(external, 'UPDATE dbo.Lop SET TENLOP=? WHERE MALOP=?', label + ' edit', lop)
        undo.undo_latest()
        assert query(external, 'SELECT TENLOP FROM dbo.Lop WHERE MALOP=?', lop)[0][0] == label
        undo.undo_latest()
        assert not query(external, 'SELECT MAMH FROM dbo.Monhoc WHERE MAMH=?', mh)
        subjects.create(mh, label, 2, 1)
        subjects.update(mh, label + ' edit', 3, 2)
        undo.undo_latest()
        assert tuple(query(external, 'SELECT TENMH,SoTCLT,SoTCTH FROM dbo.Monhoc WHERE MAMH=?', mh)[0]) == (label, 2, 1)
        subjects.delete(mh)
        undo.undo_latest()
        assert tuple(query(external, 'SELECT TENMH,SoTCLT,SoTCTH FROM dbo.Monhoc WHERE MAMH=?', mh)[0]) == (label, 2, 1)
        classes.delete(lop)
        undo.undo_latest()
        assert query(external, 'SELECT MALOP FROM dbo.Lop WHERE MALOP=?', lop)
        lecturers.create_lecturer(gv, 'Undo', 'Test', True)
        owned_gv = True
        assert undo.undo_latest().action == 'INSERT'
        assert not query(external, 'SELECT MAGV FROM dbo.Giangvien WHERE MAGV=?', gv)
        lecturers.create_lecturer(gv, 'Undo', 'Test', True)
        lecturers.update_lecturer(gv, 'Undo', 'Edited', False)
        undo.undo_latest()
        assert tuple(query(external, 'SELECT TEN,PHAI FROM dbo.Giangvien WHERE MAGV=?', gv)[0]) == ('Test', True)
        lecturers.delete_lecturer(gv)
        undo.undo_latest()
        assert query(external, 'SELECT MAGV FROM dbo.Giangvien WHERE MAGV=?', gv)
        lecturers.create_lecturer(gv2, 'Undo', 'Test', False)
        owned_gv2 = True
        assignments.add_phancong(gv, lop, mh)
        undo.undo_latest()
        assert not query(external, 'SELECT MAGV FROM dbo.PhanCong WHERE MALOP=? AND MAMH=?', lop, mh)
        assignments.add_phancong(gv, lop, mh)
        assignments.update_phancong(gv, gv2, lop, mh)
        undo.undo_latest()
        assert query(external, 'SELECT MAGV FROM dbo.PhanCong WHERE MALOP=? AND MAMH=?', lop, mh)[0][0].strip() == gv
        assignments.delete_phancong(gv, lop, mh)
        undo.undo_latest()
        assert query(external, 'SELECT MAGV FROM dbo.PhanCong WHERE MALOP=? AND MAMH=?', lop, mh)
        students.create(sv, 'Undo', 'Test', lop, ngaysinh=date(2003, 1, 2), ghichu='Original note')
        owned_sv = True
        sid = bytes(query(external, 'SELECT sid FROM sys.server_principals WHERE name=?', sv)[0][0])
        # Undo must remove both the new business row and its original SQL account.
        assert undo.undo_latest().action == 'INSERT'
        sid = None
        assert not query(external, 'SELECT MASV FROM dbo.Sinhvien WHERE MASV=?', sv)
        assert not query(external, 'SELECT name FROM sys.server_principals WHERE name=?', sv)
        assert not query(external, 'SELECT name FROM sys.database_principals WHERE name=?', sv)
        # A password change on the original SID must invalidate automatic account removal.
        students.create(sv, 'Undo', 'Test', lop)
        sid = bytes(query(external, 'SELECT sid FROM sys.server_principals WHERE name=?', sv)[0][0])
        count = len(undo.history())
        student_connection = open_sql_connection(sv, '123456')
        try:
            query(student_connection, 'EXEC dbo.sp_DoiMatKhau @OldPassword=?,@NewPassword=?;', '123456', secrets.token_urlsafe(24))
        finally:
            student_connection.close()
        rejected(undo.undo_latest, undo.UndoError)
        assert len(undo.history()) == count
        assert bytes(query(external, 'SELECT sid FROM sys.server_principals WHERE name=?', sv)[0][0]) == sid
        AccountService().delete_account(sv, sid)
        sid = None
        undo.undo_latest()
        assert not query(external, 'SELECT MASV FROM dbo.Sinhvien WHERE MASV=?', sv)
        students.create(sv, 'Undo', 'Test', lop, ngaysinh=date(2003, 1, 2), ghichu='Original note')
        sid = bytes(query(external, 'SELECT sid FROM sys.server_principals WHERE name=?', sv)[0][0])
        # Competing managed account changes must wait for the Undo transaction.
        student_connection = open_sql_connection(sv, '123456')
        try:
            with session.qldsv_transaction() as cursor:
                assert undo._student_account(cursor, sv, sid)
                try:
                    query(external, 'EXEC dbo.sp_KhoaMoTaiKhoan @LoginName=?,@Disable=1,@ExpectedSid=?;', sv, sid)
                except pyodbc.Error as error:
                    assert '52024' in str(error), 'Expected the managed account lock timeout'
                else:
                    raise AssertionError('Managed account metadata changed while Undo held its lock')
                try:
                    query(student_connection, 'EXEC dbo.sp_DoiMatKhau @OldPassword=?,@NewPassword=?;', '123456', secrets.token_urlsafe(24))
                except pyodbc.Error as error:
                    assert '52104' in str(error), 'Expected the self-password lock timeout'
                else:
                    raise AssertionError('Password changed while Undo held its lock')
        finally:
            student_connection.close()
        count = len(undo.history())
        active_student = open_sql_connection(sv, '123456')
        try:
            rejected(undo.undo_latest, undo.UndoError)
            assert query(external, 'SELECT MASV FROM dbo.Sinhvien WHERE MASV=?', sv)
            assert bytes(query(external, 'SELECT sid FROM sys.server_principals WHERE name=?', sv)[0][0]) == sid
        finally:
            active_student.close()
        assert len(undo.history()) == count
        students.update(sv, 'Undo', 'Edited', lop, ngaysinh=date(2004, 3, 4), ghichu='Changed')
        undo.undo_latest()
        restored = query(external, 'SELECT TEN,NGAYSINH,GHICHU FROM dbo.Sinhvien WHERE MASV=?', sv)[0]
        assert (restored[0], restored[1].date(), restored[2]) == ('Test', date(2003, 1, 2), 'Original note')
        # Another disposable entity (without SQL account) for a multi-row grade save.
        query(external, 'INSERT dbo.Sinhvien(MASV,HO,TEN,MALOP,PHAI,NGHIHOC) VALUES(?,?,?,?,1,0);', sv2, 'Undo', 'Batch', lop)
        owned_sv2 = True
        count = len(undo.history())
        grades.save_grades(mh, 1, [(sv, '4'), (sv2, '8')])
        assert len(undo.history()) == count + 1
        assert undo.history()[0].action == 'INSERT'
        assert query(external, 'SELECT COUNT(*) FROM dbo.Diem WHERE MAMH=? AND MASV IN (?,?)', mh, sv, sv2)[0][0] == 2
        undo.undo_latest()
        assert query(external, 'SELECT COUNT(*) FROM dbo.Diem WHERE MAMH=? AND MASV IN (?,?)', mh, sv, sv2)[0][0] == 0
        grades.save_grades(mh, 1, [(sv, '')])
        assert query(external, 'SELECT DIEM FROM dbo.Diem WHERE MASV=? AND MAMH=? AND LAN=1', sv, mh)[0][0] is None
        # A mixed save must undo the insert and update together, without splitting the stack.
        count = len(undo.history())
        grades.save_grades(mh, 1, [(sv, '4'), (sv2, '8')])
        assert len(undo.history()) == count + 1 and undo.history()[0].action == 'SAVE'
        undo.undo_latest()
        assert query(external, 'SELECT DIEM FROM dbo.Diem WHERE MASV=? AND MAMH=? AND LAN=1', sv, mh)[0][0] is None
        assert not query(external, 'SELECT DIEM FROM dbo.Diem WHERE MASV=? AND MAMH=? AND LAN=1', sv2, mh)
        grades.save_grades(mh, 1, [(sv, '4')])
        assert undo.history()[0].action == 'UPDATE'
        undo.undo_latest()
        assert query(external, 'SELECT DIEM FROM dbo.Diem WHERE MASV=? AND MAMH=? AND LAN=1', sv, mh)[0][0] is None
        grades.save_grades(mh, 2, [(sv, '7')])
        grades.delete_grade(sv, mh, 2)
        undo.undo_latest()
        assert query(external, 'SELECT DIEM FROM dbo.Diem WHERE MASV=? AND MAMH=? AND LAN=2', sv, mh)[0][0] == 7
        undo.undo_latest()
        undo.undo_latest()
        assert not query(external, 'SELECT LAN FROM dbo.Diem WHERE MASV=? AND MAMH=?', sv, mh)
        # An external grade prevents deleting the new student; the account must survive rollback.
        query(external, 'INSERT dbo.Diem(MASV,MAMH,LAN,DIEM) VALUES(?,?,1,5);', sv, mh)
        count = len(undo.history())
        rejected(undo.undo_latest, undo.UndoError)
        assert len(undo.history()) == count
        assert bytes(query(external, 'SELECT sid FROM sys.server_principals WHERE name=?', sv)[0][0]) == sid
        assert query(external, 'SELECT name FROM sys.database_principals WHERE name=?', sv)
        query(external, 'DELETE dbo.Diem WHERE MASV=? AND MAMH=?', sv, mh)
        # A changed/replaced account must not be dropped automatically.
        AccountService().set_account_active(sv, False, sid)
        rejected(undo.undo_latest, undo.UndoError)
        assert len(undo.history()) == count
        assert query(external, 'SELECT is_disabled FROM sys.server_principals WHERE name=?', sv)[0][0]
        AccountService().delete_account(sv, sid)
        sid = None
        sid = AccountService().create_student_account(sv)
        rejected(undo.undo_latest, undo.UndoError)
        assert len(undo.history()) == count
        assert bytes(query(external, 'SELECT sid FROM sys.server_principals WHERE name=?', sv)[0][0]) == sid
        count = len(undo.history())
        rejected(lambda: grades.save_grades(mh, 1, [(sv, '4'), ('NOTEXIST00', '5')]), DiemServiceError)
        assert len(undo.history()) == count
        assert not query(external, 'SELECT LAN FROM dbo.Diem WHERE MASV=? AND MAMH=?', sv, mh)
        AccountService().delete_account(sv, sid)
        sid = None
        students.delete(sv)
        undo.undo_latest()
        assert query(external, 'SELECT MASV FROM dbo.Sinhvien WHERE MASV=?', sv)
        assert not query(external, 'SELECT name FROM sys.database_principals WHERE name=?', sv)
        undo.undo_latest()
        assert not query(external, 'SELECT MASV FROM dbo.Sinhvien WHERE MASV=?', sv)
        print('PASS: 18 CRUD inverses across six modules')
        # Reconnect destroys stack, not committed business rows.
        assert undo.history()
        auth.login(login, password)
        assert query(session.require_qldsv_connection(), "SELECT OBJECT_ID('tempdb..#UndoStack')")[0][0] is None
        assert not undo.history()
        assert query(external, 'SELECT MALOP FROM dbo.Lop WHERE MALOP=?', lop)
        lecturer_sid = AccountService().create_account('GiangVien', magv=gv, login_name=lecturer_login)
        assert auth.login(lecturer_login, 'Qldsv@123456').role == 'GiangVien'
        grades.save_grades(mh, 1, [(sv2, '6')])
        assert query(external, 'SELECT DIEM FROM dbo.Diem WHERE MASV=? AND MAMH=?', sv2, mh)[0][0] == 6
        assert query(session.require_qldsv_connection(), "SELECT OBJECT_ID('tempdb..#UndoStack')")[0][0] is None
        rejected(undo.history, PermissionError)
        rejected(undo.undo_latest, PermissionError)
        print('PASS: LIFO, snapshots, conflict, concurrent account changes, failed/no-op writes, student guard, grades, isolation and reconnect')
    finally:
        session.clear_session()
        try:
            if sid is not None:
                query(external, 'EXEC dbo.sp_XoaTaiKhoan @LoginName=?,@ExpectedSid=?;', sv, sid)
            if lecturer_sid is not None:
                query(external, 'EXEC dbo.sp_XoaTaiKhoan @LoginName=?,@ExpectedSid=?;', lecturer_login, lecturer_sid)
            if owned_sv:
                query(external, 'DELETE dbo.Diem WHERE MASV=?', sv)
                query(external, "IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name=?) DELETE dbo.Sinhvien WHERE MASV=?", sv, sv)
            if owned_sv2:
                query(external, 'DELETE dbo.Diem WHERE MASV=?', sv2)
                query(external, "IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name=?) DELETE dbo.Sinhvien WHERE MASV=?", sv2, sv2)
            if owned_gv2:
                query(external, 'DELETE dbo.PhanCong WHERE MAGV=?', gv2)
                query(external, 'IF EXISTS (SELECT 1 FROM dbo.Giangvien WHERE MAGV=?) EXEC dbo.sp_XoaGiangVien @MAGV=?;', gv2, gv2)
            if owned_gv:
                query(external, 'DELETE dbo.PhanCong WHERE MAGV=?', gv)
                query(external, 'IF EXISTS (SELECT 1 FROM dbo.Giangvien WHERE MAGV=?) EXEC dbo.sp_XoaGiangVien @MAGV=?;', gv, gv)
            if owned_mh:
                query(external, 'DELETE dbo.Monhoc WHERE MAMH=?', mh)
            if owned_lop:
                query(external, 'DELETE dbo.Lop WHERE MALOP=?', lop)
        finally:
            external.close()


if __name__ == '__main__':
    main()
