# Procurement domain and competitors

Checked 2026-12-23. "Design" lines are our recommendations, not sourced facts.
"(secondary)" = blog, directory or reseller. "Vendor claim" = not independently tested.

## A. Process notes

General cycle references: https://docs.frappe.io/erpnext/procurement-cycle-overview ,
https://learn.microsoft.com/en-us/training/modules/describe-sales-procurement-processes-dynamics-365/5-describe-procure-pay-process

| Step | What happens | Design implication |
|---|---|---|
| Requisition | Internal request; an approved one can become a PO | `Requisition` + lines, requester, cost centre, needed-by date |
| RFQ | Suppliers invited to offer competitive prices | `RFQ`, invitees, deadline, line specs that quotes map to |
| Quotation | Supplier offers, often PDFs/emails in different layouts | Versioned `Quote`; keep source file, extracted value, confidence, human correction per field |
| Evaluation | Compare and select | Normalise unit of measure, currency, VAT, freight, payment terms, lead time, validity; store scoring weights and the reason for the award |
| PO | Agreed order to the supplier | Versioned `PO` linked to quote and requisition lines; change history |
| GRN | Confirms what was delivered | `GoodsReceipt` lines; many per PO; accepted/rejected quantity |
| Invoice verification | Check supplier, VAT fields, arithmetic, duplicates | Rule engine (see UAE_REQUIREMENTS.md); duplicate key on supplier TRN + number + amount + date |
| 3-way match | PO vs receipt vs invoice; mismatches resolved manually | Line-level, many-to-many links; price and quantity tolerances; exception queue |
| Supplier performance | Delivery, quality, price behaviour over time (scorecard practice **unverified**) | Compute from GRNs and matches: on-time %, rejection %, price variance |
| Approvals | Value-based and multi-level routing | Configurable thresholds and levels; requester cannot approve own request (segregation of duties, **unverified** as a cited standard) |
| Audit trail | Evidence of who did what and on what basis | Append-only event log incl. AI output, model version, overrides; retention per UAE file |

Matching behaviour seen in ERPs:
- Tolerances can be percentage-based and set per entity, item or vendor; breaches may warn instead of block: https://learn.microsoft.com/en-us/dynamics365/finance/accounts-payable/three-way-matching-policies , https://learn.microsoft.com/en-us/dynamics365/finance/accounts-payable/tasks/set-up-accounts-payable-invoice-matching-validation
- Receipt-level matching lets partial shipments be paid without holds: https://docs.oracle.com/cd/E18727_01/doc.121/e12797/T295436T366808.htm
- Partial receipts are a documented limitation of one NetSuite workflow, so handle them from day one: https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/section_4096219721.html

## B. Competitors

| Vendor | Target | Capabilities / document processing | AI claims | Integrations | Public price | Gaps for our segment |
|---|---|---|---|---|---|---|
| SAP Ariba | Large enterprise (our assessment) | Intake, sourcing, contracts, procurement | Joule agents; Bid Analysis Agent compares total cost (secondary) [1] | SAP estate (assumption, **unverified**) | Not found | Heavy for SMEs (assessment) |
| Coupa | Mid-large and enterprise | Spend suite; reported to have bought Rossum (document AI) in May 2026 (secondary) [2] | Navi agents [2] | **unverified** | Not public; third-party estimates only [2] | Cost and rollout effort (assessment) |
| Oracle Fusion Procurement | Enterprise | Procure-to-pay; emailed quote to requisition; invoice reading via Document IO (secondary) [3] | Built-in agents and generative AI [4] | Oracle suite | Not found | No native UAE e-invoicing seen yet (reseller claim) [3] |
| Ivalua | Large enterprise | Source-to-pay, AP automation [5] | IVA agent / IVA Studio (vendor claim) [5][6] | "Multi-ERP"; connectors not named [5] | Not public [5] | Enterprise focus |
| Precoro | SME to mid-market | Requisitions, PO, receipts, 2/3-way match; RFPs and AI document processing from Automation tier [7] | AI document processing [7] | QuickBooks, Xero, Slack, Teams; API/ERP on higher tiers [7] | US$499 and US$999/month billed annually; Enterprise custom [7] | No AED price listed [7]; UAE VAT checks **unverified** |
| Procurify | Mid-market finance/ops | Purchasing core; AP and card add-ons; AI-assisted quote upload [8] | "Agentic"; Guided Intake add-on, Spend Analyst (vendor claims) [8] | QuickBooks, NetSuite, Sage Intacct, Dynamics 365 [8] | Not public [8] | UAE localisation **unverified** |
| Zoho Procurement | SME to mid-size, Zoho users | RFx; invoice extraction; 3-way match only on Enterprise; RFQ scoring early access [9] | "AI powered invoice extract" [9] | Custom ERP on Enterprise [9] | US$35 / US$75 per user/month, annual [9] | Quote-document comparison not advertised [9] |
| Penny (penny.co) | Saudi-based, UAE presence | Requests, RFQ, side-by-side bids, PO [10] | Sourcing assistant; AI OCR and 3-way match from directory listing only [10] | Not published (**unverified**) | Quote-based; a directory lists US$1,999/month (**unverified**) [10] | UAE e-invoicing support **unverified** |
| Wafeq | UAE SME accounting | AI OCR for bills, purchase orders; accredited e-invoicing ASP (vendor claims) [11] | AI OCR [11] | Own accounting; e-invoicing API [11] | AED 69/99/249 per month (help page, snippet) [11] | Not a sourcing tool: no RFQ comparison seen |

