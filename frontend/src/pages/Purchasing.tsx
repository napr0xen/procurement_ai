import { useState } from "react";
import { api, money, qty, type Json } from "../api";
import SourceViewer from "../SourceViewer";
import { Progress, ThreeWay } from "../visuals";
import { Badge, Button, Card, Empty, ErrorText, Field, formData, Load, Page, useAction, useCan, useLoad } from "../ui";

export function Orders() {
  const list = useLoad("/purchase-orders");
  const suppliers = useLoad("/suppliers");
  const can = useCan();
  const { run, error, busy } = useAction();
  const [viewing, setViewing] = useState<number | null>(null);
  return (
    <Page title="Purchase orders">
      {can("finance") && (
        <Card title="Record a purchase order">
          <p className="mb-2 text-neutral-500">You can also upload a purchase order in the Document centre, or create one from an approved request.</p>
          <form className="grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-4" onSubmit={(e) => {
            const form = e.currentTarget;
            const { description, quantity, unit_price, ...head } = formData(e, null);
            void run(async () => {
              await api.post("/purchase-orders", { ...head, supplier_id: Number(head.supplier_id), lines: [{ description, quantity, unit_price }] });
              form.reset();
              await list.reload();
            });
          }}>
            <Field label="Number"><input name="number" required /></Field>
            <SupplierSelect suppliers={suppliers.data} />
            <Field label="Currency"><input name="currency" required defaultValue="AED" pattern="[A-Z]{3}" /></Field>
            <Field label="VAT %"><input name="vat_rate" type="number" required defaultValue={5} step="any" /></Field>
            <Field label="Expected delivery"><input name="expected_date" type="date" /></Field>
            <Field label="Item"><input name="description" required /></Field>
            <Field label="Quantity"><input name="quantity" type="number" step="any" required /></Field>
            <Field label="Unit price"><input name="unit_price" type="number" step="any" required /></Field>
            <Button type="submit" kind="primary" className="justify-self-start" disabled={busy}>Record</Button>
          </form>
          <ErrorText>{error}</ErrorText>
        </Card>
      )}
      <Load of={list}>{(data) => data.length === 0 ? <Empty>No purchase orders yet.</Empty> : data.map((po: Json) => (
        <Card key={po.id} title={`${po.number} · ${po.supplier}`}
          actions={po.document_id && <Button onClick={() => setViewing(po.document_id)}>View source</Button>}>
          <p className="mb-2 text-neutral-600">
            {money(po.total, po.currency)} excluding VAT · ordered {po.order_date ?? "—"} · expected {po.expected_date ?? "—"} · outstanding {qty(po.outstanding)}
          </p>
          <Lines lines={po.lines} currency={po.currency} />
        </Card>
      ))}</Load>
      {viewing !== null && <SourceViewer documentId={viewing} onClose={() => setViewing(null)} />}
    </Page>
  );
}

