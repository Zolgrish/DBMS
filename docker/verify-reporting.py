"""Real Admin/Lecturer/Student checks on owned reporting fixtures only."""
import os
from pathlib import Path
import secrets
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.config.database import open_sql_connection
from app.services.auth_service import AuthService
from app.services.reporting_service import ReportingService, ReportingError
from app.utils import session


def query(c, sql, *args):
    cur=c.cursor()
    try:
        cur.execute(sql,*args)
        result=[]
        while True:
            if cur.description:
                result=cur.fetchall()
            if not cur.nextset(): return result
    finally: cur.close()


def main():
    admin=os.getenv('QLDSV_ADMIN_LOGIN','GV00000001')
    password=os.environ['QLDSV_ADMIN_PASSWORD']
    c=open_sql_connection(admin,password)
    tag=secrets.token_hex(5).upper()
    cl='R'+tag[:7]; gv='G'+tag[:9]; sv='S'+tag[:9]; retired='X'+tag[:9]
    courses=['R'+tag[:3]+str(i) for i in range(3)]
    lecturer='rpt_gv_'+tag; student='rpt_sv_'+tag
    owned=False; sids={}
    try:
        query(c,'BEGIN TRANSACTION;')
        query(c,'INSERT dbo.Lop VALUES(?,?);',cl,'Report '+tag)
        query(c,'INSERT dbo.Giangvien(MAGV,HO,TEN,PHAI) VALUES(?,?,?,1);',gv,'Report','Test')
        for code,credit in zip(courses,[3,2,4]):
            query(c,'INSERT dbo.Monhoc VALUES(?,?,?,0);',code,'Report '+code,credit)
        for who,drop in [(sv,0),(retired,1)]:
            query(c,'INSERT dbo.Sinhvien(MASV,HO,TEN,MALOP,PHAI,NGHIHOC) VALUES(?,?,?,?,1,?);',who,'Report','Student',cl,drop)
        for code in courses[:2]:
            query(c,'INSERT dbo.PhanCong VALUES(?,?,?);',gv,cl,code)
        for who,role,login in [(sv,'QLDSV_SINHVIEN',student),(gv,'QLDSV_GIANGVIEN',lecturer)]:
            sid=query(c,'DECLARE @s varbinary(85); EXEC dbo.sp_TaoTaiKhoan @LoginName=?,@DatabaseUser=?,@Role=?,@CreatedSid=@s OUTPUT; SELECT @s;',login,who,role)[0][0]
            sids[login]=bytes(sid)
        for who,code,attempt,value in [(sv,courses[0],1,4),(sv,courses[0],2,8),(sv,courses[1],1,6),(sv,courses[2],1,10),(retired,courses[0],1,10)]:
            query(c,'INSERT dbo.Diem VALUES(?,?,?,?);',who,code,attempt,value)
        query(c,'COMMIT TRANSACTION;'); owned=True
        svc=ReportingService()
        for login,pw,ncols,avg in [(admin,password,6,'8.44'),(lecturer,'Qldsv@123456',5,'7.20')]:
            AuthService().login(login,pw)
            options=svc.options()
            assert any(str(r[0]).strip()==cl for r in options[0])
            kwargs=dict(class_name='Report test',subject_name='Test subject')
            r=svc.build('students',cl,**kwargs); assert len(r.rows)==1 and r.rows[0][1]==sv
            r=svc.build('exam',cl,courses[0],2,**kwargs); assert len(r.rows)==1
            r=svc.build('subject',cl,courses[0],1,**kwargs); assert r.rows[0][-1]=='4'
            r=svc.build('transcript',cl,masv=sv,**kwargs); assert 'ĐTB: '+avg in r.footer
            r=svc.build('summary',cl,**kwargs)
            expected_columns = 3 + sum(str(row[0]).strip()==cl for row in options[1])
            assert len(r.rows)==1 and len(r.headers)==expected_columns
            print('PASS '+login+': all five reports, active-only, exact attempt, MAX, weighted average, dynamic columns',flush=True)
            if login==lecturer:
                try: svc.build('subject',cl,courses[2])
                except ReportingError: pass
                else: raise AssertionError('Outside assignment report allowed')
                assert all(str(r[1]).strip()!=courses[2] for r in options[1] if str(r[0]).strip()==cl)
                print('PASS lecturer scope filtered before aggregate and subject discovery',flush=True)
        AuthService().login(student,'123456')
        try: svc.options()
        except PermissionError: pass
        else: raise AssertionError('Student report service allowed')
        try: query(session.require_qldsv_connection(),"EXEC dbo.sp_BaoCao @Loai='summary',@MALOP=?;",cl)
        except Exception as error:
            assert '229' in str(error), 'Expected SQL permission denial'
        else: raise AssertionError('Student SQL report allowed')
        print('PASS Student reports denied at service and SQL boundaries',flush=True)
    finally:
        session.clear_session()
        query(c,'IF @@TRANCOUNT>0 ROLLBACK;')
        if owned:
            for login,sid in sids.items():
                query(c,'EXEC dbo.sp_XoaTaiKhoan @LoginName=?,@ExpectedSid=?;',login,sid)
            query(c,'DELETE dbo.Diem WHERE MASV IN(?,?);',sv,retired)
            query(c,'DELETE dbo.PhanCong WHERE MAGV=?;',gv)
            query(c,'DELETE dbo.Sinhvien WHERE MASV IN(?,?);',sv,retired)
            query(c,'EXEC dbo.sp_XoaGiangVien @MAGV=?;',gv)
            for code in courses: query(c,'DELETE dbo.Monhoc WHERE MAMH=?;',code)
            query(c,'DELETE dbo.Lop WHERE MALOP=?;',cl)
            print('PASS owned reporting fixtures cleaned',flush=True)
        c.close()


if __name__=='__main__':
    try: main()
    except Exception as error:
        print('FAIL reporting verifier: '+type(error).__name__,file=sys.stderr)
        raise SystemExit(1) from None
