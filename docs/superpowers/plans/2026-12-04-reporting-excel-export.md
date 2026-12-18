# Reporting Excel Export Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `.xlsx` export to the existing Reporting dialog without changing report data, SQL authorization, or PDF/print behavior.

**Architecture:** Reuse the existing `Report` value object as the single export payload. `reporting_service.py` owns workbook construction and safe cell conversion; `reporting.py` owns file selection and button state only.

**Tech Stack:** Python 3.10+, PySide6, openpyxl, unittest.

**Spec:** `docs/superpowers/specs/2026-12-04-reporting-excel-export-design.md`

## Global Constraints

- Keep existing SQL principal authorization and report stored procedure unchanged.
- Export all five report shapes generically from `Report.headers` and `Report.rows`.
- Do not regress Print/PDF behavior.
- Excel text cells must not execute formulas from user-controlled values.
- Do not commit `.env` or credentials.

## Review Focus

- Report parameters change after generation: Excel button must disable until regeneration.
- Empty report rows: workbook must still contain title/header/footer structure without crashing.
- Wide summary report: every dynamic subject column must be exported.
- User text beginning with formula markers: must remain literal text.
- Save failures: UI must show a recoverable warning rather than crash.

---

### Task 1: Excel workbook exporter

**Files:**
- Modify: `app/services/reporting_service.py`
- Test: `tests/test_reporting.py`
- Modify: `requirements.txt`

**Interfaces:**
- Consumes: `Report(title, headers, rows, footer, subtitle, landscape)`.
- Produces: `export_report_xlsx(report: Report, path: str) -> None`.

- [ ] Write failing tests for workbook title/subtitle/header/data/footer, freeze pane/filter, dynamic columns, and formula-safe text.
- [ ] Run reporting tests and verify they fail because the exporter does not exist.
- [ ] Add `openpyxl>=3.1,<4` and implement `export_report_xlsx` plus safe cell conversion.
- [ ] Run reporting service tests and verify they pass.

### Task 2: Reporting dialog Excel action

**Files:**
- Modify: `app/ui/reporting.py`
- Test: `tests/test_reporting.py`

**Interfaces:**
- Consumes: `export_report_xlsx(report, path)`.
- Produces: `ReportingDialog.excel_button` and `ReportingDialog.export_excel()`.

- [ ] Write failing UI test that Excel follows the same disabled/enabled/invalidation lifecycle as PDF.
- [ ] Add `Xuất Excel` button, save dialog, `.xlsx` extension normalization, exporter call, and warning on export failure.
- [ ] Run reporting UI tests and verify they pass.

### Task 3: Documentation and verification

**Files:**
- Modify: `specs/07-reporting.md`
- Modify: `README.md`

**Interfaces:** None.

- [ ] Document Excel export as using the same authorized report payload as Preview/PDF.
- [ ] Run `git diff --check`.
- [ ] Run `python -m unittest tests.test_reporting -v` with offscreen Qt.
- [ ] Run the full unittest suite.
- [ ] Run the Impeccable detector on the modified reporting UI.
- [ ] Inspect final diff and working tree; do not commit or push unless explicitly requested.
