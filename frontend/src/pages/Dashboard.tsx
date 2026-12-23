import { Link } from "react-router";
import { money, type Json } from "../api";
import { Card, Empty, Load, Page, useLoad } from "../ui";

export default function Dashboard() {
  const d = useLoad("/dashboard");
  return (
    <Page title="Dashboard">
      <Load of={d}>{(x) => {
        const queue: [string, number, string][] = [
          ["Unmatched invoices", x.unmatched_invoices, "/invoices"],
          ["Open discrepancies", x.open_discrepancies, "/risk"],
          ["Open alerts", x.open_alerts, "/risk"],
          ["Pending supplier evaluations", x.pending_evaluations, "/requests"],
          ["Outstanding purchase orders", x.outstanding_purchase_orders, "/deliveries"],
          ["Active procurement requests", x.active_requests, "/requests"],
        ];
        return (
          <>
            <div className="grid gap-5 lg:grid-cols-[3fr_2fr]">
              <Card title="Work queue">
                <ul className="divide-y divide-neutral-100">
                  {queue.map(([text, count, to]) => (
                    <li key={text}>
                      <Link to={to} className="-mx-2 flex items-center justify-between gap-3 rounded-lg px-2 py-2.5 hover:bg-neutral-100">
                        <span className={count ? "" : "text-neutral-500"}>{text}</span>
                        <span className={`text-lg ${count ? "font-semibold" : "text-neutral-500"}`}>{count}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </Card>
              <Card title={`Spend (${x.currency})`}>
                <dl className="space-y-5">
                  <div>
                    <dt className="text-neutral-500">Purchase order value</dt>
                    <dd className="text-3xl font-semibold"><Link to="/orders" className="hover:underline">{money(x.purchase_order_value)}</Link></dd>
                    {x.purchase_orders_without_rate > 0 && (
                      <dd className="text-xs text-amber-800">{x.purchase_orders_without_rate} order(s) lack an exchange rate and are left out of the value.</dd>
                    )}
                  </div>
                  <div>
                    <dt className="text-neutral-500">Estimated savings</dt>
                    <dd className="text-xl font-semibold"><Link to="/reports" className="hover:underline">{money(x.estimated_savings)}</Link></dd>
                    <dd className="mt-1 max-w-prose text-xs text-neutral-500">{x.savings_definition}</dd>
                  </div>
                </dl>
              </Card>
            </div>
            <Card title="Supplier performance (observed deliveries and invoices)">
              {x.supplier_performance.length === 0 ? <Empty>No delivery or invoice history yet.</Empty> : (
                <ul className="space-y-1">
                  {x.supplier_performance.map((s: Json) => (
                    <li key={s.id} className="flex items-center gap-3 py-1">
                      <Link to={`/suppliers/${s.id}`} className="link w-64 min-w-0 flex-1 md:flex-none">{s.name}</Link>
                      <div className="h-2 w-24 rounded md:w-48 bg-neutral-200"><div className="h-2 rounded bg-accent-600" style={{ width: `${s.score}%` }} /></div>
                      <span>{s.score}%</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </>
        );
      }}</Load>
    </Page>
  );
}
