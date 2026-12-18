# Admin Undo stack

- Keep one local `#UndoStack` on the authenticated QLDSV SQL connection; no persistent schema or password history. For student creation only, retain the newly generated Login SID and non-secret account metadata.
- Capture complete before/after rows under transaction locks for class, student, lecturer, subject, assignment and grade service writes. Batch grades are one entry; no-op or failed writes are not entries.
- Restore only the latest entry after checking current rows against the saved after-state. Reuse assignment, lecturer and grade stored procedures, preserve account deletion guards and SQL constraints. Commit inverse and stack pop together.
- Show an Admin-only global Undo button and history on the dashboard, honor unsaved changes, refresh the active workspace after success.
- Verify LIFO, bulk, no-op, rollback, conflicts, session isolation, account guard, and existing regression suite using disposable fixtures.

## CRUD completeness follow-up

- [x] Extend `docker/verify-undo.py` to assert all 18 insert/update/delete inverses, distinguish pure grade edits from inserts, and reproduce the student-add Undo failure.
- [x] Capture the SID and account metadata returned by the student creation transaction; when reversing that insert, compare the current identity/mapping/state, call the existing SID-guarded account deletion procedure, remove the business row, and pop the stack in one transaction. If the original account was already removed, restore the empty account state without dropping any other identity. A separately deleted student is restored as a profile only, because its account was already absent before deletion.
- [x] Verify conflicts for changed/replaced accounts, active sessions, concurrent managed status/password changes, grade dependencies and transaction rollback. Preserve all existing SQL role checks. Use a shared application lock in the four account mutation procedures; privileged DDL outside these procedures does not participate in this lock.
- [x] Run live Undo and Person 2 integration verifiers, the full unit suite and `git diff --check`. No Git commit/push or permanent SQL table migration. The four affected procedures were updated on the local SQL Server.
