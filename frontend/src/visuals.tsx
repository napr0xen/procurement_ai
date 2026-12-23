import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { qty, type Json } from "./api";

const PATHS: Record<string, string> = {
  "/": "M2 9h5V2H2zM9 14h5V7H9zM2 14h5v-3H2zM9 5h5V2H9z",
  "/requests": "M3 2h10v12H3zM5.5 5h5M5.5 8h5M5.5 11h3",
  "/documents": "M4 2h5l3 3v9H4zM9 2v3h3",
  "/quotations": "M2 3h12v8H7l-3 3v-3H2zM5 6h6M5 8.5h4",
  "/suppliers": "M2 14V6l4 2.5V6l4 2.5V2h4v12z",
  "/orders": "M2 3h2l1.5 7.5h7L14 5H4.5M6 13.5h.01M12 13.5h.01",
  "/deliveries": "M1.5 4h8v7h-8zM9.5 7h3l2 2.5V11h-5M4 12.5h.01M11.5 12.5h.01",
  "/invoices": "M3 2h10v12l-2-1.3L9 14l-2-1.3L5 14l-2-1.3zM5.5 5.5h5M5.5 8.5h5",
  "/risk": "M8 2 14.5 13.5h-13zM8 6.5v3M8 11.5h.01",
  "/reports": "M2 2v12h12M5 11V8M8 11V5M11 11V7",
  "/assistant": "M2 3h12v9H9l-3 2.5V12H2zM6 7.5h.01M8 7.5h.01M10 7.5h.01",
  "/settings": "M2 4.5h6M11 4.5h3M2 11.5h3M8 11.5h6M9.5 3v3M6.5 10v3",
  "/users": "M6 7.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM1.5 14c0-2.500 2-4 4.500-4s4.500 1.500 4.500 4M11 3a2.500 2.500 0 0 1 0 4.500M12 10.200c1.500.500 2.500 1.800 2.500 3.800",
  search: "M7 12A5 5 0 1 0 7 2a5 5 0 0 0 0 10zM10.500 10.500 14 14",
  upload: "M8 11V2.500M4.500 6 8 2.500 11.500 6M2.500 10.500V14h11v-3.500",
};

export const Icon = ({ name, className = "" }: { name: string; className?: string }) => (
  <svg aria-hidden viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.5"
    strokeLinecap="round" strokeLinejoin="round" className={`shrink-0 ${className}`}>
    <path d={PATHS[name]} />
  </svg>
);

/** Three lines that agree, with a tick: order, delivery, invoice. */
export const Logo = () => (
  <span className="flex items-center gap-2 text-base font-semibold">
    <svg aria-hidden viewBox="0 0 24 24" width="24" height="24">
      <rect width="24" height="24" rx="6" className="fill-accent-700" />
      <path d="M6 8h8M6 12h8M6 16h5M14 16l2 2 3-4" fill="none" stroke="white" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
    ProcureVision AI
  </span>
);

export const EmptyArt = () => (
  <svg aria-hidden viewBox="0 0 96 64" width="96" height="64" className="mx-auto mb-3 text-neutral-300" fill="white" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round">
    <path d="M14 14h34v42H14z" transform="rotate(-8 31 35)" />
    <path d="M48 14h34v42H48z" transform="rotate(8 65 35)" />
    <path d="M31 6h26l8 8v44H31z" />
    <path d="M57 6v8h8" fill="none" />
    <path d="M38 24h20M38 32h20M38 40h12" fill="none" className="text-accent-200" stroke="currentColor" />
  </svg>
);

/** The work, in the order it happens. A count above zero is something waiting. */
export function Pipeline({ stages }: { stages: { label: string; count: number; to: string; icon: string; alert?: boolean }[] }) {
  return (
    <ol className="grid gap-1 lg:grid-flow-col lg:auto-cols-fr lg:gap-0">
      {stages.map((s, i) => {
        const tone = !s.count ? "border-neutral-200 text-neutral-500 bg-white"
          : s.alert ? "border-amber-500 text-amber-800 bg-amber-50" : "border-accent-600 text-accent-800 bg-accent-50";
        return (
          <li key={s.label} className="relative enter" style={{ animationDelay: `${i * 50}ms` }}>
            {i > 0 && <span aria-hidden className="absolute top-8 right-1/2 hidden h-px w-full bg-neutral-200 lg:block" />}
            <Link to={s.to} className="group relative flex items-center gap-3 rounded-xl p-3 transition-colors hover:bg-neutral-100 lg:flex-col lg:gap-2 lg:text-center">
              <span className={`relative grid size-10 place-items-center rounded-full border-2 transition-transform duration-200 ease-out-expo group-hover:scale-110 ${tone}`}>
                <Icon name={s.icon} />
              </span>
              <span className={`text-2xl font-semibold max-lg:order-last max-lg:ml-auto ${s.count ? "" : "text-neutral-500"}`}>{s.count}</span>
              <span className="text-xs text-neutral-600">{s.label}</span>
            </Link>
          </li>
        );
      })}
    </ol>
  );
}

