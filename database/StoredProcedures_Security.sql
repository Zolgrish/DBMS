/* Epics 1.4 SECSP-01..06 / 1.7 PASS-01..05. SQL Server 2022 / compatibility 160; DROP/CREATE.
   Caller context throughout: no EXECUTE AS OWNER, TRUSTWORTHY or shared login.
   nvarchar(max) inputs intentionally prevent silent truncation before checks.
   Errors 52000..52199 are application-facing and never echo passwords/SQL.
   Failed account create/delete mutations roll back the entire transaction,
   including a caller's outer transaction. Self password change uses one ALTER
   LOGIN without a transaction. No business rows are created/deleted here.
*/
USE QLDSV;
GO
IF OBJECT_ID(N'dbo.sp_TaoTaiKhoan', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_TaoTaiKhoan;
GO
CREATE PROCEDURE dbo.sp_TaoTaiKhoan
    @LoginName nvarchar(max),
    @Role nvarchar(max),
    @Password nvarchar(max) = NULL,
    -- Keep the fourth positional parameter stable for legacy callers.
    @CreatedSid varbinary(85) = NULL OUTPUT,
    -- NULL preserves the legacy LoginName = DatabaseUser mapping.
    @DatabaseUser nvarchar(max) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    SET @CreatedSid=NULL;
    IF ISNULL(IS_ROLEMEMBER(N'QLDSV_ADMIN'),-1)<>1
       OR ISNULL(IS_ROLEMEMBER(N'QLDSV_GIANGVIEN'),-1)<>0
       OR ISNULL(IS_ROLEMEMBER(N'QLDSV_SINHVIEN'),-1)<>0
       OR ORIGINAL_LOGIN()<>SUSER_SNAME()
       OR NOT EXISTS (SELECT 1 FROM sys.database_principals
                      WHERE name=USER_NAME() AND type='S' AND authentication_type=1
                        AND sid=SUSER_SID() AND principal_id>4)
       OR (SELECT COUNT(*) FROM sys.database_principals
           WHERE sid=SUSER_SID() AND type='S' AND authentication_type=1 AND principal_id>4)<>1
       OR (SELECT COUNT(*) FROM sys.database_role_members
           WHERE member_principal_id=DATABASE_PRINCIPAL_ID(USER_NAME()))<>1
       OR NOT EXISTS (
           SELECT 1 FROM sys.database_role_members rm
           JOIN sys.database_principals r ON r.principal_id=rm.role_principal_id
           WHERE rm.member_principal_id=DATABASE_PRINCIPAL_ID(USER_NAME())
             AND r.name=N'QLDSV_ADMIN' AND r.type='R'
             AND r.owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo'))
        THROW 52001, 'Only an unambiguous, mapped Admin connection may manage accounts.', 1;
    IF @LoginName IS NULL OR DATALENGTH(@LoginName) NOT BETWEEN 2 AND 256
       OR UNICODE(LEFT(@LoginName,1)) IN (9,10,11,12,13,32,160)
       OR UNICODE(RIGHT(@LoginName,1)) IN (9,10,11,12,13,32,160)
        THROW 52002, 'LoginName must contain 1..128 UTF-16 code units with no surrounding whitespace.', 1;
    DECLARE @Name sysname=CONVERT(sysname,@LoginName), @UserName sysname, @BusinessRole sysname;
    IF @Name IN (N'sa',N'dbo',N'guest',N'public',N'sys',N'INFORMATION_SCHEMA',
                 N'QLDSV_ADMIN',N'QLDSV_SINHVIEN',N'QLDSV_GIANGVIEN',N'QLDSV_ACCOUNT_ADMIN')
       OR @Name LIKE N'##%' OR @Name LIKE N'db[_]%' OR @Name LIKE N'NT %'
        THROW 52002, 'Reserved/system principal names are not allowed.', 1;
    IF @Role IS NULL OR @Role COLLATE Latin1_General_100_BIN2 NOT IN (N'QLDSV_ADMIN',N'QLDSV_GIANGVIEN',N'QLDSV_SINHVIEN')
       OR DATALENGTH(@Role)<>DATALENGTH(RTRIM(@Role))
        THROW 52003, 'Role must be exactly QLDSV_ADMIN, QLDSV_GIANGVIEN or QLDSV_SINHVIEN.', 1;
    IF @DatabaseUser IS NULL
        SET @UserName=@Name;
    ELSE
        SET @UserName=CONVERT(sysname,@DatabaseUser);
    IF DATALENGTH(@UserName)<>20
       OR UNICODE(LEFT(@UserName,1)) IN (9,10,11,12,13,28,29,30,31,32,133,160,5760,8192,8193,8194,8195,8196,8197,8198,8199,8200,8201,8202,8232,8233,8239,8287,12288)
       OR UNICODE(RIGHT(@UserName,1)) IN (9,10,11,12,13,28,29,30,31,32,133,160,5760,8192,8193,8194,8195,8196,8197,8198,8199,8200,8201,8202,8232,8233,8239,8287,12288)
        THROW 52002, 'DatabaseUser must contain exactly 10 UTF-16 code units without surrounding whitespace.', 1;
    SET @BusinessRole=CONVERT(sysname,@Role);
    IF @BusinessRole=N'QLDSV_SINHVIEN'
    BEGIN
        IF @Password IS NOT NULL AND DATALENGTH(@Password)<>0
            THROW 52006, 'Student Password must be NULL/empty; the assignment default is applied by the server.', 1;
        SET @Password=N'123456';
    END
    ELSE
    BEGIN
        IF @Password IS NULL OR DATALENGTH(@Password)=0
            SET @Password=N'Qldsv@123456';
        IF DATALENGTH(@Password) NOT BETWEEN 2 AND 256
            THROW 52006, 'Staff Password must contain 1..128 UTF-16 code units and meet SQL password policy.', 1;
    END;

    DECLARE @sql nvarchar(max), @Error int, @Message nvarchar(2048);
    BEGIN TRY
        BEGIN TRANSACTION;
        IF (SELECT COUNT(*) FROM sys.database_principals
            WHERE name IN (N'QLDSV_ADMIN',N'QLDSV_GIANGVIEN',N'QLDSV_SINHVIEN')
              AND type='R' AND is_fixed_role=0
              AND owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo'))<>3
            THROW 52008, 'Expected business roles are missing or invalid; run Security.sql and resolve drift first.', 1;
        -- Keep the Student entity valid until principal creation commits,
        -- including when the caller holds an enclosing transaction open.
        IF @BusinessRole=N'QLDSV_SINHVIEN'
        BEGIN
            IF DATALENGTH(@UserName)<>20 OR NOT EXISTS (
                SELECT 1 FROM dbo.Sinhvien WITH (UPDLOCK,HOLDLOCK) WHERE MASV=@UserName)
                THROW 52007, 'Student DatabaseUser must be an existing 10-character Sinhvien.MASV.', 1;
        END
        ELSE
        BEGIN
            IF DATALENGTH(@UserName)<>20 OR NOT EXISTS (
                SELECT 1 FROM dbo.Giangvien WITH (UPDLOCK,HOLDLOCK) WHERE MAGV=@UserName)
                THROW 52017, 'Staff DatabaseUser must be an existing 10-character Giangvien.MAGV.', 1;
        END;
        -- Share the account lock with Admin Undo; keep it through the outer commit.
        DECLARE @AccountResource nvarchar(255)=N'QLDSV:Account:'+UPPER(@Name), @AccountLock int;
        EXEC @AccountLock=sys.sp_getapplock @Resource=@AccountResource, @LockMode='Exclusive',
             @LockOwner='Transaction', @LockTimeout=1000;
        IF @AccountLock<0 THROW 52024, 'Account is busy; retry the operation.', 1;
        IF EXISTS (SELECT 1 FROM sys.server_principals WHERE name=@Name)
            THROW 52004, 'Server principal already exists; existing accounts are never repurposed.', 1;
        IF EXISTS (SELECT 1 FROM sys.database_principals WHERE name=@UserName)
            THROW 52005, 'Database principal already exists; no automatic SID remapping is allowed.', 1;
        SET @sql=N'CREATE LOGIN '+QUOTENAME(@Name)+N' WITH PASSWORD=N'''
            +REPLACE(@Password,N'''',N'''''')+N''', DEFAULT_DATABASE=[QLDSV], CHECK_EXPIRATION=OFF, CHECK_POLICY='
            +CASE WHEN @BusinessRole=N'QLDSV_SINHVIEN' THEN N'OFF;' ELSE N'ON;' END;
        EXEC (@sql);
        SET @sql=NULL;
        SET @Password=NULL;
        IF EXISTS (SELECT 1 FROM sys.database_principals WHERE sid=SUSER_SID(@Name))
            THROW 52005, 'Login SID collides with an existing database principal.', 1;
        SET @sql=N'CREATE USER '+QUOTENAME(@UserName)+N' FOR LOGIN '+QUOTENAME(@Name)+N' WITH DEFAULT_SCHEMA=dbo;'
            +N'ALTER ROLE '+QUOTENAME(@BusinessRole)+N' ADD MEMBER '+QUOTENAME(@UserName)+N';';
        EXEC (@sql);
        IF @BusinessRole=N'QLDSV_ADMIN'
        BEGIN
            SET @sql=N'ALTER SERVER ROLE QLDSV_ACCOUNT_ADMIN ADD MEMBER '+QUOTENAME(@Name)+N';'
                +N'ALTER SERVER ROLE dbcreator ADD MEMBER '+QUOTENAME(@Name)+N';';
            EXEC (@sql);
        END;
        -- Return the identity created by this transaction, never a later lookup.
        SET @CreatedSid=SUSER_SID(@Name);
        IF @CreatedSid IS NULL
            THROW 52009, 'Account creation did not produce a SQL Login SID.', 1;
        IF (SELECT COUNT(*) FROM sys.database_principals
            WHERE name IN (N'QLDSV_ADMIN',N'QLDSV_GIANGVIEN',N'QLDSV_SINHVIEN')
              AND type='R' AND is_fixed_role=0
              AND owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo'))<>3
            THROW 52008, 'Expected business roles changed during account creation; operation rolled back.', 1;
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        SET @Error=ERROR_NUMBER();
        SET @CreatedSid=NULL;
        IF @@TRANCOUNT>0 ROLLBACK TRANSACTION;
        SET @Password=NULL;
        SET @sql=NULL;
        IF @Error BETWEEN 52000 AND 52099 THROW;
        SET @Message=N'Account creation rolled back. Check password policy, principal collisions and delegated server permissions. SQL error '+CONVERT(nvarchar(12),@Error)+N'.';
        THROW 52009, @Message, 1;
    END CATCH;
END;
GO
IF OBJECT_ID(N'dbo.sp_XoaTaiKhoan', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_XoaTaiKhoan;
GO
CREATE PROCEDURE dbo.sp_XoaTaiKhoan
    @LoginName nvarchar(max),
    @ExpectedSid varbinary(85) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF ISNULL(IS_ROLEMEMBER(N'QLDSV_ADMIN'),-1)<>1
       OR ISNULL(IS_ROLEMEMBER(N'QLDSV_GIANGVIEN'),-1)<>0
       OR ISNULL(IS_ROLEMEMBER(N'QLDSV_SINHVIEN'),-1)<>0
       OR ORIGINAL_LOGIN()<>SUSER_SNAME()
       OR NOT EXISTS (SELECT 1 FROM sys.database_principals
                      WHERE name=USER_NAME() AND type='S' AND authentication_type=1
                        AND sid=SUSER_SID() AND principal_id>4)
       OR (SELECT COUNT(*) FROM sys.database_principals
           WHERE sid=SUSER_SID() AND type='S' AND authentication_type=1 AND principal_id>4)<>1
       OR (SELECT COUNT(*) FROM sys.database_role_members
           WHERE member_principal_id=DATABASE_PRINCIPAL_ID(USER_NAME()))<>1
       OR NOT EXISTS (
           SELECT 1 FROM sys.database_role_members rm
           JOIN sys.database_principals r ON r.principal_id=rm.role_principal_id
           WHERE rm.member_principal_id=DATABASE_PRINCIPAL_ID(USER_NAME())
             AND r.name=N'QLDSV_ADMIN' AND r.type='R'
             AND r.owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo'))
        THROW 52001, 'Only an unambiguous, mapped Admin connection may manage accounts.', 1;
    IF @LoginName IS NULL OR DATALENGTH(@LoginName) NOT BETWEEN 2 AND 256
       OR UNICODE(LEFT(@LoginName,1)) IN (9,10,11,12,13,32,160)
       OR UNICODE(RIGHT(@LoginName,1)) IN (9,10,11,12,13,32,160)
        THROW 52002, 'LoginName must contain 1..128 UTF-16 code units with no surrounding whitespace.', 1;
    DECLARE @Name sysname=CONVERT(sysname,@LoginName), @UserName sysname, @Sid varbinary(85), @UserId int,
            @LoginId int, @BusinessRole sysname, @sql nvarchar(max), @Error int;
    IF @Name IN (N'sa',N'dbo',N'guest',N'public',N'sys',N'INFORMATION_SCHEMA',
                 N'QLDSV_ADMIN',N'QLDSV_SINHVIEN',N'QLDSV_GIANGVIEN',N'QLDSV_ACCOUNT_ADMIN')
       OR @Name LIKE N'##%' OR @Name LIKE N'db[_]%' OR @Name LIKE N'NT %'
        THROW 52002, 'Reserved/system principal names cannot be deleted.', 1;
    IF @Name=ORIGINAL_LOGIN() OR @Name=SUSER_SNAME()
        THROW 52014, 'Self-delete is forbidden; use a different Admin connection.', 1;
    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @AccountResource nvarchar(255)=N'QLDSV:Account:'+UPPER(@Name), @AccountLock int;
        EXEC @AccountLock=sys.sp_getapplock @Resource=@AccountResource, @LockMode='Exclusive',
             @LockOwner='Transaction', @LockTimeout=1000;
        IF @AccountLock<0 THROW 52024, 'Account is busy; retry the operation.', 1;
        IF (SELECT COUNT(*) FROM sys.database_principals
            WHERE name IN (N'QLDSV_ADMIN',N'QLDSV_GIANGVIEN',N'QLDSV_SINHVIEN')
              AND type='R' AND is_fixed_role=0
              AND owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo'))<>3
            THROW 52008, 'Expected business roles are missing or invalid; run Security.sql and resolve drift first.', 1;
        SELECT @Sid=sid,@LoginId=principal_id FROM sys.server_principals
        WHERE name=@Name AND type='S' AND principal_id<>1;
        IF @Sid IS NULL
            THROW 52010, 'Target must be an existing non-system SQL Login (enabled or disabled).', 1;
        IF @Sid=SUSER_SID()
            THROW 52014, 'Self-delete is forbidden; use a different Admin connection.', 1;
        IF @ExpectedSid IS NULL OR DATALENGTH(@ExpectedSid)=0 OR @Sid<>@ExpectedSid
            THROW 52016, 'Target principal identity changed; deletion refused.', 1;
        IF (SELECT COUNT(*) FROM sys.database_principals
            WHERE type='S' AND authentication_type=1 AND sid=@Sid AND principal_id>4)<>1
            THROW 52011, 'Target Login must map by SID to exactly one QLDSV Database User.', 1;
        SELECT @UserId=principal_id,@UserName=name FROM sys.database_principals
        WHERE type='S' AND authentication_type=1 AND sid=@Sid AND principal_id>4;
        IF (SELECT COUNT(*) FROM sys.database_role_members
            WHERE member_principal_id=@UserId)<>1
           OR NOT EXISTS (SELECT 1 FROM sys.database_role_members rm
                          JOIN sys.database_principals r ON r.principal_id=rm.role_principal_id
                          WHERE rm.member_principal_id=@UserId
                            AND r.name IN (N'QLDSV_ADMIN',N'QLDSV_GIANGVIEN',N'QLDSV_SINHVIEN')
                            AND r.type='R' AND r.is_fixed_role=0
                            AND r.owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo'))
            THROW 52012, 'Target must belong to exactly one business role and no unrelated database roles.', 1;
        SELECT @BusinessRole=r.name FROM sys.database_role_members rm
        JOIN sys.database_principals r ON r.principal_id=rm.role_principal_id
        WHERE rm.member_principal_id=@UserId
          AND r.name IN (N'QLDSV_ADMIN',N'QLDSV_GIANGVIEN',N'QLDSV_SINHVIEN')
          AND r.type='R' AND r.is_fixed_role=0
          AND r.owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo');
        IF DATALENGTH(@UserName)<>20
           OR (@BusinessRole IN (N'QLDSV_ADMIN',N'QLDSV_GIANGVIEN')
               AND NOT EXISTS (SELECT 1 FROM dbo.Giangvien WHERE MAGV=@UserName))
           OR (@BusinessRole=N'QLDSV_SINHVIEN'
               AND NOT EXISTS (SELECT 1 FROM dbo.Sinhvien WHERE MASV=@UserName))
            THROW 52011, 'Target Database User must identify an existing MAGV or MASV for its business role.', 1;
        IF EXISTS (SELECT 1 FROM sys.databases WHERE owner_sid=@Sid)
           OR EXISTS (SELECT 1 FROM sys.schemas WHERE principal_id=@UserId)
           OR EXISTS (SELECT 1 FROM sys.objects WHERE principal_id=@UserId)
           OR EXISTS (SELECT 1 FROM sys.database_principals WHERE owning_principal_id=@UserId)
           OR EXISTS (SELECT 1 FROM sys.server_principals WHERE owning_principal_id=@LoginId)
            THROW 52013, 'Target owns a database, schema, object or role; resolve ownership explicitly first.', 1;
        IF EXISTS (SELECT 1 FROM sys.server_role_members rm
                   JOIN sys.server_principals r ON r.principal_id=rm.role_principal_id
                   WHERE rm.member_principal_id=@LoginId
                     AND (@BusinessRole<>N'QLDSV_ADMIN' OR r.name NOT IN (N'QLDSV_ACCOUNT_ADMIN',N'dbcreator')))
           OR (@BusinessRole=N'QLDSV_ADMIN' AND
               (NOT EXISTS (SELECT 1 FROM sys.server_role_members WHERE member_principal_id=@LoginId AND role_principal_id=SUSER_ID(N'QLDSV_ACCOUNT_ADMIN'))
                OR NOT EXISTS (SELECT 1 FROM sys.server_role_members WHERE member_principal_id=@LoginId AND role_principal_id=SUSER_ID(N'dbcreator'))))
            THROW 52012, 'Target server-role memberships do not match a managed application account.', 1;
        IF @BusinessRole=N'QLDSV_ADMIN'
        BEGIN
            SET @sql=N'ALTER SERVER ROLE QLDSV_ACCOUNT_ADMIN DROP MEMBER '+QUOTENAME(@Name)+N';'
                +N'ALTER SERVER ROLE dbcreator DROP MEMBER '+QUOTENAME(@Name)+N';';
            EXEC (@sql);
        END;
        SET @sql=N'IF NOT EXISTS (SELECT 1 FROM sys.database_principals '
            +N'WHERE name=@UserName AND type=''S'' AND authentication_type=1 AND sid=@Sid AND principal_id>4) '
            +N'THROW 52016, ''Target principal identity changed; deletion refused.'', 1; '
            +N'ALTER ROLE '+QUOTENAME(@BusinessRole)+N' DROP MEMBER '+QUOTENAME(@UserName)+N';'
            +N'DROP USER '+QUOTENAME(@UserName)+N';'
            -- Always recheck the captured Login SID; a mismatch rolls back User/role changes too.
            +N'IF SUSER_SID(@Name) IS NULL OR SUSER_SID(@Name)<>@Sid '
            +N'THROW 52016, ''Target principal identity changed; deletion refused.'', 1; '
            +N'DROP LOGIN '+QUOTENAME(@Name)+N';';
        EXEC sys.sp_executesql @sql, N'@Name sysname, @UserName sysname, @Sid varbinary(85)',
            @Name=@Name, @UserName=@UserName, @Sid=@Sid;
        IF (SELECT COUNT(*) FROM sys.database_principals
            WHERE name IN (N'QLDSV_ADMIN',N'QLDSV_GIANGVIEN',N'QLDSV_SINHVIEN')
              AND type='R' AND is_fixed_role=0
              AND owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo'))<>3
            THROW 52008, 'Expected business roles changed during account deletion; operation rolled back.', 1;
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        SET @Error=ERROR_NUMBER();
        IF @@TRANCOUNT>0 ROLLBACK TRANSACTION;
        SET @sql=NULL;
        IF @Error BETWEEN 52000 AND 52099 THROW;
        IF @Error=15434
            THROW 52015, 'Account deletion rolled back: target Login has an active session. Close its sessions and retry; no session was killed.', 1;
        THROW 52015, 'Account deletion rolled back. Check active sessions, ownership and delegated server permissions.', 1;
    END CATCH;
END;
GO
IF OBJECT_ID(N'dbo.sp_KhoaMoTaiKhoan', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_KhoaMoTaiKhoan;
GO
CREATE PROCEDURE dbo.sp_KhoaMoTaiKhoan
    @LoginName nvarchar(max),
    @Disable bit,
    @ExpectedSid varbinary(85) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF ISNULL(IS_ROLEMEMBER(N'QLDSV_ADMIN'),-1)<>1
       OR ISNULL(IS_ROLEMEMBER(N'QLDSV_GIANGVIEN'),-1)<>0
       OR ISNULL(IS_ROLEMEMBER(N'QLDSV_SINHVIEN'),-1)<>0
       OR ORIGINAL_LOGIN()<>SUSER_SNAME()
       OR NOT EXISTS (SELECT 1 FROM sys.database_principals
                      WHERE name=USER_NAME() AND type='S' AND authentication_type=1
                        AND sid=SUSER_SID() AND principal_id>4)
       OR (SELECT COUNT(*) FROM sys.database_principals
           WHERE sid=SUSER_SID() AND type='S' AND authentication_type=1 AND principal_id>4)<>1
       OR (SELECT COUNT(*) FROM sys.database_role_members
           WHERE member_principal_id=DATABASE_PRINCIPAL_ID(USER_NAME()))<>1
       OR NOT EXISTS (
           SELECT 1 FROM sys.database_role_members rm
           JOIN sys.database_principals r ON r.principal_id=rm.role_principal_id
           WHERE rm.member_principal_id=DATABASE_PRINCIPAL_ID(USER_NAME())
             AND r.name=N'QLDSV_ADMIN' AND r.type='R'
             AND r.owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo'))
        THROW 52001, 'Only an unambiguous, mapped Admin connection may manage accounts.', 1;
    IF @LoginName IS NULL OR DATALENGTH(@LoginName) NOT BETWEEN 2 AND 256
       OR UNICODE(LEFT(@LoginName,1)) IN (9,10,11,12,13,32,160)
       OR UNICODE(RIGHT(@LoginName,1)) IN (9,10,11,12,13,32,160)
        THROW 52002, 'LoginName must contain 1..128 UTF-16 code units with no surrounding whitespace.', 1;
    IF @Disable IS NULL
        THROW 52019, 'Requested account status is invalid.', 1;

    DECLARE @Name sysname=CONVERT(sysname,@LoginName), @UserName sysname, @Sid varbinary(85),
            @UserId int, @LoginId int, @BusinessRole sysname, @sql nvarchar(max), @Error int;
    IF @Name IN (N'sa',N'dbo',N'guest',N'public',N'sys',N'INFORMATION_SCHEMA',
                 N'QLDSV_ADMIN',N'QLDSV_SINHVIEN',N'QLDSV_GIANGVIEN',N'QLDSV_ACCOUNT_ADMIN')
       OR @Name LIKE N'##%' OR @Name LIKE N'db[_]%' OR @Name LIKE N'NT %'
        THROW 52002, 'Reserved/system principal names cannot be enabled or disabled.', 1;
    IF @Name=ORIGINAL_LOGIN() OR @Name=SUSER_SNAME()
        THROW 52018, 'Changing the current Login status is forbidden; use another Admin connection.', 1;

    BEGIN TRY
        BEGIN TRANSACTION;
        DECLARE @AccountResource nvarchar(255)=N'QLDSV:Account:'+UPPER(@Name), @AccountLock int;
        EXEC @AccountLock=sys.sp_getapplock @Resource=@AccountResource, @LockMode='Exclusive',
             @LockOwner='Transaction', @LockTimeout=1000;
        IF @AccountLock<0 THROW 52024, 'Account is busy; retry the operation.', 1;
        IF (SELECT COUNT(*) FROM sys.database_principals
            WHERE name IN (N'QLDSV_ADMIN',N'QLDSV_GIANGVIEN',N'QLDSV_SINHVIEN')
              AND type='R' AND is_fixed_role=0
              AND owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo'))<>3
            THROW 52008, 'Expected business roles are missing or invalid; run Security.sql and resolve drift first.', 1;
        SELECT @Sid=sid,@LoginId=principal_id FROM sys.server_principals
        WHERE name=@Name AND type='S' AND principal_id<>1;
        IF @Sid IS NULL
            THROW 52010, 'Target must be an existing non-system SQL Login.', 1;
        IF @Sid=SUSER_SID()
            THROW 52018, 'Changing the current Login status is forbidden; use another Admin connection.', 1;
        IF @ExpectedSid IS NULL OR DATALENGTH(@ExpectedSid)=0 OR @Sid<>@ExpectedSid
            THROW 52016, 'Target principal identity changed; status update refused.', 1;
        IF (SELECT COUNT(*) FROM sys.database_principals
            WHERE type='S' AND authentication_type=1 AND sid=@Sid AND principal_id>4)<>1
            THROW 52011, 'Target Login must map by SID to exactly one QLDSV Database User.', 1;
        SELECT @UserId=principal_id,@UserName=name FROM sys.database_principals
        WHERE type='S' AND authentication_type=1 AND sid=@Sid AND principal_id>4;
        IF (SELECT COUNT(*) FROM sys.database_role_members
            WHERE member_principal_id=@UserId)<>1
           OR NOT EXISTS (SELECT 1 FROM sys.database_role_members rm
                          JOIN sys.database_principals r ON r.principal_id=rm.role_principal_id
                          WHERE rm.member_principal_id=@UserId
                            AND r.name IN (N'QLDSV_ADMIN',N'QLDSV_GIANGVIEN',N'QLDSV_SINHVIEN')
                            AND r.type='R' AND r.is_fixed_role=0
                            AND r.owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo'))
            THROW 52012, 'Target must belong to exactly one business role and no unrelated database roles.', 1;
        SELECT @BusinessRole=r.name FROM sys.database_role_members rm
        JOIN sys.database_principals r ON r.principal_id=rm.role_principal_id
        WHERE rm.member_principal_id=@UserId
          AND r.name IN (N'QLDSV_ADMIN',N'QLDSV_GIANGVIEN',N'QLDSV_SINHVIEN')
          AND r.type='R' AND r.is_fixed_role=0
          AND r.owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo');
        IF DATALENGTH(@UserName)<>20
           OR (@BusinessRole IN (N'QLDSV_ADMIN',N'QLDSV_GIANGVIEN')
               AND NOT EXISTS (SELECT 1 FROM dbo.Giangvien WHERE MAGV=@UserName))
           OR (@BusinessRole=N'QLDSV_SINHVIEN'
               AND NOT EXISTS (SELECT 1 FROM dbo.Sinhvien WHERE MASV=@UserName))
            THROW 52011, 'Target Database User must identify an existing MAGV or MASV for its business role.', 1;
        IF EXISTS (SELECT 1 FROM sys.server_role_members rm
                   JOIN sys.server_principals r ON r.principal_id=rm.role_principal_id
                   WHERE rm.member_principal_id=@LoginId
                     AND (@BusinessRole<>N'QLDSV_ADMIN' OR r.name NOT IN (N'QLDSV_ACCOUNT_ADMIN',N'dbcreator')))
           OR (@BusinessRole=N'QLDSV_ADMIN' AND
               (NOT EXISTS (SELECT 1 FROM sys.server_role_members WHERE member_principal_id=@LoginId AND role_principal_id=SUSER_ID(N'QLDSV_ACCOUNT_ADMIN'))
                OR NOT EXISTS (SELECT 1 FROM sys.server_role_members WHERE member_principal_id=@LoginId AND role_principal_id=SUSER_ID(N'dbcreator'))))
            THROW 52012, 'Target server-role memberships do not match a managed application account.', 1;

        SET @sql=N'IF SUSER_SID(@Name) IS NULL OR SUSER_SID(@Name)<>@Sid '
            +N'THROW 52016, ''Target principal identity changed; status update refused.'', 1; '
            +N'ALTER LOGIN '+QUOTENAME(@Name)+CASE WHEN @Disable=1 THEN N' DISABLE;' ELSE N' ENABLE;' END;
        EXEC sys.sp_executesql @sql, N'@Name sysname, @Sid varbinary(85)', @Name=@Name, @Sid=@Sid;
        IF SUSER_SID(@Name) IS NULL OR SUSER_SID(@Name)<>@Sid
           OR NOT EXISTS (SELECT 1 FROM sys.database_principals
                          WHERE principal_id=@UserId AND name=@UserName AND sid=@Sid
                            AND type='S' AND authentication_type=1)
            THROW 52016, 'Target principal identity changed; status update refused.', 1;
        IF NOT EXISTS (SELECT 1 FROM sys.sql_logins WHERE principal_id=@LoginId AND is_disabled=@Disable)
            THROW 52019, 'SQL Login status did not change to the requested value.', 1;
        IF (SELECT COUNT(*) FROM sys.database_principals
            WHERE name IN (N'QLDSV_ADMIN',N'QLDSV_GIANGVIEN',N'QLDSV_SINHVIEN')
              AND type='R' AND is_fixed_role=0
              AND owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo'))<>3
            THROW 52008, 'Expected business roles changed during account status update; operation rolled back.', 1;
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        SET @Error=ERROR_NUMBER();
        IF @@TRANCOUNT>0 ROLLBACK TRANSACTION;
        SET @sql=NULL;
        IF @Error BETWEEN 52000 AND 52099 THROW;
        THROW 52019, 'Account status update rolled back.', 1;
    END CATCH;
END;
GO
IF OBJECT_ID(N'dbo.sp_ThongTinDangNhap', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_ThongTinDangNhap;
GO
CREATE PROCEDURE dbo.sp_ThongTinDangNhap
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Login sysname=SUSER_SNAME(), @User sysname=USER_NAME(),
            @Admin int=ISNULL(IS_ROLEMEMBER(N'QLDSV_ADMIN'),-1),
            @Lecturer int=ISNULL(IS_ROLEMEMBER(N'QLDSV_GIANGVIEN'),-1),
            @Student int=ISNULL(IS_ROLEMEMBER(N'QLDSV_SINHVIEN'),-1);
    IF @Login IS NULL OR @User IS NULL OR ORIGINAL_LOGIN() IS NULL OR @Login<>ORIGINAL_LOGIN()
       OR NOT EXISTS (SELECT 1 FROM sys.server_principals
                      WHERE name=@Login AND type='S' AND principal_id<>1 AND sid=SUSER_SID())
       OR (SELECT COUNT(*) FROM sys.database_principals
           WHERE type='S' AND authentication_type=1 AND sid=SUSER_SID() AND principal_id>4)<>1
       OR NOT EXISTS (SELECT 1 FROM sys.database_principals
                      WHERE name=@User AND type='S' AND authentication_type=1 AND sid=SUSER_SID() AND principal_id>4)
        THROW 52020, 'Invalid real SQL Login/Database User mapping.', 1;
    IF @Admin NOT IN (0,1) OR @Lecturer NOT IN (0,1) OR @Student NOT IN (0,1)
       OR @Admin+@Lecturer+@Student<>1
        THROW 52021, 'Identity must resolve to exactly one of three business roles; missing, NULL or multiple membership is invalid.', 1;
    DECLARE @BusinessRole sysname;
    SET @BusinessRole = CASE
        WHEN @Admin=1 THEN N'QLDSV_ADMIN'
        WHEN @Lecturer=1 THEN N'QLDSV_GIANGVIEN'
        ELSE N'QLDSV_SINHVIEN'
    END;
    IF (SELECT COUNT(*) FROM sys.database_role_members
        WHERE member_principal_id=DATABASE_PRINCIPAL_ID(@User))<>1
       OR NOT EXISTS (
           SELECT 1 FROM sys.database_role_members rm
           JOIN sys.database_principals r ON r.principal_id=rm.role_principal_id
           WHERE rm.member_principal_id=DATABASE_PRINCIPAL_ID(@User)
             AND r.name=@BusinessRole AND r.type='R'
             AND r.owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo'))
        THROW 52021, 'Identity must belong directly to exactly one database role, matching its business role.', 1;
    IF DATALENGTH(@User)<>20
       OR ((@Admin=1 OR @Lecturer=1) AND NOT EXISTS (SELECT 1 FROM dbo.Giangvien WHERE MAGV=@User))
       OR (@Student=1 AND NOT EXISTS (SELECT 1 FROM dbo.Sinhvien WHERE MASV=@User))
        THROW 52020, 'Database User must identify an existing MAGV for staff or MASV for Student.', 1;
    SELECT @Login AS LoginName, @User AS DatabaseUser,
           @BusinessRole AS RoleName;
END;
GO
IF OBJECT_ID(N'dbo.sp_DoiMatKhau', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_DoiMatKhau;
GO
CREATE PROCEDURE dbo.sp_DoiMatKhau
    @OldPassword nvarchar(max),
    @NewPassword nvarchar(max)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Login sysname=SUSER_SNAME(), @User sysname=USER_NAME(),
            @Admin int=ISNULL(IS_ROLEMEMBER(N'QLDSV_ADMIN'),-1),
            @Lecturer int=ISNULL(IS_ROLEMEMBER(N'QLDSV_GIANGVIEN'),-1),
            @Student int=ISNULL(IS_ROLEMEMBER(N'QLDSV_SINHVIEN'),-1),
            @BusinessRole sysname, @sql nvarchar(max), @Error int;
    DECLARE @AccountResource nvarchar(255)=N'QLDSV:Account:'+UPPER(@Login), @AccountLock int=-999;
    BEGIN TRY
        -- Same runtime mapping/entity/direct-membership rules as login.
        -- Reject impersonation, contained/system users and stale SID mappings.
        IF @Login IS NULL OR @User IS NULL OR ORIGINAL_LOGIN() IS NULL
           OR @Login<>ORIGINAL_LOGIN()
           OR (SELECT COUNT(*) FROM sys.database_principals
               WHERE type='S' AND authentication_type=1 AND sid=SUSER_SID() AND principal_id>4)<>1
           OR NOT EXISTS (
               SELECT 1 FROM sys.server_principals sp
               JOIN sys.database_principals dp ON dp.sid=sp.sid
               WHERE sp.name=@Login AND sp.type='S' AND sp.principal_id<>1
                 AND sp.sid=SUSER_SID() AND dp.name=@User AND dp.type='S'
                 AND dp.authentication_type=1 AND dp.principal_id>4)
            THROW 52101, 'Invalid current SQL Login/User identity. Sign in again.', 1;
        IF @Admin NOT IN (0,1) OR @Lecturer NOT IN (0,1) OR @Student NOT IN (0,1)
           OR @Admin+@Lecturer+@Student<>1
            THROW 52101, 'Current identity must resolve to one business role. Sign in again.', 1;
        SET @BusinessRole=CASE WHEN @Admin=1 THEN N'QLDSV_ADMIN'
                              WHEN @Lecturer=1 THEN N'QLDSV_GIANGVIEN'
                              ELSE N'QLDSV_SINHVIEN' END;
        IF (SELECT COUNT(*) FROM sys.database_role_members
            WHERE member_principal_id=DATABASE_PRINCIPAL_ID(@User))<>1
           OR NOT EXISTS (
               SELECT 1 FROM sys.database_role_members rm
               JOIN sys.database_principals r ON r.principal_id=rm.role_principal_id
               WHERE rm.member_principal_id=DATABASE_PRINCIPAL_ID(@User)
                 AND r.name=@BusinessRole AND r.type='R'
                 AND r.owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo'))
            THROW 52101, 'Current identity must have exactly one direct business role. Sign in again.', 1;
        IF DATALENGTH(@User)<>20
           OR ((@Admin=1 OR @Lecturer=1) AND NOT EXISTS (SELECT 1 FROM dbo.Giangvien WHERE MAGV=@User))
           OR (@Student=1 AND NOT EXISTS (SELECT 1 FROM dbo.Sinhvien WHERE MASV=@User))
            THROW 52101, 'Current SQL User must identify an existing staff or Student entity. Sign in again.', 1;
        -- DATALENGTH preserves trailing spaces and counts UTF-16 code units.
        IF @OldPassword IS NULL OR DATALENGTH(@OldPassword) NOT BETWEEN 2 AND 256
            THROW 52102, 'Current password rejected.', 1;
        IF @NewPassword IS NULL OR DATALENGTH(@NewPassword) NOT BETWEEN 2 AND 256
            THROW 52103, 'New password rejected by SQL Server password requirements.', 1;
        -- Session ownership preserves the existing single-statement password change.
        EXEC @AccountLock=sys.sp_getapplock @Resource=@AccountResource, @LockMode='Exclusive',
             @LockOwner='Session', @LockTimeout=1000;
        IF @AccountLock<0 THROW 52104, 'Account is busy; retry the operation.', 1;
        -- One self-change statement, including OLD_PASSWORD even for Admin.
        -- No transaction, policy change, elevation or password-reset branch.
        SET @sql=N'ALTER LOGIN '+QUOTENAME(@Login)+N' WITH PASSWORD = N'''
            +REPLACE(@NewPassword,N'''',N'''''')+N''' OLD_PASSWORD = N'''
            +REPLACE(@OldPassword,N'''',N'''''')+N''';';
        SET @OldPassword=NULL;
        SET @NewPassword=NULL;
        EXEC (@sql);
        SET @sql=NULL;
        EXEC sys.sp_releaseapplock @Resource=@AccountResource, @LockOwner='Session';
        SET @AccountLock=-999;
    END TRY
    BEGIN CATCH
        SET @Error=ERROR_NUMBER();
        SET @OldPassword=NULL;
        SET @NewPassword=NULL;
        SET @sql=NULL;
        IF @AccountLock>=0
            EXEC sys.sp_releaseapplock @Resource=@AccountResource, @LockOwner='Session';
        IF @Error IN (52101,52102,52103,52104) THROW;
        -- 15151 is ambiguous until the identity preflight above has passed.
        IF @Error=15151
            THROW 52102, 'Current password or self-change rejected.', 1;
        IF @Error BETWEEN 15114 AND 15119
            THROW 52103, 'New password rejected by SQL Server password policy or history.', 1;
        -- Lockout (15113), unexpected validation (15120) and unknown failures.
        THROW 52104, 'SQL Server password change failed.', 1;
    END CATCH;
END;
GO
IF OBJECT_ID(N'dbo.sp_SinhVien_XemDiem', N'P') IS NOT NULL
    DROP PROCEDURE dbo.sp_SinhVien_XemDiem;
GO
CREATE PROCEDURE dbo.sp_SinhVien_XemDiem
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Student sysname=USER_NAME(), @Login sysname=SUSER_SNAME();
    IF ISNULL(IS_ROLEMEMBER(N'QLDSV_SINHVIEN'),-1)<>1 OR ISNULL(IS_ROLEMEMBER(N'QLDSV_ADMIN'),-1)<>0
       OR ISNULL(IS_ROLEMEMBER(N'QLDSV_GIANGVIEN'),-1)<>0
       OR @Login IS NULL OR ORIGINAL_LOGIN() IS NULL OR @Login<>ORIGINAL_LOGIN()
       OR NOT EXISTS (SELECT 1 FROM sys.server_principals
                      WHERE name=@Login AND type='S' AND principal_id<>1 AND sid=SUSER_SID())
       OR (SELECT COUNT(*) FROM sys.database_principals
           WHERE type='S' AND authentication_type=1 AND sid=SUSER_SID() AND principal_id>4)<>1
       OR NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name=@Student AND type='S'
                      AND authentication_type=1 AND sid=SUSER_SID() AND principal_id>4)
       OR (SELECT COUNT(*) FROM sys.database_role_members
           WHERE member_principal_id=DATABASE_PRINCIPAL_ID(@Student))<>1
       OR NOT EXISTS (
           SELECT 1 FROM sys.database_role_members rm
           JOIN sys.database_principals r ON r.principal_id=rm.role_principal_id
           WHERE rm.member_principal_id=DATABASE_PRINCIPAL_ID(@Student)
             AND r.name=N'QLDSV_SINHVIEN' AND r.type='R'
             AND r.owning_principal_id=DATABASE_PRINCIPAL_ID(N'dbo'))
        THROW 52022, 'Only an unambiguous, mapped Student connection may view its own exam attempts.', 1;
    IF DATALENGTH(@Student)<>20 OR NOT EXISTS (SELECT 1 FROM dbo.Sinhvien WHERE MASV=@Student)
        THROW 52023, 'Database User does not identify a real Sinhvien.MASV.', 1;
    -- Static, same-owner ownership chain crosses Student's dbo data DENY.
    -- Raw attempts only; no final-score aggregation or absence convention.
    SELECT d.MAMH,m.TENMH,(m.SoTCLT+m.SoTCTH) AS TINCHI,d.LAN,d.DIEM
    FROM dbo.Diem d JOIN dbo.Monhoc m ON m.MAMH=d.MAMH
    JOIN dbo.Sinhvien s ON s.MASV=d.MASV
    WHERE d.MASV=@Student AND s.NGHIHOC=0
    ORDER BY d.MAMH,d.LAN;
END;
GO
GRANT EXECUTE ON OBJECT::dbo.sp_TaoTaiKhoan TO QLDSV_ADMIN;
GRANT EXECUTE ON OBJECT::dbo.sp_XoaTaiKhoan TO QLDSV_ADMIN;
GRANT EXECUTE ON OBJECT::dbo.sp_KhoaMoTaiKhoan TO QLDSV_ADMIN;
GRANT EXECUTE ON OBJECT::dbo.sp_ThongTinDangNhap TO QLDSV_ADMIN;
DENY EXECUTE ON OBJECT::dbo.sp_TaoTaiKhoan TO QLDSV_GIANGVIEN;
DENY EXECUTE ON OBJECT::dbo.sp_XoaTaiKhoan TO QLDSV_GIANGVIEN;
DENY EXECUTE ON OBJECT::dbo.sp_KhoaMoTaiKhoan TO QLDSV_GIANGVIEN;
DENY EXECUTE ON OBJECT::dbo.sp_SinhVien_XemDiem TO QLDSV_GIANGVIEN;
GRANT EXECUTE ON OBJECT::dbo.sp_ThongTinDangNhap TO QLDSV_GIANGVIEN;
DENY EXECUTE ON OBJECT::dbo.sp_TaoTaiKhoan TO QLDSV_SINHVIEN;
DENY EXECUTE ON OBJECT::dbo.sp_XoaTaiKhoan TO QLDSV_SINHVIEN;
DENY EXECUTE ON OBJECT::dbo.sp_KhoaMoTaiKhoan TO QLDSV_SINHVIEN;
GRANT EXECUTE ON OBJECT::dbo.sp_ThongTinDangNhap TO QLDSV_SINHVIEN;
GRANT EXECUTE ON OBJECT::dbo.sp_SinhVien_XemDiem TO QLDSV_SINHVIEN;
GRANT EXECUTE ON OBJECT::dbo.sp_DoiMatKhau TO QLDSV_ADMIN;
GRANT EXECUTE ON OBJECT::dbo.sp_DoiMatKhau TO QLDSV_GIANGVIEN;
GRANT EXECUTE ON OBJECT::dbo.sp_DoiMatKhau TO QLDSV_SINHVIEN;
PRINT N'Epics 1.4/1.7: security procedures and object permissions installed (SECSP-01..06, PASS-01..05).';
GO
