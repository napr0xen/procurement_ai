# Interface design

Product: A procurement desk for UAE SMEs: compare supplier quotations, check deliveries, match invoices.
Character: exact, calm, traceable.
World: A ledger desk where three documents (order, delivery note, invoice) must agree. Neutral paper surfaces, one document-ink blue.
Moments: The score composition bar on a comparison, the three-way match bars on an invoice, the pipeline on the dashboard.
Signature: Aligned bars that have to agree; a hatched red segment is what does not.
Tools: Impeccable, Unslop; skipped: Hallmark (existing design), Astryx (would replace working components), 21st (needs sign-in), Hairline (dense operational screens).

## Tokens
- Type: system sans, tabular figures. Page title 24px, card title 16px, body 14px.
- Colour: neutral ramp; accent `--color-accent-*` for actions, selection and data; red, amber, green only for status. Score criteria use steps of the accent.
- Spacing: 4px grid. Cards 16 to 20px padding, 20px between cards.
- Radius: controls 8px, cards 12px, dialogs 16px.
- Components: `src/ui.tsx` (controls), `src/visuals.tsx` (icons, logo, data visuals). No component library.
- Icons: authored 16px line icons, 1.5 stroke, current colour.
- Illustration: small line drawings of documents, for empty states only.
- Motion: one curve `cubic-bezier(0.16, 1, 0.3, 1)`, 120 to 500ms. Bars grow once, pages rise once, the source highlight glides between values. Figures never count up. `prefers-reduced-motion` removes movement.
- Responsive: sidebar becomes a menu under 768px; list tables stack; wide match tables scroll.
