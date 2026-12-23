# UAE requirements for ProcureVision AI

Checked 2026-12-23. Not legal or tax advice. FTA/MoF English texts are unofficial translations.
"(secondary)" = non-government source. "(snippet)" = seen in search results, page not read in full.

Short names used below:
- **ER** = VAT Executive Regulation, Cabinet Decision 52/2017 as amended up to 149/2026 (effective 1 Oct 2026), read: https://tax.gov.ae/datafolder/Files/Legislation/2026/Law-No-8-of-2017-and-its-amendments--09-2026.pdf
- **MD244** = Ministerial Decision 244/2025 as amended by 66/2026, read: https://tax.gov.ae/Datafolder/Files/Pdf/2026/legislation/Ministerial%20Decision%20No.%20244%20of%202025%20on%20The%20Implementation%20of%20the%20Electronic%20Invoicing%20System%20-%20publishing%20-%2007%202026.pdf

## E-invoicing (most urgent)

| Who | Appoint Accredited Service Provider (ASP) by | Implement by |
|---|---|---|
| Revenue >= AED 50m | 30 Oct 2026 (passed) | **1 Jan 2027** (9 days away) |
| Revenue < AED 50m | 31 Mar 2027 | 1 Jul 2027 |
| Government entities | 31 Mar 2027 | 1 Oct 2027 |

- Source for table: MD244 Art. 5. Pilot and voluntary use started 1 Jul 2026 (MD244 Art. 3-4).
- B2C transactions are excluded until the Minister decides otherwise (MD244 Art. 5(2)).
- Penalty: AED 5,000 per month or part month of delay, including late ASP appointment. FTA statement of 25 Oct 2026: https://tax.gov.ae/en/media.centre/news/federal.tax.authority.calls.on.persons.subject.to.einvoicing.to.comply.wit.the.prescribed.legal.deadlines.and.avoid.administrative.penalties.aspx
- No later postponement appeared in searches; absence is not proof. Re-check before launch.
- Format is the Peppol PINT AE specification (snippet): https://docs.peppol.eu/poac/ae/pint-ae/bis/
- Network participant ID is `0235` + 10-digit TIN (snippet, MoF Guidelines): https://mof.gov.ae/wp-content/uploads/2026/10/UAE-Electronic-Invoicing-Guidelines_En.pdf
- Invoices are exchanged through ASPs, not by procurement software itself (secondary): https://www.skimbox.co/en/resources/blogs/procurement-software-uae
- ASP accreditation rules were replaced by MD 168/2026 from 1 Oct 2026 (snippet): https://mof.gov.ae/en/news/ministry-of-finance-issues-decision-on-accreditation-of-einvoicing-service-providers-under-updated-regulatory-framework/
- Buyer input VAT: where an e-invoice is required or issued, keeping it under the e-invoicing system is a condition of recovery (VAT Law Art. 55; secondary): https://kpmg.com/ae/en/insights/tax-insights/updated-uae-vat-law-no-16-of-2024.html , https://regfollower.com/uae-fta-clarifies-vat-amendments-on-e-invoicing-imports-tax-credits/ . A PDF copy may not be enough (FTA clarification VATP046, **unverified**, not found on tax.gov.ae).

**Design:** accept PINT AE XML from the customer's ASP as the primary invoice source; keep OCR for quotes, delivery notes, foreign and not-yet-onboarded suppliers. Flag "PDF only, supplier should have sent e-invoice". Do not build an ASP.

## VAT treatment

- Standard rate 5% (snippet): https://tax.gov.ae/Datafolder/Files/Legislation/2025/Federal%20Decree-Law%20No.%208%20of%202017%20and%20amendments%20-%20publishing%2028%2011%202025.pdf
- Zero-rated (0%, supplier still recovers input VAT): includes exports, international transport, certain transport means, investment precious metals, certain first supplies of buildings, education, healthcare. All subject to conditions (ER Art. 30-41).
- Exempt (input VAT generally not recoverable): certain financial services, residential buildings (unless zero-rated), bare land, local passenger transport (ER Art. 42-45).
- Reverse charge: registered recipient self-accounts on supplies from non-residents who do not charge VAT, and on imports; keep supplier invoice and, for goods, customs statement (ER Art. 48). Other domestic reverse-charge cases under the VAT Law were not checked.
- From 1 Jan 2026 reverse-charge self-invoices are no longer required; supporting documents must be kept: https://www.wam.ae/en/article/bn10b09-ministry-finance-implement-vat-law-amendments
- Registration: mandatory AED 375,000, voluntary AED 187,500 (ER Art. 7-8). So some suppliers legitimately have no TRN.
- Designated (free) zones can be outside the State for goods but services are inside (ER Art. 51).
- Non-recoverable input VAT includes some entertainment, motor vehicles available for private use, some employee benefits (ER Art. 53).
- Recovery follows payment made or intended within 6 months of due date (ER Art. 54(1)-(2)).
- New: no recovery on cash-paid supplies above a ministerially set value (ER Art. 54(3)); the amount is **unverified**.