Also relevant: Odoo (value-based purchase approvals) and Tradogram (from US$99/month), per secondary guides [12][13].
Arabic OCR quality was not verified for any vendor. SAP, Coupa and Oracle product pages refused automated fetch, so their rows rest on search results.

[1] https://sapinsider.org/articles/sap-ariba-updates-embed-ai-deeper-into-procurement-supplier-management/
[2] https://auditfriendly.co/software/coupa , https://marketintelligencetools.com/reviews/coupa/
[3] https://lab0.ai/uae-e-invoicing-oracle , https://lab0.ai/oracle-fusion-procurement-implementation
[4] https://www.oracle.com/ae/erp/procurement/
[5] https://www.ivalua.com/
[6] https://www.morningstar.com/news/pr-newswire/20260611de81233/ivalua-launches-iva-studio-redefining-how-procurement-works-with-ai
[7] https://precoro.com/pricing
[8] https://www.procurify.com/pricing/
[9] https://www.zoho.com/procurement/pricing/
[10] https://www.capterra.ae/software/218019/penny , https://www.wamda.com/2022/01/penny-pushes-global-e-procurement-market , https://sourceforge.net/software/product/Penny-Software , https://www.goodfirms.co/software/penny
[11] https://www.wafeq.com/en-ae , https://www.wafeq.com/en-ae/asp-e-invoicing-uae , https://help.wafeq.com/hc/en-ae/articles/22187364508700-What-are-your-pricing-plans-and-available-packages
[12] https://korrway.com/guides/best-procurement-software-uae
[13] https://www.skimbox.co/en/resources/blogs/procurement-software-uae

## C. Realistic differentiation

**Table stakes, not innovation:** invoice OCR, 3-way matching, approval workflows, side-by-side bids, "AI agents". Several vendors above already offer or claim each.

**Hypotheses worth testing with customers** (not confirmed gaps; we did not trial any product):
1. Messy quote to like-for-like comparison: Arabic/English PDFs, mixed units, VAT-inclusive vs exclusive, freight and terms, each value traceable to its place in the source.
2. UAE checks built in: Art. 59 fields, TRN consistency, reverse-charge wording, recovery flags, e-invoice vs PDF.
3. Buyer-side matching of PINT AE e-invoices to PO and GRN for firms without an ERP procurement module.
4. Overlay, not replacement: works beside Zoho, QuickBooks, Xero, Odoo; import/export first.
5. Explainable risk flags (duplicate, bank detail change, price jump, split orders to dodge thresholds) with evidence and a resolution record. Rules first, models later.
6. AED pricing and self-serve onboarding in days.

**Do not claim:** "first", "fully touchless", guaranteed VAT compliance, or accuracy figures we have not measured on a UAE test set.

**Main threat:** accounting tools that bundle OCR, POs and e-invoicing cheaply (Wafeq, Zoho). Win on sourcing and evaluation, not on bookkeeping.
