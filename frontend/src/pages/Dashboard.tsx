import { Link } from "react-router";
import { money, type Json } from "../api";
import { Card, Empty, Load, Page, useLoad } from "../ui";

export default function Dashboard() {
  const d = useLoad("/dashboard");
  return (
    <Page title="Dashboard">
      <Load of={d}>{(x) => {
        const tiles: [string, string | number, string][] = [
          ["Active procurement requests", x.active_requests, "/requests"],
          [`Purchase order value (${x.currency})`, money(x.purchase_order_value), "/orders"],
          ["Pending supplier evaluations", x.pending_evaluations, "/requests"],
          ["Outstanding purchase orders", x.outstanding_purchase_orders, "/deliveries"],
          ["Unmatched invoices", x.unmatched_invoices, "/invoices"],
          ["Open discrepancies", x.open_discrepancies, "/risk"],
          ["Open alerts", x.open_alerts, "/risk"],
          [`Estimated savings (${x.currency})`, money(x.estimated_savings), "/reports"],
        ];
        return (
          <>
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {tiles.map(([label, value, to]) => (
                <Link key={label} to={to} className="rounded-lg border border-slate-200 bg-white p-4 hover:border-indigo-400">
                  <div className="text-xs text-slate-500">{label}</div>
                  <div className="mt-1 text-2xl font-semibold">{value}</div>
                </Link>
              ))}
            </div>
            <p className="text-xs text-slate-500">
              {x.savings_definition}
              {x.purchase_orders_without_rate > 0 && ` ${x.purchase_orders_without_rate} order(s) lack an exchange rate and are left out of the value.`}
            </p>
            <Card title="Supplier performance (observed deliveries and invoices)">
              {x.supplier_performance.length === 0 ? <Empty>No delivery or invoice history yet.</Empty> : (
                <ul className="space-y-1">
                  {x.supplier_performance.map((s: Json) => (
                    <li key={s.id} className="flex items-center gap-2">
                      <Link to={`/suppliers/${s.id}`} className="w-64 text-indigo-700 underline">{s.name}</Link>
                      <div className="h-2 w-48 rounded bg-slate-200"><div className="h-2 rounded bg-indigo-600" style={{ width: `${s.score}%` }} /></div>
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
