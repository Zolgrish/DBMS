"""Reporting data is filtered by SQL before it reaches Python."""
from app.utils import session


class ReportingRepository:
    def fetch(self, kind, malop=None, mamh=None, lan=1, masv=None):
        with session.qldsv_cursor() as cursor:
            cursor.execute('EXEC dbo.sp_BaoCao @Loai=?,@MALOP=?,@MAMH=?,@LAN=?,@MASV=?;', kind, malop, mamh, lan, masv)
            sets = []
            while True:
                if cursor.description:
                    sets.append([tuple(r) for r in cursor.fetchall()])
                if not cursor.nextset():
                    break
        return sets
