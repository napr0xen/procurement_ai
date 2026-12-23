import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, type Json } from "./api";
import { EmptyArt } from "./visuals";

export const Session = createContext<Json>(null);
export const useCan = () => {
  const s = useContext(Session);
  return (p: string) => s.permissions.includes(p);
};

export function useLoad(path: string | null) {
  const [state, setState] = useState<{ data?: Json; error?: string }>({});
  const reload = useCallback(async () => {
    if (!path) return;
    try {
      setState({ data: await api.get(path) });
    } catch (e) {
      setState({ error: (e as Error).message });
    }
  }, [path]);
  useEffect(() => { setState({}); void reload(); }, [reload]);
  return { ...state, reload, loading: !!path && state.data === undefined && !state.error };
}

/** "vat_rate" -> "VAT rate", for field names and codes that arrive from the API. */
export const label = (s: string) =>
  s.replaceAll("_", " ").replace(/\b(vat|trn|grn|rfq|sno|pct|po)\b/g, (w) => (w === "pct" ? "%" : w === "sno" ? "serial no." : w.toUpperCase()))
    .replace(/^./, (c) => c.toUpperCase());

/** Run an action; show its error instead of losing it. */
export function useAction() {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(0); // counts successes, so each one is announced
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try {
      await fn();
      setSaved((n) => n + 1);
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { run, error, busy, saved };
}

export function Load({ of, children }: { of: ReturnType<typeof useLoad>; children: (d: Json) => ReactNode }) {
  if (of.error)
    return (
      <div className="flex flex-wrap items-center gap-2">
        <ErrorText>{of.error}</ErrorText>
        <Button onClick={() => void of.reload()}>Try again</Button>
      </div>
    );
  if (of.data === undefined) return <p className="p-4 text-neutral-500" role="status">Loading…</p>;
  return <>{children(of.data)}</>;
}

export function Saved({ when }: { when: number }) {
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (!when) return;
    setShown(true);
    const t = setTimeout(() => setShown(false), 3000);
    return () => clearTimeout(t);
  }, [when]);
  return (
    <div role="status" className="pointer-events-none fixed inset-x-0 bottom-4 z-30 flex justify-center">
      {shown && <span className="enter rounded-lg bg-neutral-900 px-4 py-2 font-medium text-white">Saved</span>}
    </div>
  );
}

export const ErrorText = ({ children }: { children: ReactNode }) =>
  children ? <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-red-800">{children}</p> : null;

export const Empty = ({ children }: { children: ReactNode }) => (
  <div className="enter rounded-xl border border-dashed border-neutral-300 p-8 text-center text-neutral-500">
    <EmptyArt />
    <p>{children}</p>
  </div>
);

export const Card = ({ title, actions, children }: { title?: ReactNode; actions?: ReactNode; children: ReactNode }) => (
  <section className="rounded-xl border border-neutral-200 bg-white p-4 md:p-5">
    {(title || actions) && (
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2>{title}</h2>
        <div className="flex flex-wrap items-center gap-2">{actions}</div>
      </div>
    )}
    <div className="overflow-x-auto">{children}</div>
  </section>
);

export function Page({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) {
  useEffect(() => { document.title = `${title} · ProcureVision AI`; }, [title]);
  return (
  <div className="space-y-5">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h1>{title}</h1>
      <div className="flex items-center gap-2">{actions}</div>
    </div>
    {children}
  </div>
  );
}

export function Button({ kind = "plain", ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { kind?: "plain" | "primary" | "danger" }) {
  const styles = {
    plain: "border border-neutral-300 bg-white hover:bg-neutral-100",
    primary: "border border-transparent bg-accent-700 text-white hover:bg-accent-800",
    danger: "border border-transparent bg-red-700 text-white hover:bg-red-800",
  }[kind];
  return <button type="button" {...props} className={`min-h-9 rounded-lg px-3 py-1.5 font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${styles} ${props.className ?? ""}`} />;
}

const TONES: Record<string, string> = {
  green: "bg-emerald-100 text-emerald-800", amber: "bg-amber-100 text-amber-900",
  red: "bg-red-100 text-red-800", grey: "bg-neutral-100 text-neutral-700",
};
const STATUS: Record<string, string> = {
  processed: "green", matched: "green", approved: "green", cleared: "green", auto: "green", confirmed: "green", high: "red",
  processing: "amber", review: "amber", partial: "amber", pending: "amber", medium: "amber", awaiting_approval: "amber", held: "amber",
  failed: "red", unmatched: "red", rejected: "red", disputed: "red",
};
export const Badge = ({ children, tone }: { children: string; tone?: string }) => (
  <span className={`inline-block whitespace-nowrap rounded-lg px-2 py-0.5 text-xs font-medium ${TONES[tone ?? STATUS[children] ?? "grey"]}`}>
    {label(children)}
  </span>
);

export const Field = ({ label, children }: { label: string; children: ReactNode }) => (
  <label className="flex min-w-0 flex-col gap-1">
    <span className="text-xs font-medium text-neutral-600">{label}</span>
    {children}
  </label>
);

/** Values of a submitted form, with empty inputs dropped or turned into null. */
export function formData(e: React.FormEvent<HTMLFormElement>, emptyAs: null | undefined = undefined) {
  e.preventDefault();
  return Object.fromEntries(
    [...new FormData(e.currentTarget)].map(([k, v]) => [k, v === "" ? emptyAs : v]),
  ) as Record<string, any>;
}
