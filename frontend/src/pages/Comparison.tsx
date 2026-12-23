import { useState } from "react";
import { api, download, money, qty, type Json } from "../api";
import { ScoreBreakdown } from "../visuals";
import { Badge, Button, Card, Empty, ErrorText, Field, formData, useAction, useCan } from "../ui";

const EDITABLE: [string, string, string][] = [
  ["reference", "Reference", "text"], ["currency", "Currency", "text"], ["valid_until", "Valid until", "date"],
  ["delivery_days", "Delivery (days)", "number"], ["warranty_months", "Warranty (months)", "number"],
  ["payment_terms", "Payment terms", "text"], ["vat_rate", "VAT %", "number"],
  ["discount", "Discount", "number"], ["delivery_fee", "Delivery charge", "number"],
];

export default function Comparison({ data, request, reload, view }:
  { data: Json; request: Json; reload: () => void; view: (documentId: number) => void }) {
  const can = useCan();
  const { run, error, busy } = useAction();
  const [editing, setEditing] = useState<Json>(null);
  const [choice, setChoice] = useState<Json>(null);
  const suppliers: Json[] = data.suppliers;
  const base = data.base_currency;
  const act = (fn: () => Promise<unknown>) => run(async () => { await fn(); reload(); });
  const foreign = [...new Set(suppliers.filter((s) => s.currency !== base && !s.exchange_rate).map((s) => s.currency))] as string[];
  if (!suppliers.length) return null;

  const criteria = Object.keys(suppliers[0].criteria);
  return (
    <>
      <Card title="Comparison"
        actions={<Button onClick={() => void run(() => download(`/requests/${request.id}/report.pdf`, `comparison-${request.id}.pdf`))}>Download report (PDF)</Button>}>
        <p className="mb-3 rounded-lg bg-accent-50 px-3 py-2">{data.summary}</p>
        <ErrorText>{error}</ErrorText>
        <ScoreBreakdown suppliers={suppliers} />
        {foreign.map((currency) => (
          <form key={currency} className="mb-3 flex flex-wrap items-end gap-2 rounded-lg bg-amber-50 p-3"
            onSubmit={(e) => {
              const f = formData(e);
              void act(() => api.post("/exchange-rates", { currency, rate: f.rate, source: f.source, as_of: new Date(f.as_of).toISOString() }));
            }}>
            <p className="w-full">No exchange rate is recorded for {currency}. Its total is not compared until you record one.</p>
            <Field label={`1 ${currency} = ? ${base}`}><input name="rate" type="number" step="any" min="0" required /></Field>
            <Field label="Rate date"><input name="as_of" type="date" required /></Field>
            <Field label="Source of the rate"><input name="source" required minLength={2} /></Field>
            <Button type="submit" kind="primary" disabled={busy || !can("procure")}>Record rate</Button>
          </form>
        ))}
        <table>
          <thead>
            <tr>
              <th className={STICKY}>Criterion</th>
              {suppliers.map((s) => (
                <th key={s.quotation_id} className={`min-w-52 font-normal ${best(s)}`}>
                  <div className="text-sm font-semibold text-neutral-900">{s.rank}. {s.supplier.name}</div>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {s.rank === 1 && s.eligible && <Badge tone="green">Recommended</Badge>}
                    {!s.eligible && <Badge tone="red">Not eligible</Badge>}
                    {s.quotation_id === data.lowest_cost_quotation_id && <Badge tone="green">Lowest cost</Badge>}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <Row label="Overall score" suppliers={suppliers}>{(s) => (
              <><strong className="text-lg">{s.score}</strong><div className="text-xs text-neutral-500">
                range {s.score_range[0]}–{s.score_range[1]} · {s.confidence} confidence</div></>
            )}</Row>
            <Row label={`Comparable total (${base}, ${data.basis})`} suppliers={suppliers}>{(s) => (
              <><strong>{s.comparable_total ? money(s.comparable_total, base) : "Not comparable"}</strong>
                <div className="text-xs text-neutral-500">
                  {s.currency} {money(s.cost.total_ex_vat)} + VAT {money(s.cost.vat)} · delivery {money(s.cost.delivery)}
                  {Number(s.cost.discount) > 0 && ` · discount ${money(s.cost.discount)}`}
                  {s.exchange_rate && <div>rate {Number(s.exchange_rate.rate)} ({s.exchange_rate.source}, {s.exchange_rate.as_of.slice(0, 10)})</div>}
                </div></>
            )}</Row>
            {data.items.map((item: Json) => (
              <Row key={item.id} label={`${item.description} × ${qty(item.quantity)}`} suppliers={suppliers}>{(s) => {
                const it = s.items.find((x: Json) => x.request_item_id === item.id);
                if (!it.line) return <span className="text-red-700">No confirmed price</span>;
                return (
                  <><div>{money(it.line.unit_price, s.currency)} each</div>
                    <div className="text-xs text-neutral-500">{it.line.description}</div>
                    {it.differences.map((d: Json) => (
                      <div key={d.spec} className={d.status === "mismatch" ? "text-red-700" : "text-amber-800"}>
                        {d.spec}: {d.status === "not_stated" ? "not stated" : `${d.offered} (required ${d.required})`}
                      </div>
                    ))}</>
                );
              }}</Row>
            ))}
            {criteria.map((key) => (
              <Row key={key} label={`${suppliers[0].criteria[key].label} (${suppliers[0].criteria[key].weight})`} suppliers={suppliers}>{(s) => {
                const c = s.criteria[key];
                return (
                  <><div className="flex items-center gap-2">
                    <div className="h-2 w-24 rounded bg-neutral-200"><div className="grow-x h-2 rounded bg-accent-600" style={{ width: `${c.score ?? 0}%` }} /></div>
                    <span>{c.score ?? <Badge tone="amber">missing</Badge>}</span>
                  </div><div className="text-xs text-neutral-500">{c.explanation}</div></>
                );
              }}</Row>
            ))}
            <Row label="Issues" suppliers={suppliers}>{(s) => (
              <ul className="list-inside list-disc text-xs [&_li]:first-letter:uppercase">
                {s.blockers.map((x: string) => <li key={x} className="text-red-700">{x}</li>)}
                {s.risks.map((x: string) => <li key={x} className="text-amber-800">{x}</li>)}
                {s.missing.map((x: string) => <li key={x}>{x}</li>)}
                {s.notes.map((x: string) => <li key={x} className="text-neutral-500">{x}</li>)}
              </ul>
            )}</Row>
            <Row label="Actions" suppliers={suppliers}>{(s) => (
              <div className="flex flex-wrap gap-2">
                {s.quotation.document_id && <Button onClick={() => view(s.quotation.document_id)}>View source</Button>}
                {can("procure") && <Button onClick={() => setEditing(s)}>Correct data</Button>}
                {can("procure") && request.status === "open" && <Button kind="primary" onClick={() => setChoice(s)}>Request approval</Button>}
              </div>
            )}</Row>
          </tbody>
        </table>
      </Card>

      {editing && (
        <Corrections card={suppliers.find((s) => s.quotation_id === editing.quotation_id) ?? editing}
          items={data.items} act={act} close={() => setEditing(null)} error={error} />
      )}

      {choice && (
        <Card title={`Send ${choice.supplier.name} for approval`}>
          <form className="space-y-2" onSubmit={(e) => {
            const f = formData(e, null);
            void act(async () => {
              await api.post(`/requests/${request.id}/approvals`, { quotation_id: choice.quotation_id, justification: f.justification });
              setChoice(null);
            });
          }}>
            <p>{money(choice.comparable_total, base)} · score {choice.score}. Someone other than you must approve this.</p>
            <Field label={choice.rank === 1 && choice.eligible ? "Justification (optional)" : "Justification (required: not the recommended quotation)"}>
              <textarea name="justification" rows={3} required={!(choice.rank === 1 && choice.eligible)} />
            </Field>
            <ErrorText>{error}</ErrorText>
            <div className="flex gap-2">
              <Button type="submit" kind="primary" disabled={busy}>Send for approval</Button>
              <Button onClick={() => setChoice(null)}>Cancel</Button>
            </div>
          </form>
        </Card>
      )}

      <Approvals request={request} suppliers={suppliers} act={act} error={error} />
      {can("procure") && <Weights requestId={request.id} weights={data.weights} criteria={suppliers[0].criteria} act={act} />}
    </>
  );
}

const STICKY = "sticky left-0 z-10 bg-white max-md:max-w-32 max-md:min-w-32";
/** Tints the recommended quotation's column, top to bottom. */
const best = (s: Json) => (s.rank === 1 && s.eligible ? "bg-accent-50" : "");

function Row({ label, suppliers, children }: { label: string; suppliers: Json[]; children: (s: Json) => React.ReactNode }) {
  return (
    <tr>
      <td className={`max-w-56 font-medium text-neutral-600 ${STICKY}`}>{label}</td>
      {suppliers.map((s) => <td key={s.quotation_id} className={best(s)}>{children(s)}</td>)}
    </tr>
  );
}

function Corrections({ card, items, act, close, error }:
  { card: Json; items: Json[]; act: (fn: () => Promise<unknown>) => Promise<boolean>; close: () => void; error: string }) {
  const q = card.quotation;
  const lines: Json[] = [...card.items.map((i: Json) => i.line).filter(Boolean), ...card.unmatched_lines];
  return (
    <Card title={`Correct extracted data: ${card.supplier.name}`} actions={<Button onClick={close}>Done</Button>}>
      <ErrorText>{error}</ErrorText>
      <form key={`q${q.id}`} className="grid gap-2 md:grid-cols-5" onSubmit={(e) => {
        const f = formData(e, null);
        const changed = Object.fromEntries(Object.entries(f).filter(([k, v]) => String(v ?? "") !== String(q[k] ?? "")));
        if (changed.discount === null) changed.discount = "0";
        if (Object.keys(changed).length) void act(() => api.patch(`/quotations/${q.id}`, changed));
      }}>
        {EDITABLE.map(([key, label, type]) => (
          <Field key={key} label={label}>
            <input name={key} type={type} step="any" defaultValue={q[key] ?? ""} />
          </Field>
        ))}
        <Button type="submit" kind="primary" className="self-end">Save terms</Button>
      </form>
      <h2 className="mt-4">Lines</h2>
      {lines.map((ln) => (
        <form key={`${ln.id}-${ln.match_status}-${ln.unit_price}`} className="mt-2 grid items-end gap-2 md:grid-cols-[2fr_7rem_9rem_2fr_auto]"
          onSubmit={(e) => {
            const f = formData(e, null);
            const body: Json = {};
            if (f.description !== ln.description) body.description = f.description;
            if (f.quantity !== null && Number(f.quantity) !== Number(ln.quantity)) body.quantity = f.quantity;
            if (f.unit_price !== null && Number(f.unit_price) !== Number(ln.unit_price)) body.unit_price = f.unit_price;
            body.request_item_id = f.request_item_id ? Number(f.request_item_id) : null;
            void act(() => api.patch(`/quotation-lines/${ln.id}`, body));
          }}>
          <Field label="Quoted description"><input name="description" defaultValue={ln.description} required /></Field>
          <Field label="Quantity"><input name="quantity" type="number" step="any" defaultValue={ln.quantity ?? ""} /></Field>
          <Field label="Unit price"><input name="unit_price" type="number" step="any" defaultValue={ln.unit_price ?? ""} /></Field>
          <Field label={`Matches requested item (${ln.match_status}, ${Math.round((ln.match_score ?? 0) * 100)}%)`}>
            <select name="request_item_id" defaultValue={ln.request_item_id ?? ""}>
              <option value="">Not one of the requested items</option>
              {items.map((i) => <option key={i.id} value={i.id}>{i.description}</option>)}
            </select>
          </Field>
          <Button type="submit">{ln.match_status === "review" ? "Confirm match" : "Save"}</Button>
        </form>
      ))}
      <form className="mt-3 grid items-end gap-2 border-t border-neutral-200 pt-3 md:grid-cols-[2fr_7rem_9rem_auto]"
        onSubmit={(e) => {
          const form = e.currentTarget;
          const f = formData(e);
          void act(async () => { await api.post(`/quotations/${q.id}/lines`, f); form.reset(); });
        }}>
        <Field label="Add a line that was missed"><input name="description" required /></Field>
        <Field label="Quantity"><input name="quantity" type="number" step="any" required /></Field>
        <Field label="Unit price"><input name="unit_price" type="number" step="any" required /></Field>
        <Button type="submit">Add line</Button>
      </form>
    </Card>
  );
}

function Approvals({ request, suppliers, act, error }:
  { request: Json; suppliers: Json[]; act: (fn: () => Promise<unknown>) => Promise<boolean>; error: string }) {
  const can = useCan();
  if (!request.approvals.length) return null;
  return (
    <Card title="Approval history">
      <ErrorText>{error}</ErrorText>
      {request.approvals.map((a: Json) => (
        <div key={a.id} className="border-b border-neutral-100 py-2">
          <p>
            <Badge>{a.status}</Badge> {suppliers.find((s) => s.quotation_id === a.quotation_id)?.supplier.name} · requested by {a.requested_by_name}
            {a.decided_by_name && ` · decided by ${a.decided_by_name}`}
          </p>
          {a.justification && <p className="text-neutral-600">Justification: {a.justification}</p>}
          {a.comment && <p className="text-neutral-600">Comment: {a.comment}</p>}
          {a.status === "pending" && can("approve") && (
            <form className="mt-2 flex flex-wrap items-end gap-2" onSubmit={(e) => {
              const approve = (e.nativeEvent as SubmitEvent).submitter?.getAttribute("value") === "yes";
              const f = formData(e, null);
              if (!confirm(`${approve ? "Approve" : "Reject"} this quotation? This is recorded in the audit log.`)) return;
              void act(() => api.post(`/approvals/${a.id}/decision`, { approve, comment: f.comment }));
            }}>
              <Field label="Comment"><input name="comment" /></Field>
              <Button type="submit" value="yes" kind="primary">Approve</Button>
              <Button type="submit" value="no" kind="danger">Reject</Button>
            </form>
          )}
          {a.status === "approved" && can("procure") && (
            <form className="mt-2 flex flex-wrap items-end gap-2" onSubmit={(e) => {
              const f = formData(e, null);
              void act(() => api.post(`/approvals/${a.id}/purchase-order`, f));
            }}>
              <Field label="Purchase order number"><input name="number" required /></Field>
              <Field label="Expected delivery date"><input name="expected_date" type="date" /></Field>
              <Button type="submit">Create purchase order</Button>
            </form>
          )}
        </div>
      ))}
    </Card>
  );
}

function Weights({ requestId, weights, criteria, act }:
  { requestId: number; weights: Json; criteria: Json; act: (fn: () => Promise<unknown>) => Promise<boolean> }) {
  return (
    <Card title="Scoring weights for this request">
      <form key={JSON.stringify(weights)} className="flex flex-wrap items-end gap-2" onSubmit={(e) => {
        const f = formData(e);
        void act(() => api.put(`/requests/${requestId}/weights`, { weights: f }));
      }}>
        {Object.entries(weights).map(([k, v]) => (
          <Field key={k} label={criteria[k].label}>
            <input name={k} type="number" min={0} max={1000} step="any" required defaultValue={v as number} className="w-28" />
          </Field>
        ))}
        <Button type="submit">Apply weights</Button>
      </form>
    </Card>
  );
}