const SHADES = ["bg-accent-800", "bg-accent-600", "bg-accent-400", "bg-accent-300", "bg-accent-200", "bg-neutral-400"];

/** Points each criterion adds to the overall score; the rest is what the server assumed for missing data. */
export function contributions(s: Json) {
  const list = Object.entries(s.criteria as Record<string, Json>);
  const total = list.reduce((n, [, c]) => n + c.weight, 0) || 1;
  const parts = list.map(([key, c]) => ({ key, label: c.label as string, points: ((c.score ?? 0) * c.weight) / total }));
  return { parts, assumed: Math.max(0, s.score - parts.reduce((n, p) => n + p.points, 0)) };
}

export function ScoreBreakdown({ suppliers }: { suppliers: Json[] }) {
  const [active, setActive] = useState("");
  const keys = Object.entries(suppliers[0].criteria as Record<string, Json>);
  const dim = (key: string) => (active && active !== key ? "opacity-20" : "");
  return (
    <figure className="mb-5">
      <figcaption className="mb-2 font-medium">How each score adds up, out of 100</figcaption>
      <ul className="space-y-2">
        {suppliers.map((s) => {
          const { parts, assumed } = contributions(s);
          const shown = parts.find((p) => p.key === active);
          return (
            <li key={s.quotation_id} className="grid items-center gap-x-3 gap-y-1 sm:grid-cols-[14rem_1fr_5rem]">
              <span className="truncate">{s.supplier.name}</span>
              <span className="flex h-5 overflow-hidden rounded-md bg-neutral-100">
                {parts.map((p, i) => (
                  <span key={p.key} title={`${p.label}: ${p.points.toFixed(1)}`} style={{ width: `${p.points}%` }}
                    onPointerEnter={() => setActive(p.key)} onPointerLeave={() => setActive("")}
                    className={`grow-x border-r border-white transition-opacity ${SHADES[i % SHADES.length]} ${dim(p.key)}`} />
                ))}
                {assumed > 0.05 && <span title={`Assumed for missing data: ${assumed.toFixed(1)}`} style={{ width: `${assumed}%` }} className={`grow-x hatch ${dim("assumed")}`} />}
              </span>
              <span className="num font-semibold">{shown ? `+${shown.points.toFixed(1)}` : s.score}</span>
            </li>
          );
        })}
      </ul>
      <div className="mt-3 flex flex-wrap gap-1 text-xs">
        {[...keys.map(([k, c]) => [k, c.label]), ["assumed", "Assumed (data missing)"]].map(([key, text], i) => (
          <button key={key} type="button" onPointerEnter={() => setActive(key)} onPointerLeave={() => setActive("")}
            onFocus={() => setActive(key)} onBlur={() => setActive("")}
            className={`flex items-center gap-1.5 rounded-md px-2 py-1 transition-colors hover:bg-neutral-100 ${active === key ? "bg-neutral-100" : ""}`}>
            <span aria-hidden className={`size-2.5 rounded-sm ${key === "assumed" ? "hatch" : SHADES[i % SHADES.length]}`} />{text}
          </button>
        ))}
      </div>
    </figure>
  );
}

/** Ordered, received and invoiced on one scale. Whatever is billed beyond receipt is hatched red. */
export function ThreeWay({ ordered, received, invoiced }: { ordered: unknown; received: unknown; invoiced: unknown }) {
  const [o, r, i] = [ordered, received, invoiced].map((v) => Number(v ?? 0));
  const max = Math.max(o, r, i) || 1;
  const bar = (text: string, value: number, shade: string, excess = 0): ReactNode => (
    <div className="grid grid-cols-[4.5rem_1fr_3rem] items-center gap-2">
      <span className="text-neutral-500">{text}</span>
      <span className="flex h-2.5 overflow-hidden rounded-full bg-neutral-100">
        <span className={`grow-x ${shade}`} style={{ width: `${((value - excess) / max) * 100}%` }} />
        {excess > 0 && <span className="grow-x hatch-red" style={{ width: `${(excess / max) * 100}%` }} />}
      </span>
      <span className="num">{qty(value)}</span>
    </div>
  );
  return (
    <div className="w-full max-w-md space-y-1 text-xs">
      {bar("Ordered", o, "bg-neutral-400")}
      {bar("Received", r, "bg-accent-600")}
      {bar("Invoiced", i, "bg-accent-800", Math.max(0, i - r))}
    </div>
  );
}

export const Progress = ({ value, of }: { value: unknown; of: unknown }) => (
  <span aria-hidden className="mt-1 block h-1.5 w-full min-w-16 overflow-hidden rounded-full bg-neutral-100">
    <span className={`grow-x block h-full ${Number(value) >= Number(of) ? "bg-emerald-600" : "bg-accent-600"}`}
      style={{ width: `${Math.min(100, (Number(value) / (Number(of) || 1)) * 100)}%` }} />
  </span>
);
