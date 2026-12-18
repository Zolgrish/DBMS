# Modern Academic UI — implementation plan

**Goal:** implement the four approved mockups in the existing PySide6 application.

**Design:** light workspace, grouped role-specific navigation, real Admin overview, inline student and grade workspaces, compact login. Keep existing SQL principal, services, stored procedures and permissions. Existing out-of-scope functions retain their dialogs.

- [x] Add regression coverage: dashboard routes the two approved modules into the workspace; role menus stay restricted; login password reveal resets after attempts; changing grading filters cannot save/delete against stale data.
- [x] Update shared styles and login layout; preserve object names and authentication lifecycle.
- [x] Implement dashboard shell, real Admin overview via existing read services, and embedded student/grade views with navigation cleanup.
- [x] Rework student list/detail and grade table; preserve CRUD and atomic existing save flows, validate grid input using existing parser, show active filter and progress.
- [x] Run `python -m unittest discover -s tests -q` in the existing venv; render representative screens offscreen with mock services and inspect layout; verify Git diff. No Git commit/push without authorization.

Verification: 257 unit tests passed; seven representative renders reviewed at 860×520, 1280×820 and 1000×640. `git diff --check` passed. Live SQL Server end-to-end behavior was not tested.
