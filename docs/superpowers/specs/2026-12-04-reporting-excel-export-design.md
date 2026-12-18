# Reporting Excel Export Design

## Intent

Add a native **Xuất Excel** action to the existing **Báo cáo / In ấn** dialog so Admin and Lecturer users can export the same report data they already preview, print, or save as PDF.

## Goals

- Add a `Xuất Excel` button beside `Xuất PDF`.
- Keep the button disabled until a report has been generated.
- Export a real `.xlsx` workbook for all five existing report types.
- Reuse the current `Report` object's title, subtitle, headers, rows, and footer so Excel cannot diverge from Preview/PDF data or permission scope.
- Include readable worksheet formatting, freeze the table header, enable auto-filtering, and size columns from content.
- Prevent spreadsheet formula injection from user-controlled text cells.

## Non-goals

- Do not change SQL reporting queries or authorization.
- Do not change PDF/print behavior.
- Do not add separate Excel-only report calculations.
- Do not add multiple worksheets or charts.

## Approach

Use `openpyxl` to write `.xlsx` files. Add an exporter function in the reporting service module that accepts the existing `Report` value object and a destination path. The UI only selects the file path and reports success/failure; workbook generation remains testable outside Qt.

CSV was rejected because the requested feature is an Excel export and CSV cannot preserve workbook formatting, freeze panes, filters, or typed workbook structure.

## UI

The action row becomes:

`Tạo báo cáo | Xem trước / In | Xuất PDF | Xuất Excel | Đóng`

`Xuất Excel` follows the same invalidation lifecycle as Print/PDF: changing any report parameter disables it until `Tạo báo cáo` succeeds again.

## Security

Any exported string whose first non-empty character is `=`, `+`, `-`, or `@` is written as literal text rather than a spreadsheet formula. The export uses only the already-authorized `Report` payload and performs no extra database query.
