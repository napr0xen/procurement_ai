import { lazy, Suspense } from "react";
import { Link, useParams } from "react-router";
import { api, type Json } from "../api";
import { Button, Card, Empty, ErrorText, Field, formData, label, Load, Page, useAction, useCan, useLoad } from "../ui";

const PriceChart = lazy(() => import("../PriceChart"));

export function Suppliers() {
  const list = useLoad("/suppliers");
  const can = useCan();
  const { run, error, busy } = useAction();
  return (
    <Page title="Suppliers">
      {can("procure") && (
        <Card title="Add a supplier">
          <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => {
            const form = e.currentTarget;
            const body = formData(e, null);
            void run(async () => { await api.post("/suppliers", body); form.reset(); await list.reload(); });
          }}>
            <Field label="Name"><input name="name" required minLength={2} /></Field>
            <Field label="TRN (15 digits)"><input name="trn" pattern="\d{15}" /></Field>
            <Field label="Country code"><input name="country" pattern="[A-Z]{2}" placeholder="AE" /></Field>
            <Field label="Currency"><input name="currency" pattern="[A-Z]{3}" placeholder="AED" /></Field>
            <Button type="submit" kind="primary" disabled={busy}>Add</Button>
          </form>
          <ErrorText>{error}</ErrorText>
        </Card>
      )}
      <Load of={list}>{(data) => data.length === 0 ? <Empty>No suppliers yet.</Empty> : (
        <Card>
          <table className="stack">
            <thead><tr><th>Name</th><th>TRN</th><th>Country</th><th>Currency</th></tr></thead>
            <tbody>
              {data.map((s: Json) => (
                <tr key={s.id}>
                  <td><Link to={`/suppliers/${s.id}`} className="link font-medium">{s.name}</Link></td>
                  <td data-label="TRN">{s.trn ?? "—"}</td><td data-label="Country">{s.country ?? "—"}</td><td data-label="Currency">{s.currency ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}</Load>
    </Page>
  );
}

export function SupplierProfile() {
  const { id } = useParams();
  const profile = useLoad(`/suppliers/${id}/profile`);
  const can = useCan();
  const { run, error } = useAction();
  return (
    <Load of={profile}>{(p) => (
      <Page title={p.supplier.name}>
        <Card title="Observed history">
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
            {Object.entries(p.observed).map(([k, v]) => (
              <div key={k}>
                <dt className="text-xs text-neutral-500">{label(k)}</dt>
                <dd className="text-lg font-semibold">{Array.isArray(v) ? v.join(", ") || "—" : (v as string) ?? "—"}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-3 text-xs text-neutral-500">Predictions: {p.predictions}</p>
        </Card>
        <Card title="Quoted price history">
          {p.price_history.length === 0 ? <Empty>No confirmed quoted prices.</Empty> : <Suspense fallback={<p role="status">Loading…</p>}><PriceChart points={p.price_history} /></Suspense>}
        </Card>
        <Card title="Contacts">
          {p.contacts.map((c: Json) => <p key={c.id}>{c.name} · {c.email ?? "—"} · {c.phone ?? "—"}</p>)}
          {can("procure") && (
            <form className="mt-2 flex flex-wrap items-end gap-2" onSubmit={(e) => {
              const form = e.currentTarget;
              const body = formData(e, null);
              void run(async () => { await api.post(`/suppliers/${id}/contacts`, body); form.reset(); await profile.reload(); });
            }}>
              <Field label="Contact name"><input name="name" required /></Field>
              <Field label="Email"><input name="email" type="email" /></Field>
              <Field label="Phone"><input name="phone" /></Field>
              <Button type="submit">Add contact</Button>
            </form>
          )}
          <ErrorText>{error}</ErrorText>
        </Card>
        <p className="text-xs text-neutral-500">Prices are in the organisation's base currency.</p>
      </Page>
    )}</Load>
  );
}
