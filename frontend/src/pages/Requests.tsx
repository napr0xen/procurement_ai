import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, money, qty, type Json } from "../api";
import { Badge, Button, Card, Empty, ErrorText, Field, formData, Load, Page, useAction, useCan, useLoad } from "../ui";
import SourceViewer from "../SourceViewer";
import Comparison from "./Comparison";
import { Uploader } from "./Documents";

export function Requests() {
  const list = useLoad("/requests");
  const can = useCan();
  const go = useNavigate();
  const [creating, setCreating] = useState(false);
  const [rows, setRows] = useState([0]);
  const { run, error, busy } = useAction();

  const create = (e: React.FormEvent<HTMLFormElement>) => {
    const f = formData(e, null);
    void run(async () => {
      const r = await api.post("/requests", {
        title: f.title, needed_by: f.needed_by, min_warranty_months: f.min_warranty_months,
        max_delivery_days: f.max_delivery_days,
        items: rows.map((i) => ({ description: f[`d${i}`], quantity: f[`q${i}`], specifications: f[`s${i}`] })),
      });
      go(`/requests/${r.id}`);
    });
  };

  return (
    <Page title="Procurement requests"
      actions={can("procure") && <Button kind="primary" onClick={() => setCreating(!creating)}>{creating ? "Cancel" : "New request"}</Button>}>
      {creating && (
        <Card title="New procurement request">
          <form onSubmit={create} className="space-y-3">
            <div className="grid gap-3 md:grid-cols-4">
              <Field label="Title"><input name="title" required minLength={2} /></Field>
              <Field label="Needed by"><input name="needed_by" type="date" /></Field>
              <Field label="Minimum warranty (months)"><input name="min_warranty_months" type="number" min={0} /></Field>
              <Field label="Maximum delivery (days)"><input name="max_delivery_days" type="number" min={1} /></Field>
            </div>
            {rows.map((i, n) => (
              <fieldset key={i} className="grid gap-2 md:grid-cols-[2fr_8rem_2fr_auto]">
                <Field label={`Item ${n + 1} description`}>
                  <input name={`d${i}`} required minLength={2} placeholder="Dell Latitude 5450, 16GB RAM, 512GB SSD" />
                </Field>
                <Field label="Quantity"><input name={`q${i}`} type="number" required min="0.001" step="any" /></Field>
                <Field label="Further specifications"><input name={`s${i}`} /></Field>
                <Button className="self-end" disabled={rows.length === 1} onClick={() => setRows(rows.filter((x) => x !== i))}>Remove</Button>
              </fieldset>
            ))}
            <ErrorText>{error}</ErrorText>
            <div className="flex gap-2">
              <Button onClick={() => setRows([...rows, Math.max(...rows) + 1])}>Add item</Button>
              <Button kind="primary" type="submit" disabled={busy}>Create request</Button>
            </div>
          </form>
        </Card>
      )}
      <Load of={list}>{(data) => data.length === 0 ? <Empty>No procurement requests yet.</Empty> : (
        <Card>
          <table className="stack">
            <thead><tr><th>Request</th><th>Status</th><th className="num">Quotations</th><th>Needed by</th><th>Created</th></tr></thead>
            <tbody>
              {data.map((r: Json) => (
                <tr key={r.id}>
                  <td><Link className="link font-medium" to={`/requests/${r.id}`}>{r.title}</Link></td>
                  <td data-label="Status"><Badge>{r.status}</Badge></td>
                  <td data-label="Quotations" className="num">{r.quotations}</td>
                  <td data-label="Needed by">{r.needed_by ?? "—"}</td>
                  <td data-label="Created">{r.created_at.slice(0, 10)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}</Load>
    </Page>
  );
}

export function RequestDetail() {
  const { id } = useParams();
  const detail = useLoad(`/requests/${id}`);
  const comparison = useLoad(`/requests/${id}/comparison`);
  const can = useCan();
  const [viewing, setViewing] = useState<number | null>(null);
  const reload = () => { void detail.reload(); void comparison.reload(); };
  const processing = detail.data?.documents.some((d: Json) => d.status === "processing");
  useEffect(() => {
    if (!processing) return;
    const t = setInterval(reload, 1500);
    return () => clearInterval(t);
  }, [processing]);

  return (
    <Load of={detail}>{(r) => (
      <Page title={r.title} actions={<Badge>{r.status}</Badge>}>
        <Card title="Required items">
          <table>
            <thead><tr><th>Description</th><th className="num">Quantity</th><th>Further specifications</th></tr></thead>
            <tbody>
              {r.items.map((i: Json) => (
                <tr key={i.id}><td>{i.description}</td><td className="num">{qty(i.quantity)}</td><td>{i.specifications ?? "—"}</td></tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-neutral-600">
            Minimum warranty: {r.min_warranty_months ?? "not set"} months · Maximum delivery: {r.max_delivery_days ?? "not set"} days
          </p>
        </Card>
        <Card title="Supplier quotation documents">
          {can("procure") && <Uploader requestId={r.id} docType="quotation" onDone={reload} />}
          {r.documents.length === 0 ? <Empty>Upload supplier quotations to compare them.</Empty> : (
            <ul className="mt-2 divide-y divide-neutral-100">
              {r.documents.map((d: Json) => (
                <li key={d.id} className="flex flex-wrap items-center gap-2 py-1.5">
                  <button type="button" className="link py-1" onClick={() => setViewing(d.id)}>{d.filename}</button>
                  <Badge>{d.status}</Badge>
                  {d.error && <span className="text-red-700">{d.error}</span>}
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Load of={comparison}>{(c) => (
          <Comparison data={c} request={r} reload={reload} view={setViewing} />
        )}</Load>
        {viewing !== null && <SourceViewer documentId={viewing} onClose={() => setViewing(null)} />}
      </Page>
    )}</Load>
  );
}

export function Quotations() {
  const list = useLoad("/quotations");
  const [viewing, setViewing] = useState<number | null>(null);
  return (
    <Page title="Supplier quotations">
      <Load of={list}>{(data) => data.length === 0 ? <Empty>Quotations appear here after you upload them to a request.</Empty> : (
        <Card>
          <table className="stack">
            <thead><tr><th>Supplier</th><th>Reference</th><th>Request</th><th className="num">Total stated</th><th>Valid until</th><th>Reviewed</th><th>Source</th></tr></thead>
            <tbody>
              {data.map((q: Json) => (
                <tr key={q.id}>
                  <td className="font-medium">{q.supplier}</td>
                  <td data-label="Reference">{q.reference ?? "—"}</td>
                  <td data-label="Request"><Link className="link" to={`/requests/${q.request_id}`}>{q.request}</Link></td>
                  <td data-label="Total stated" className="num">{money(q.stated_total, q.currency ?? "")}</td>
                  <td data-label="Valid until">{q.valid_until ?? "—"}</td>
                  <td data-label="Reviewed">{q.reviewed ? "Corrected" : "As extracted"}</td>
                  <td>{q.document_id && <Button onClick={() => setViewing(q.document_id)}>View</Button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}</Load>
      {viewing !== null && <SourceViewer documentId={viewing} onClose={() => setViewing(null)} />}
    </Page>
  );
}
