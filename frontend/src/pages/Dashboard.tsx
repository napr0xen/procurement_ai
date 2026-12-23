import { Link } from "react-router";
import { money, type Json } from "../api";
import { Card, Empty, Load, Page, useLoad } from "../ui";
import { Pipeline } from "../visuals";

export default function Dashboard() {
  const d = useLoad("/dashboard");
  return (
    <Page title="Dashboard">
      <Load of={d}>{(x) => {
        return (
          <>
            <Card title="Where the work is">
              <Pipeline stages={[
                { label: "Active procurement requests", count: x.active_requests, to: "/requests", icon: "/requests" },
                { label: "Pending supplier evaluations", count: x.pending_evaluations, to: "/requests", icon: "/quotations" },
                { label: "Outstanding purchase orders", count: x.outstanding_purchase_orders, to: "/deliveries", icon: "/deliveries" },
                { label: "Unmatched invoices", count: x.unmatched_invoices, to: "/invoices", icon: "/invoices", alert: true },
                { label: "Open discrepancies", count: x.open_discrepancies, to: "/risk", icon: "/risk", alert: true },
                { label: "Open alerts", count: x.open_alerts, to: "/risk", icon: "/risk", alert: true },
              ]} />
            </Card>
            <div className="grid gap-5 lg:grid-cols-[2fr_3fr]">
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
            <Card title="Supplier performance (observed deliveries and invoices)">
              {x.supplier_performance.length === 0 ? <Empty>No delivery or invoice history yet.</Empty> : (
                <ul className="space-y-1">
                  {x.supplier_performance.map((s: Json) => (
                    <li key={s.id} className="flex items-center gap-3 py-1">
                      <Link to={`/suppliers/${s.id}`} className="link w-64 min-w-0 flex-1 md:flex-none">{s.name}</Link>
                      <div className="h-2 w-24 rounded md:w-48 bg-neutral-200"><div className="grow-x h-2 rounded bg-accent-600" style={{ width: `${s.score}%` }} /></div>
                      <span>{s.score}%</span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            </div>
          </>
        );
      }}</Load>
    </Page>
  );
}
