import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { money, type Json } from "./api";

/** One small chart per product, so different price levels never share an axis. */
export default function PriceChart({ points }: { points: Json[] }) {
  const products = [...new Set(points.map((p) => p.product))] as string[];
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
                <Line dataKey="price" name="Unit price" stroke="#4338ca" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </figure>
        );
      })}
    </div>
  );
}