const SupplierSelect = ({ suppliers }: { suppliers?: Json[] }) => (
  <Field label="Supplier">
    <select name="supplier_id" required defaultValue="">
      <option value="" disabled>Choose…</option>
      {suppliers?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
    </select>
  </Field>
);

const Lines = ({ lines, currency }: { lines: Json[]; currency: string }) => (
  <table>
    <thead><tr><th>Item</th><th className="num">Ordered</th><th className="num">Accepted</th><th className="num">Unit price</th></tr></thead>
    <tbody>
      {lines.map((l) => (
        <tr key={l.id}><td>{l.description}</td><td className="num">{qty(l.quantity)}</td><td className="num">{qty(l.received)}<Progress value={l.received} of={l.quantity} /></td><td className="num">{money(l.unit_price, currency)}</td></tr>
      ))}
    </tbody>
  </table>
);

export function Deliveries() {
  const list = useLoad("/purchase-orders");
  const can = useCan();
  const { run, error, busy } = useAction();
  return (
    <Page title="Delivery verification">
      <ErrorText>{error}</ErrorText>
      <Load of={list}>{(data) => data.length === 0 ? <Empty>Record a purchase order first.</Empty> : data.map((po: Json) => (
        <Card key={po.id} title={`${po.number} · ${po.supplier}`}
          actions={<Badge tone={Number(po.outstanding) ? "amber" : "green"}>{Number(po.outstanding) ? `${qty(po.outstanding)} outstanding` : "fully received"}</Badge>}>
          <Lines lines={po.lines} currency={po.currency} />
          {po.receipts.map((g: Json) => (
            <p key={g.id} className="mt-1 text-neutral-600">
              {g.number} on {g.received_date}: {g.lines.map((x: Json) => `${qty(x.quantity)} received, ${qty(x.rejected_quantity)} rejected`).join("; ")}
            </p>
          ))}
          {can("finance") && Number(po.outstanding) > 0 && (
            <form className="mt-3 space-y-2 border-t border-neutral-200 pt-3" onSubmit={(e) => {
              const form = e.currentTarget;
              const f = formData(e, null);
              void run(async () => {
                await api.post(`/purchase-orders/${po.id}/receipts`, {
                  number: f.number, received_date: f.received_date,
                  lines: po.lines.map((l: Json) => ({ po_line_id: l.id, quantity: f[`q${l.id}`] ?? "0", rejected_quantity: f[`r${l.id}`] ?? "0" })),
                });
                form.reset();
                await list.reload();
              });
            }}>
              <div className="flex flex-wrap gap-2">
                <Field label="Delivery note number"><input name="number" required /></Field>
                <Field label="Received on"><input name="received_date" type="date" required /></Field>
              </div>
              {po.lines.map((l: Json) => (
                <div key={l.id} className="flex flex-wrap items-end gap-2">
                  <span className="w-72">{l.description}</span>
                  <Field label="Received"><input name={`q${l.id}`} type="number" min={0} step="any" className="w-24" /></Field>
                  <Field label="of which rejected"><input name={`r${l.id}`} type="number" min={0} step="any" className="w-24" /></Field>
                </div>
              ))}
              <Button type="submit" disabled={busy}>Record delivery</Button>
            </form>
          )}
        </Card>
      ))}</Load>
    </Page>
  );
}

export function Invoices() {
  const list = useLoad("/invoices");
  const can = useCan();
  const { run, error, busy } = useAction();
  const [viewing, setViewing] = useState<number | null>(null);
  const act = (fn: () => Promise<unknown>) => run(async () => { await fn(); await list.reload(); });
  return (
    <Page title="Invoice reconciliation">
      <p className="text-neutral-600">Each invoice is checked against its purchase order and deliveries. Nothing is approved or paid automatically.</p>
      <ErrorText>{error}</ErrorText>
      <Load of={list}>{(data) => data.length === 0 ? <Empty>Upload an invoice in the Document centre.</Empty> : data.map((i: Json) => {
        const r = i.reconciliation;
        return (
          <Card key={i.id} title={`${i.number} · ${i.supplier}`} actions={
            <>
              <Badge>{i.status}</Badge>
              {i.document_id && <Button onClick={() => setViewing(i.document_id)}>View source</Button>}
              {can("finance") && <Button kind="primary" disabled={busy} onClick={() => void act(() => api.post(`/invoices/${i.id}/reconcile`))}>{r ? "Re-run match" : "Run three-way match"}</Button>}
            </>
          }>
            <p className="text-neutral-600">Purchase order: {i.po_number ?? "none linked"} · {i.invoice_date ?? "undated"} · stated total {money(i.stated_total, i.currency)}</p>
            {!r ? <p className="mt-2 text-amber-800">Not reconciled yet.</p> : (
              <div className="mt-2 space-y-2">
                <p><Badge>{r.status}</Badge> Potential financial exposure: <strong>{money(r.exposure, i.currency)}</strong></p>
                {r.result.lines.map((l: Json, n: number) => l.ordered != null && (
                  <div key={n} className="rounded-lg bg-neutral-50 p-3">
                    <p className="mb-2 font-medium">{l.description}</p>
                    <ThreeWay ordered={l.ordered} received={l.received} invoiced={l.invoiced} />
                  </div>
                ))}
                {r.result.lines.length > 0 && (
                  <table>
                    <thead><tr><th>Item</th>{["Ordered", "Received", "Invoiced", "Order price", "Invoice price"].map((h) => <th key={h} className="num">{h}</th>)}<th>Result</th></tr></thead>
                    <tbody>
                      {r.result.lines.map((l: Json, n: number) => (
                        <tr key={n}><td>{l.description}</td><td className="num">{qty(l.ordered)}</td><td className="num">{qty(l.received)}</td><td className="num">{qty(l.invoiced)}</td>
                          <td className="num">{money(l.po_price)}</td><td className="num">{money(l.invoice_price)}</td><td><Badge tone={l.status === "matched" ? "green" : "red"}>{l.status}</Badge></td></tr>
                      ))}
                    </tbody>
                  </table>
                )}
                <ul className="list-inside list-disc text-red-800">
                  {r.result.discrepancies.map((d: Json, n: number) => <li key={n}>{d.message} (exposure {money(d.exposure, i.currency)})</li>)}
                </ul>
                <p>Recommended next action: {r.result.next_action}</p>
                {can("finance") && (
                  <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => {
                    const status = (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value");
                    const f = formData(e, null);
                    if (status === "cleared" && !confirm("Record this invoice as cleared for payment? No payment is made by this system.")) return;
                    void act(() => api.post(`/invoices/${i.id}/status`, { status, note: f.note }));
                  }}>
                    <Field label="Note"><input name="note" className="w-80" /></Field>
                    <Button type="submit" value="cleared">Clear</Button>
                    <Button type="submit" value="held">Hold</Button>
                    <Button type="submit" value="disputed">Dispute</Button>
                  </form>
                )}
              </div>
            )}
          </Card>
        );
      })}</Load>
      {viewing !== null && <SourceViewer documentId={viewing} onClose={() => setViewing(null)} />}
    </Page>
  );
}
