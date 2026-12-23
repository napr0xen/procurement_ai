import { download, money, type Json } from "../api";
import { Button, Card, Empty, ErrorText, Load, Page, useAction, useLoad } from "../ui";

export default function Reports() {
  const requests = useLoad("/requests");
  const dashboard = useLoad("/dashboard");
  const { run, error } = useAction();
  return (
    <Page title="Reports & analytics">
      <ErrorText>{error}</ErrorText>
      <Card title="Supplier comparison reports">
        <Load of={requests}>{(data) => {
          const ready = data.filter((r: Json) => r.quotations > 0);
          return ready.length === 0 ? <Empty>No request has quotations yet.</Empty> : (
            <ul className="divide-y divide-neutral-100">
              {ready.map((r: Json) => (
                <li key={r.id} className="flex items-center gap-2 py-1.5">
                  <span className="mr-auto">{r.title} ({r.quotations} quotations)</span>
                  <Button onClick={() => void run(() => download(`/requests/${r.id}/report.pdf`, `comparison-${r.id}.pdf`))}>Download PDF</Button>
                </li>
              ))}
            </ul>
          );
        }}</Load>
      </Card>
      <Card title="Estimated savings on approved requests">
        <Load of={dashboard}>{(d) => (
          <>
            {d.estimated_savings_basis.length === 0 ? <Empty>No approved requests with two or more comparable quotations.</Empty> : (
              <table>
                <thead><tr><th>Request</th><th>Estimated saving ({d.currency})</th></tr></thead>
                <tbody>{d.estimated_savings_basis.map((x: Json) => <tr key={x.request}><td>{x.request}</td><td>{money(x.amount)}</td></tr>)}</tbody>
              </table>
            )}
            <p className="mt-2 text-xs text-neutral-500">{d.savings_definition}</p>
          </>
        )}</Load>
      </Card>
    </Page>
  );
}
