import { useContext } from "react";
import { api, type Json } from "../api";
import { Badge, Button, Card, ErrorText, Field, formData, label, Load, Page, Saved, Session, useAction, useCan, useLoad } from "../ui";

const ORG: [string, string, string][] = [
  ["name", "Organisation name", "text"], ["trn", "Tax registration number", "text"], ["base_currency", "Base currency", "text"],
  ["vat_rate", "Default VAT %", "number"], ["match_auto", "Auto-match threshold (0–1)", "number"],
  ["match_review", "Review threshold (0–1)", "number"], ["price_tolerance_pct", "Price tolerance %", "number"],
  ["qty_tolerance_pct", "Quantity tolerance %", "number"], ["max_advance_pct", "Largest usual advance %", "number"],
];

const WEIGHTS: Record<string, string> = {
  price: "Price competitiveness", compliance: "Specification compliance", delivery: "Delivery lead time",
  warranty: "Warranty", payment: "Payment terms", history: "Supplier history",
};

export function Settings() {
  const session = useContext(Session);
  const can = useCan();
  const org = session.organisation;
  const weights = useLoad("/weights");
  const rates = useLoad("/exchange-rates");
  const audit = useLoad(can("admin") ? "/audit" : null);
  const { run, error, busy, saved } = useAction();
  const admin = can("admin");
  return (
    <Page title="Organisation settings">
      <ErrorText>{error}</ErrorText>
      <Saved when={saved} />
      <Card title="Organisation and rules">
        <form className="grid gap-3 md:grid-cols-3" onSubmit={(e) => {
          const f = formData(e, null);
          void run(async () => {
            await api.patch("/organisation", { ...f, trn: f.trn ?? "", compare_incl_vat: f.compare_incl_vat === "on" });
            await session.refresh();
          });
        }}>
          {ORG.map(([key, label, type]) => (
            <Field key={key} label={label}><input name={key} type={type} step="any" defaultValue={org[key] ?? ""} disabled={!admin} /></Field>
          ))}
          <label className="flex items-center gap-2"><input type="checkbox" name="compare_incl_vat" defaultChecked={org.compare_incl_vat} disabled={!admin} />Compare quotations including VAT</label>
          {admin && <Button type="submit" kind="primary" className="justify-self-start self-end" disabled={busy}>Save settings</Button>}
        </form>
        <p className="mt-2 text-xs text-neutral-500">VAT treatment depends on the supply. Confirm rates with your tax adviser; this product does not certify tax compliance.</p>
      </Card>
      <Card title="Default scoring weights">
        <Load of={weights}>{(w) => (
          <form key={JSON.stringify(w)} className="flex flex-wrap items-end gap-2" onSubmit={(e) => {
            const f = formData(e);
            void run(async () => { await api.put("/weights", { weights: f }); await weights.reload(); });
          }}>
            {Object.entries(w).map(([k, v]) => (
              <Field key={k} label={WEIGHTS[k] ?? label(k)}><input name={k} type="number" min={0} step="any" required defaultValue={v as number} disabled={!admin} className="w-28" /></Field>
            ))}
            {admin && <Button type="submit">Save weights</Button>}
          </form>
        )}</Load>
      </Card>
      <Card title="Exchange rates">
        {can("procure") && (
          <form className="mb-3 flex flex-wrap items-end gap-2" onSubmit={(e) => {
            const form = e.currentTarget;
            const f = formData(e);
            void run(async () => {
              await api.post("/exchange-rates", { ...f, as_of: new Date(f.as_of).toISOString() });
              form.reset();
              await rates.reload();
            });
          }}>
            <Field label="Currency"><input name="currency" pattern="[A-Z]{3}" required className="w-20" /></Field>
            <Field label={`Rate to ${org.base_currency}`}><input name="rate" type="number" step="any" required /></Field>
            <Field label="Rate date"><input name="as_of" type="date" required /></Field>
            <Field label="Source"><input name="source" required minLength={2} /></Field>
            <Button type="submit">Record rate</Button>
          </form>
        )}
        <Load of={rates}>{(data) => (
          <table>
            <thead><tr><th>Currency</th><th>Rate</th><th>As of</th><th>Source</th></tr></thead>
            <tbody>{data.map((r: Json) => <tr key={r.id}><td>{r.currency} → {r.base}</td><td>{Number(r.rate)}</td><td>{r.as_of.slice(0, 10)}</td><td>{r.source}</td></tr>)}</tbody>
          </table>
        )}</Load>
      </Card>
      {admin && (
        <Card title="Audit log (latest 200)">
          <Load of={audit}>{(data) => (
            <table>
              <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Record</th></tr></thead>
              <tbody>{data.map((e: Json) => <tr key={e.id}><td>{e.created_at.slice(0, 19).replace("T", " ")}</td><td>{e.user}</td><td>{e.action}</td><td>{e.subject_type} {e.subject_id}</td></tr>)}</tbody>
            </table>
          )}</Load>
        </Card>
      )}
    </Page>
  );
}

