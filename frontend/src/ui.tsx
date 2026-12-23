import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, type Json } from "./api";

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

/** Run an action; show its error instead of losing it. */
export function useAction() {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try {
      await fn();
      return true;
    } catch (e) {
      setError((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { run, error, busy };
}

export function Load({ of, children }: { of: ReturnType<typeof useLoad>; children: (d: Json) => ReactNode }) {
  if (of.error) return <ErrorText>{of.error}</ErrorText>;
  if (of.data === undefined) return <p className="p-4 text-slate-500" role="status">Loading…</p>;
  return <>{children(of.data)}</>;
}

export const ErrorText = ({ children }: { children: ReactNode }) =>
  children ? <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-red-800">{children}</p> : null;

export const Empty = ({ children }: { children: ReactNode }) =>
  <p className="rounded-lg border border-dashed border-slate-300 p-6 text-center text-slate-500">{children}</p>;

export const Card = ({ title, actions, children }: { title?: ReactNode; actions?: ReactNode; children: ReactNode }) => (
  <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-xs">
    {(title || actions) && (
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2>{title}</h2>
        <div className="flex flex-wrap gap-2">{actions}</div>
      </div>
    )}
    <div className="overflow-x-auto">{children}</div>
  </section>
);

export const Page = ({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) => (
  <div className="space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h1>{title}</h1>
      <div className="flex gap-2">{actions}</div>
    </div>
    {children}
  </div>
);

export function Button({ kind = "plain", ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { kind?: "plain" | "primary" | "danger" }) {
  const styles = {
    plain: "border border-slate-300 bg-white hover:bg-slate-100",
    primary: "bg-indigo-700 text-white hover:bg-indigo-800",
    danger: "bg-red-700 text-white hover:bg-red-800",
  }[kind];
  return <button type="button" {...props} className={`rounded-md px-3 py-1.5 font-medium disabled:opacity-50 ${styles} ${props.className ?? ""}`} />;
}

const TONES: Record<string, string> = {
  green: "bg-emerald-100 text-emerald-800", amber: "bg-amber-100 text-amber-900",
  red: "bg-red-100 text-red-800", grey: "bg-slate-100 text-slate-700",
};
const STATUS: Record<string, string> = {
  processed: "green", matched: "green", approved: "green", cleared: "green", auto: "green", confirmed: "green", high: "red",
  processing: "amber", review: "amber", partial: "amber", pending: "amber", medium: "amber", awaiting_approval: "amber", held: "amber",
  failed: "red", unmatched: "red", rejected: "red", disputed: "red",
};
export const Badge = ({ children, tone }: { children: string; tone?: string }) => (
  <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${TONES[tone ?? STATUS[children] ?? "grey"]}`}>
    {children.replaceAll("_", " ")}
  </span>
);

export const Field = ({ label, children }: { label: string; children: ReactNode }) => (
  <label className="flex flex-col gap-1">
    <span className="text-xs font-medium text-slate-600">{label}</span>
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
