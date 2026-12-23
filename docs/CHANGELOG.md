# Changelog

## 0.1.0 — 2026-12-23 (not released)
- Initial MVP.
- Fixed after review: upload permission per record type; 0-day delivery scoring; one order line per request
  item; approved discount and delivery fee carried to the order; stale-match invoice clearing; value checks on
  extracted data; unknown currencies no longer assumed to be the base currency; row locks and unique indexes
  for approval and order creation; spreadsheet size limit.
- Security review fixes: reprocessing permissions, login limits, parser pattern and text limits.
- Parsing and page rendering moved to a separate process with time and memory limits.
- Interface pass: grouped navigation with a mobile menu, dashboard work queue, one accent on neutral
  surfaces, readable field labels, right-aligned figures, recommended quotation highlighted, mobile source viewer.
- Custom visuals and interactions: line icons and logo, score composition bars, three-way match bars,
  dashboard pipeline, drag and drop upload, jump-to-page (Cmd/Ctrl+K), source highlight that follows the
  value in focus, reduced-motion support.
