# Full Modern Academic workspace

**Goal:** All role-specific functions and add/edit forms open in the existing dashboard, with the approved Academic light theme. Use Qt's existing workspace rather than replacing the toolkit or merely restyling separate windows. Confirm destructive actions, preserve native file/print dialogs, and report errors clearly.

**Constraints:** UI only; preserve service calls, SQL principal and permissions, credential cleanup, restore invalidation, and existing validation. Preserve unrelated dirty tree.

- [x] Add regression tests for page navigation and inline forms; demonstrate failures while old dialogs still open.
- [x] Route dashboard functions and secondary shortcuts through the shared workspace; protect unsaved edits and avoid stale finished signals.
- [x] Align list/detail, account/lecturer forms, assignment, reporting, password, backup and both role portals with shared headings, cards, actions and table styles.
- [x] Verify tests and render representative screens at desktop and reduced window sizes. No live SQL mutation or Git commit/push.

Verification: 260 unit tests passed; 24 mock-data renders at 1280×820 and 1000×640. Git diff --check passed. Live SQL Server and native printer output were not exercised. Ruff is not installed in the venv.