**Design:** tax category per line (standard/zero/exempt/reverse charge/out of scope), not per document; effective-dated rate and rule table; "recoverable" flag separate from tax amount; record payment method and due date.

## Tax invoice fields (ER Art. 59(1))

1. The words "Tax Invoice"
2. Supplier name, address, TRN
3. Recipient name, address, TRN (if registered)
4. Sequential or unique invoice number
5. Issue date
6. Supply date, if different
7. Description of goods/services
8. Per line: unit price, quantity, tax rate, amount in AED
9. Discount
10. Gross amount payable in AED
11. Tax amount in AED, plus exchange rate if converted
12. Reverse-charge statement and legal reference, where applicable

- Simplified invoice (heading, supplier details, date, description, total and tax in AED) is allowed for unregistered recipients, or registered ones up to AED 10,000; never under reverse charge (Art. 59(2), (5)).
- Issue within 14 days of supply; monthly summary invoices allowed (Art. 59(6), (13)).
- Buyer-raised invoices need written agreement and the words "Tax Invoice raised by buyer" (Art. 59(9)). Agents may invoice for principals (Art. 59(11)).
- Where e-invoicing applies, the simplified-invoice and several other clauses stop applying (Art. 59(16)).
- Tax Credit Notes need original value, corrected value, difference, tax, reason and reference to the supply (Art. 60).
- Tax may be rounded to the nearest fils (Art. 61).

**Design:** these are deterministic validation rules, not AI. Version them by date and document type. Store original currency, AED amounts and FX rate. Use decimal types and a fils-level tolerance.

## TRN

- TRN is 15 digits; TIN is its first 10 (snippet, MoF Guidelines URL above).
- Prefixes such as "100" and check-digit logic: **unverified**. Do not hard-validate beyond 15 digits.
- FTA has a public TRN/TIN verification tool on https://tax.gov.ae/en/faqs.aspx (site); it uses a security code (secondary): https://www.cleartax.com/ae/trn-verification-uae . No public API was found (**unverified**).
- A Tax Group TIN cannot be used for e-invoicing: https://tax.gov.ae/en/faqs.aspx

**Design:** check length and digits, compare against supplier master, record manual verification (who, when, result). No CAPTCHA automation.

## Record retention

- VAT records follow Tax Procedures timeframes; **real-estate records 15 years** after the tax period (ER Art. 71).
- General: 5 years after the tax period, longer during disputes/audits; e-invoice data 5 years (Cabinet Decision 74/2023 Art. 3; snippet): https://tax.gov.ae/Datafolder/Files/Legislation/Cabinet%20Decision%20No.%2074%20of%202023%20on%20Executive%20Regulation%20of%20Federal%20Decree-Law%20No.%2028%20of%202022%20on%20Tax%20Procedures%20-%20For%20Publishing.pdf
- That text shows 7 years for real estate (snippet), which conflicts with ER Art. 71; use 15.
- Corporate tax records: at least 7 years (snippet): https://tax.gov.ae/en/media.centre/news/pr.28082025.aspx
- Electronic invoices need secure storage and guaranteed authenticity and integrity (ER Art. 59(8)).
- Whether data must be stored inside the UAE: **unverified**; check before choosing a hosting region.

**Design:** default retention 7 years, configurable to 15, plus legal hold; immutable originals with hash; no hard delete inside the window.

## Arabic

- Art. 59(1) lists no invoice language requirement.
- Tax records go to the FTA in Arabic; other languages may be accepted, with an Arabic translation at the taxpayer's cost on request (Tax Procedures Law Art. 5; snippet): https://mof.gov.ae/wp-content/uploads/2025/07/Federal-Decree-Law-No.-28-of-2022.pdf
- OCR risks: right-to-left text, mixed numeral systems, varied layouts (research on Arabic-English receipts): https://arxiv.org/html/2406.04493v2
- UAE invoices often use Western digits inside Arabic text (vendor claim): https://invoicedataextraction.com/blog/arabic-invoice-ocr

**Design:** Unicode throughout; keep original Arabic text beside any translation; separate Arabic and English name fields; normalise Arabic-Indic digits; RTL-ready UI; measure Arabic extraction accuracy separately.