const PERMISSIONS = ["read", "procure", "approve", "finance", "admin"];

export function Users() {
  const can = useCan();
  const users = useLoad(can("admin") ? "/users" : null);
  const roles = useLoad(can("admin") ? "/roles" : null);
  const { run, error, busy, saved } = useAction();
  if (!can("admin")) return <ErrorText>Only administrators can manage users.</ErrorText>;
  const act = (fn: () => Promise<unknown>) => run(async () => { await fn(); await users.reload(); await roles.reload(); });
  return (
    <Page title="Users & permissions">
      <ErrorText>{error}</ErrorText>
      <Saved when={saved} />
      <Load of={roles}>{(r) => (
        <>
          <Card title="Add a user">
            <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => {
              const form = e.currentTarget;
              const f = formData(e);
              void act(async () => { await api.post("/users", { ...f, role_id: Number(f.role_id) }); form.reset(); });
            }}>
              <Field label="Name"><input name="name" required /></Field>
              <Field label="Email"><input name="email" type="email" required autoComplete="off" /></Field>
              <Field label="Initial password"><input name="password" type="password" required minLength={10} autoComplete="new-password" /></Field>
              <Field label="Role"><select name="role_id">{r.map((x: Json) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field>
              <Button type="submit" kind="primary" disabled={busy}>Add user</Button>
            </form>
          </Card>
          <Card title="Users">
            <Load of={users}>{(data) => (
              <table className="stack">
                <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th></tr></thead>
                <tbody>
                  {data.map((u: Json) => (
                    <tr key={u.id}>
                      <td className="font-medium">{u.name}</td><td className="wrap-anywhere">{u.email}</td>
                      <td data-label="Role">
                        <select aria-label={`Role for ${u.name}`} value={u.role_id} onChange={(e) => void act(() => api.patch(`/users/${u.id}`, { role_id: Number(e.target.value) }))}>
                          {r.map((x: Json) => <option key={x.id} value={x.id}>{x.name}</option>)}
                        </select>
                      </td>
                      <td><div className="flex items-center gap-2">
                        <Badge tone={u.active ? "green" : "grey"}>{u.active ? "active" : "disabled"}</Badge>
                        <Button onClick={() => { if (confirm(`${u.active ? "Disable" : "Enable"} ${u.name}?`)) void act(() => api.patch(`/users/${u.id}`, { active: !u.active })); }}>
                          {u.active ? "Disable" : "Enable"}
                        </Button>
                      </div></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}</Load>
          </Card>
          <Card title="Role permissions">
            <table>
              <thead><tr><th>Role</th>{PERMISSIONS.map((p) => <th key={p}>{label(p)}</th>)}</tr></thead>
              <tbody>
                {r.map((role: Json) => (
                  <tr key={role.id}>
                    <td>{role.name}</td>
                    {PERMISSIONS.map((p) => (
                      <td key={p}>
                        <input type="checkbox" aria-label={`${role.name} ${p}`} checked={role.permissions.includes(p)} disabled={role.name === "Administrator"}
                          onChange={(e) => void act(() => api.put(`/roles/${role.id}`, {
                            permissions: e.target.checked ? [...role.permissions, p] : role.permissions.filter((x: string) => x !== p),
                          }))} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </>
      )}</Load>
    </Page>
  );
}
