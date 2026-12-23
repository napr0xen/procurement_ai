import { useState } from "react";
import { api, type Json } from "../api";
import { Badge, Button, Card, Empty, ErrorText, Field, label, Load, Page, useAction, useCan, useLoad } from "../ui";

const CATEGORIES: Record<string, string> = {
  discrepancy: "Confirmed discrepancies", rule: "Business rule violations",
  statistical: "Statistical anomalies", risk: "Potential procurement risks",
};

export default function Risk() {
  const list = useLoad("/alerts");
  const can = useCan();
  const { run, error, busy } = useAction();
  const [status, setStatus] = useState("open");
  const review = can("procure") || can("finance") || can("approve");
  return (
    <Page title="Risks & anomalies"
      actions={<Button kind="primary" disabled={busy} onClick={() => void run(async () => { await api.post("/alerts/scan"); await list.reload(); })}>
        {busy ? "Checking…" : "Run checks"}</Button>}>
      <p className="text-neutral-600">These are prompts for a person to check. An unusual value is not evidence of fraud.</p>
      <Field label="Show">
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="w-40">
          <option value="open">Open</option><option value="confirmed">Confirmed</option><option value="dismissed">Dismissed</option>
        </select>
      </Field>
      <ErrorText>{error}</ErrorText>
      <Load of={list}>{(data) => {
        const shown = data.filter((a: Json) => a.status === status);
        if (!shown.length) return <Empty>Nothing {status}. Run checks after adding documents.</Empty>;
        return Object.entries(CATEGORIES).map(([key, title]) => {
          const rows = shown.filter((a: Json) => a.category === key);
          return rows.length > 0 && (
            <Card key={key} title={`${title} (${rows.length})`}>
              <ul className="divide-y divide-neutral-100">
                {rows.map((a: Json) => (
                  <li key={a.id} className="flex flex-wrap items-start gap-2 py-2">
                    <Badge>{a.severity}</Badge>
                    <div className="min-w-0 flex-1 basis-64">
                      <p>{a.message}</p>
                      <p className="text-xs text-neutral-500">
                        {label(a.subject_type)} {a.subject_id} · {label(a.code)}
                        {Object.entries(a.evidence).map(([k, v]) => ` · ${label(k)}: ${v}`)}
                      </p>
                    </div>
                    {review && a.status !== "confirmed" && <Button onClick={() => void run(async () => { await api.post(`/alerts/${a.id}/review`, { status: "confirmed" }); await list.reload(); })}>Confirm</Button>}
                    {review && a.status !== "dismissed" && <Button onClick={() => void run(async () => { await api.post(`/alerts/${a.id}/review`, { status: "dismissed" }); await list.reload(); })}>Dismiss</Button>}
                    {review && a.status !== "open" && <Button onClick={() => void run(async () => { await api.post(`/alerts/${a.id}/review`, { status: "open" }); await list.reload(); })}>Reopen</Button>}
                  </li>
                ))}
              </ul>
            </Card>
          );
        });
      }}</Load>
    </Page>
  );
}
