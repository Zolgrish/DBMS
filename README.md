# QLDSV — Student Grade Management Desktop Application

QLDSV is a Python/PySide6 desktop application for managing students, lecturers, classes, subjects, teaching assignments, grades, reports, SQL accounts, and database backup/restore operations.

The development database runs on SQL Server 2022 in Docker so every developer can reproduce the same schema, stored procedures, security model, and seed data locally.

## Key Architecture

QLDSV uses SQL Server principals directly for authentication and authorization.

```text
Login form
  -> SQL Server Login
  -> QLDSV Database User
  -> exactly one business Database Role
       - QLDSV_ADMIN
       - QLDSV_GIANGVIEN
       - QLDSV_SINHVIEN
  -> GRANT / DENY / EXECUTE permissions
```

The application does **not** use `dbo.TaiKhoan` as the source of authentication or role information.

Important identity rules:

- `LoginName` is the server-level SQL Login.
- `DatabaseUser` is the database-level identity inside `QLDSV`.
- The two names may be different and are mapped by SQL Server SID.
- Admin and Lecturer database users are backed by an existing `Giangvien.MAGV`.
- Student database users are backed by an existing `Sinhvien.MASV`.
- Every application database user must belong to exactly one business role.
- UI visibility is only a usability layer; SQL Server permissions remain the security boundary.

## Main Features

### Admin

- Manage classes.
- Manage students.
- Manage lecturers.
- Manage subjects.
- Manage teaching assignments (`PhanCong`).
- Manage SQL Login/User/Role accounts.
- Enter, edit, and delete grades according to the permission model.
- Access administrative reports and printing views.
- Change the current SQL Login password.
- Backup and restore the `QLDSV` database.

### Lecturer

- View personal profile.
- View assigned classes, students, subjects, and teaching assignments.
- View grades within assigned `PhanCong` scope.
- Enter and edit grades within assigned `PhanCong` scope.
- Use reports limited to the lecturer's own assigned scope.
- Change the current SQL Login password.
- Cannot manage accounts, delete grades, or perform backup/restore operations.

### Student

- View personal profile and class information.
- View subjects belonging to the student's own class.
- View only the student's own grades.
- Change the current SQL Login password.
- Cannot directly read all business tables or modify business data.
- Cannot manage accounts or perform backup/restore operations.

## Reporting

The reporting module contains five report groups:

1. Student list by class.
2. End-of-course examination list.
3. Subject grade report.
4. Student transcript.
5. Final class grade matrix.

Admin can report across the system. Lecturer reports are restricted by the current lecturer's `PhanCong` rows before aggregation, weighted-average calculation, classification, or dynamic pivoting is performed. Students do not use the administrative reporting module.

Generated reports can be previewed/printed, exported to PDF, or exported to `.xlsx`. Excel export reuses the same already-authorized `Report` payload as Preview/PDF, including title, subtitle, headers, rows, and footer; it does not run a separate broader data query.

## Database Model

The five core tables are:

- `Lop`
- `Sinhvien`
- `Giangvien`
- `Monhoc`
- `Diem`

The repository also contains:

- `PhanCong` — maps Lecturer (`MAGV`) to Class (`MALOP`) and Subject (`MAMH`).

Business constraints and authorization checks are enforced in SQL Server, not only in the UI.

## Requirements

- Windows 10/11 for the desktop application workflow used by this repository.
- Python 3.10 or newer.
- Docker Desktop with Docker Compose.
- Microsoft ODBC Driver 17 or 18 for SQL Server.
- Optional: SQL Server Management Studio for inspecting principals and permissions manually.

Python dependencies are defined in `requirements.txt`:

```text
PySide6>=6.8,<7
pyodbc>=5,<6
python-dotenv>=1,<2
openpyxl>=3.1,<4
```

## Quick Start

### 1. Clone the repository and create `.env`

From PowerShell in the repository root:

```powershell
Copy-Item .env.example .env
```

Edit `.env` before the first database bootstrap.

At minimum, set:

```dotenv
MSSQL_SA_PASSWORD=<strong local SA password>
QLDSV_ADMIN_PASSWORD=<strong application Admin password>
```

The example also contains the default local database target:

```dotenv
MSSQL_PORT=14330
DB_SERVER=localhost,14330
DB_DATABASE=QLDSV
```

Do not commit `.env`. It is ignored by Git.

### 2. Start SQL Server and bootstrap QLDSV

```powershell
docker compose up -d --build
```

The bootstrap process creates or verifies:

- the core schema;
- `PhanCong`;
- common stored procedures;
- seed/demo data;
- SQL Login/User/Role security;
- Lecturer and Student role-specific procedures;
- grading procedures;
- reporting procedures.

If `QLDSV` already exists, bootstrap preserves existing data and refuses to overwrite an incomplete core database automatically.

Check container status:

```powershell
docker compose ps
```

### 3. Create the Python environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 4. Run the desktop application

```powershell
.\.venv\Scripts\python.exe -m app.main
```

Enter a real SQL LoginName and password in the login window. The application opens the `QLDSV` connection using those credentials and resolves the database user and business role from SQL Server.

## Development Accounts

The default bootstrap identities are configurable in `.env.example`:

```dotenv
QLDSV_ADMIN_LOGIN=GV00000001
QLDSV_ADMIN_USERNAME=GV00000001
QLDSV_STUDENT_LOGIN=SV00000001
QLDSV_STUDENT_USERNAME=SV00000001
```

Notes:

- The Admin password must be explicitly supplied for first bootstrap.
- The default initial Student password is `123456`.
- Existing Login passwords are not reset during later bootstrap runs.
- The architecture supports `LoginName != DatabaseUser` as long as the SID mapping is valid.
- Account Management grants SQL access to an existing Lecturer/Student business identity; it does not create the corresponding business person row.

