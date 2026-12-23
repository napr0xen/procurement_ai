import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { money, type Json } from "./api";

/** One small chart per product, so different price levels never share an axis. */
export default function PriceChart({ points }: { points: Json[] }) {
  const products = [...new Set(points.map((p) => p.product))] as string[];
  const single = products.every((p) => points.filter((x) => x.product === p).length < 2);
  if (single)
    return (
      <table>
        <thead><tr><th>Product</th><th>Quoted on</th><th className="num">Unit price</th></tr></thead>
        <tbody>{points.map((p) => <tr key={p.product}><td>{p.product}</td><td>{p.date}</td><td className="num">{money(p.price)}</td></tr>)}</tbody>
      </table>
    );
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {products.map((product) => {
        const data = points.filter((p) => p.product === product);
        return (
          <figure key={product}>
            <figcaption className="mb-1 font-medium">{product}</figcaption>
            <ResponsiveContainer width="100%" height={180}>
              <LineChart data={data} margin={{ left: 16, right: 16, top: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" />
                <YAxis domain={["auto", "auto"]} />
                <Tooltip formatter={(v) => money(v)} />
                <Line dataKey="price" name="Unit price" stroke="var(--color-accent-700)" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </figure>
        );
      })}
    </div>
  );
}
