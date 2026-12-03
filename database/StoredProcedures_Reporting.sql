/* Scoped reporting. SQL Server 2022; no dynamic SQL or user-supplied identity. */
USE QLDSV;
GO
IF OBJECT_ID(N'dbo.sp_BaoCao',N'P') IS NOT NULL DROP PROCEDURE dbo.sp_BaoCao;
GO
CREATE PROCEDURE dbo.sp_BaoCao
    @Loai varchar(20), @MALOP nchar(8)=NULL, @MAMH nchar(5)=NULL,
    @LAN smallint=1, @MASV nchar(10)=NULL
WITH EXECUTE AS OWNER
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @sid varbinary(85)=SUSER_SID(ORIGINAL_LOGIN()), @uid int, @name sysname, @role sysname;
    IF (SELECT COUNT(*) FROM sys.database_principals WHERE sid=@sid AND type='S' AND authentication_type=1 AND principal_id>4)<>1
        THROW 57001,'Invalid reporting identity.',1;
    SELECT @uid=principal_id,@name=name FROM sys.database_principals WHERE sid=@sid AND type='S' AND authentication_type=1 AND principal_id>4;
    IF (SELECT COUNT(*) FROM sys.database_role_members WHERE member_principal_id=@uid)<>1
        THROW 57001,'Ambiguous reporting role.',1;
    SELECT @role=r.name FROM sys.database_role_members rm
    JOIN sys.database_principals r ON r.principal_id=rm.role_principal_id
    WHERE rm.member_principal_id=@uid AND r.type='R' AND r.is_fixed_role=0
      AND r.owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo');
    IF ISNULL(@role,N'') NOT IN(N'QLDSV_ADMIN',N'QLDSV_GIANGVIEN')
       OR NOT EXISTS(SELECT 1 FROM dbo.Giangvien WHERE MAGV=@name)
        THROW 57001,'Only mapped Admin/Lecturer may use reports.',1;
    IF @Loai IS NULL OR @Loai NOT IN('options','students','exam','subject','transcript','summary')
        THROW 57002,'Invalid report type.',1;
    IF @Loai='options'
    BEGIN
        SELECT l.MALOP,l.TENLOP FROM dbo.Lop l WHERE @role=N'QLDSV_ADMIN'
          OR EXISTS(SELECT 1 FROM dbo.PhanCong p WHERE p.MAGV=@name AND p.MALOP=l.MALOP) ORDER BY l.MALOP;
        SELECT DISTINCT l.MALOP,m.MAMH,m.TENMH FROM dbo.Lop l CROSS JOIN dbo.Monhoc m
        WHERE @role=N'QLDSV_ADMIN' OR EXISTS(SELECT 1 FROM dbo.PhanCong p WHERE p.MAGV=@name AND p.MALOP=l.MALOP AND p.MAMH=m.MAMH)
        ORDER BY l.MALOP,m.MAMH;
        SELECT s.MALOP,s.MASV,CONCAT(s.HO,N' ',s.TEN) AS HOTEN FROM dbo.Sinhvien s
        WHERE s.NGHIHOC=0 AND (@role=N'QLDSV_ADMIN' OR EXISTS(SELECT 1 FROM dbo.PhanCong p WHERE p.MAGV=@name AND p.MALOP=s.MALOP)) ORDER BY s.MASV;
        RETURN;
    END;
    IF @MALOP IS NULL OR NOT EXISTS(SELECT 1 FROM dbo.Lop WHERE MALOP=@MALOP)
        THROW 57002,'Select an existing class.',1;
    IF @role<>N'QLDSV_ADMIN' AND NOT EXISTS(SELECT 1 FROM dbo.PhanCong WHERE MAGV=@name AND MALOP=@MALOP)
        THROW 57003,'Class is outside teaching assignment.',1;
    IF @Loai IN('exam','subject')
    BEGIN
        IF @LAN IS NULL OR @LAN NOT IN(1,2) OR @MAMH IS NULL OR NOT EXISTS(SELECT 1 FROM dbo.Monhoc WHERE MAMH=@MAMH)
            THROW 57002,'Select subject and attempt 1 or 2.',1;
        IF @role<>N'QLDSV_ADMIN' AND NOT EXISTS(SELECT 1 FROM dbo.PhanCong WHERE MAGV=@name AND MALOP=@MALOP AND MAMH=@MAMH)
            THROW 57003,'Subject is outside teaching assignment.',1;
    END;
    IF @Loai='transcript' AND (@MASV IS NULL OR NOT EXISTS(SELECT 1 FROM dbo.Sinhvien WHERE MASV=@MASV AND MALOP=@MALOP AND NGHIHOC=0))
        THROW 57002,'Select an active student in the class.',1;
    SELECT s.MASV,CONCAT(s.HO,N' ',s.TEN) AS HOTEN,s.PHAI,s.NGAYSINH,
           CONVERT(nvarchar(max),s.GHICHU) AS GHICHU INTO #sv
    FROM dbo.Sinhvien s WHERE s.MALOP=@MALOP AND s.NGHIHOC=0
      AND (@Loai<>'transcript' OR s.MASV=@MASV);
    IF @Loai='students'
    BEGIN
        SELECT MASV,HOTEN,PHAI,NGAYSINH,GHICHU FROM #sv ORDER BY MASV;
        RETURN;
    END;
    IF @Loai IN('exam','subject')
    BEGIN
        IF @Loai='exam' AND @LAN=2 AND NOT EXISTS(SELECT 1 FROM #sv s JOIN dbo.Diem d ON d.MASV=s.MASV WHERE d.MAMH=@MAMH AND d.LAN=1)
            THROW 57004,'Attempt 1 has not been entered.',1;
        SELECT s.MASV,s.HOTEN,d.DIEM,CASE WHEN d.MASV IS NULL THEN 0 ELSE 1 END AS DAXEM
        FROM #sv s LEFT JOIN dbo.Diem d ON d.MASV=s.MASV AND d.MAMH=@MAMH AND d.LAN=@LAN
        WHERE @Loai='subject' OR @LAN=1 OR EXISTS(
            SELECT 1 FROM dbo.Diem d1 WHERE d1.MASV=s.MASV AND d1.MAMH=@MAMH AND d1.LAN=1 AND (d1.DIEM IS NULL OR d1.DIEM<5))
        ORDER BY s.MASV;
        RETURN;
    END;
    -- Scope subjects before MAX/weighted average/dynamic columns.
    SELECT m.MAMH,m.TENMH,CONVERT(bigint,m.SoTCLT)+m.SoTCTH AS TINCHI INTO #mh
    FROM dbo.Monhoc m WHERE @role=N'QLDSV_ADMIN' OR EXISTS(
        SELECT 1 FROM dbo.PhanCong p WHERE p.MAGV=@name AND p.MALOP=@MALOP AND p.MAMH=m.MAMH);
    SELECT s.MASV,s.HOTEN,m.MAMH,m.TENMH,m.TINCHI,MAX(d.DIEM) AS DIEM
    FROM #sv s LEFT JOIN #mh m ON 1=1 LEFT JOIN dbo.Diem d ON d.MASV=s.MASV AND d.MAMH=m.MAMH
    WHERE @Loai='summary' OR d.MASV IS NOT NULL
    GROUP BY s.MASV,s.HOTEN,m.MAMH,m.TENMH,m.TINCHI ORDER BY s.MASV,m.MAMH;
END;
GO
GRANT EXECUTE ON OBJECT::dbo.sp_BaoCao TO QLDSV_ADMIN,QLDSV_GIANGVIEN;
DENY EXECUTE ON OBJECT::dbo.sp_BaoCao TO QLDSV_SINHVIEN;
GO