## Role and Permission Model

| Capability | Admin | Lecturer | Student |
|---|:---:|:---:|:---:|
| Manage classes | Yes | No | No |
| View assigned classes | Yes | Yes, scoped | No |
| View own class | Yes | — | Yes |
| Manage students | Yes | No | No |
| View students in assigned classes | Yes | Yes, scoped | No |
| View own profile | — | Yes | Yes |
| Manage lecturers | Yes | No | No |
| Manage subjects | Yes | No | No |
| View assigned subjects | Yes | Yes, scoped | Own class only |
| Manage teaching assignments | Yes | No | No |
| View own teaching assignments | Yes | Yes | No |
| View all grades | Yes | No | No |
| View grades for assigned class/subject | Yes | Yes, scoped | No |
| View own grades | Yes | — | Yes |
| Enter grades | Yes | Yes, scoped | No |
| Edit grades | Yes | Yes, scoped | No |
| Delete grades | Yes | No | No |
| Manage SQL accounts | Yes | No | No |
| Lock/unlock SQL accounts | Yes | No | No |
| Change own password | Yes | Yes | Yes |
| Backup | Yes | No | No |
| Restore | Yes | No | No |

For Lecturer operations marked as scoped, SQL Server derives the current `MAGV` from the authenticated database principal and validates `dbo.PhanCong(MAGV, MALOP, MAMH)`.

For Student reads, SQL Server derives the current `MASV` from the authenticated database principal instead of accepting an arbitrary student ID from the UI.

## Backup and Restore

Docker bind-mounts the repository backup directory to SQL Server:

```text
Windows host:          .\backups
SQL Server container:  /var/opt/mssql/backups
```

Configure the two filesystem namespaces separately in `.env`:

```dotenv
QLDSV_BACKUP_DIR=D:\DBMS\backups
QLDSV_SQL_BACKUP_DIR=/var/opt/mssql/backups
```

Only Admin can access Backup/Restore. The application uses the authenticated Admin SQL Login; it does not fall back to `sa` or a shared privileged application account.

Restore is destructive. Use it only against a database whose post-backup changes may safely be discarded.

## Reset the Development Database

To completely remove the Docker database volume and rebuild from repository scripts:

```powershell
docker compose down -v
docker compose up -d --build
```

`docker compose down -v` permanently removes the Docker database volume. Do not run it when the container contains data you need to keep.

## Testing

### Full Python test suite

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:QT_QPA_PLATFORM='offscreen'
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
```

### Real SQL principal verification

The repository contains live verification scripts under `docker/`:

```text
verify-security.py
verify-security-procedures.py
verify-authentication.py
verify-account-management.py
verify-change-password.py
verify-lecturer-management.py
verify-person2-integrity.py
verify-reporting.py
verify-backup-restore.py
```

These scripts exercise SQL Server security and integration behavior with real principals. Run only the verifier relevant to the feature you are validating, and follow its environment/credential requirements.

The destructive restore acceptance path is intentionally opt-in and must not be enabled against data that must be preserved.

## Project Structure

```text
app/
  models/          Application models
  repositories/    SQL access layer
  services/        Business and authorization services
  ui/              PySide6 windows and dialogs
  utils/           Session and shared helpers

database/
  Database_QLDSV.sql
  CreatePhanCong.sql
  storedProcedure.sql
  Security.sql
  StoredProcedures_Security.sql
  StoredProcedures_Lecturer.sql
  StoredProcedures_Roles.sql
  StoredProcedures_Diem.sql
  StoredProcedures_Reporting.sql
  seedData.sql

docker/
  db-init.Dockerfile
  init-db.sh
  verify-*.py

specs/             Implementation specifications and acceptance criteria
tests/             Python unit/integration-style tests
backups/           Local backup bind-mount directory
```

## Important Security Rules

- Never commit `.env`, real passwords, personal connection strings, or production credentials.
- Do not add a shared privileged `DB_USERNAME` / `DB_PASSWORD` authentication path.
- Do not authorize business operations from UI role checks alone.
- Do not derive Lecturer or Student scope from IDs supplied freely by the UI.
- Do not grant Lecturer or Student broad direct table access.
- Do not use `sa` to prove application-role permissions.
- Do not add `sysadmin` or `securityadmin` to application principals.
- Keep the current Login/User SID mapping intact when creating, deleting, or validating accounts.

## Documentation

Start with `specs/README.md` for the implementation specification map.

Important documents:

- `specs/00-project-scope.md` — global scope and project rules.
- `specs/01-database-foundation.md` — schema, constraints, seed data, common procedures.
- `specs/02-security-authentication.md` — canonical three-role permission matrix and authentication model.
- `specs/03-account-password.md` — SQL account management and password lifecycle.
- `specs/04-backup-restore.md` — backup/restore behavior and security.
- `specs/05-crud-student-integration.md` — CRUD modules and Student account integration.
- `specs/06-grading.md` — grade-entry rules and Lecturer assignment scope.
- `specs/07-reporting.md` — report behavior and aggregation rules.
- `specs/08-integration-test-plan.md` — end-to-end and real-principal verification plan.

Repository-specific coding-agent rules are documented in `AGENTS.md`.

## Current Runtime Target

- SQL Server 2022 Developer Edition on Linux via `mcr.microsoft.com/mssql/server:2022-latest`.
- Current QLDSV compatibility level: `160`.
- Desktop UI: PySide6.
- Database access: pyodbc.

Do not change the SQL Server compatibility level as part of ordinary application work.
