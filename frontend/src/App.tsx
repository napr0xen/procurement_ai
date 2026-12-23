import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router";
import { api, token, type Json } from "./api";
import { Button, Empty, ErrorText, Field, formData, Session, useAction } from "./ui";
import Assistant from "./pages/Assistant";
import Dashboard from "./pages/Dashboard";
import Documents from "./pages/Documents";
import { Deliveries, Invoices, Orders } from "./pages/Purchasing";
import Reports from "./pages/Reports";
import { Quotations, RequestDetail, Requests } from "./pages/Requests";
import Risk from "./pages/Risk";
import { Settings, Users } from "./pages/Settings";
import { SupplierProfile, Suppliers } from "./pages/Suppliers";

const NAV: [string, string, string?][] = [
  ["/", "Dashboard"], ["/requests", "Procurement requests"], ["/documents", "Document centre"],
  ["/quotations", "Supplier quotations"], ["/suppliers", "Suppliers"], ["/orders", "Purchase orders"],
  ["/deliveries", "Delivery verification"], ["/invoices", "Invoice reconciliation"], ["/risk", "Risks & anomalies"],
  ["/reports", "Reports & analytics"], ["/assistant", "Assistant"], ["/settings", "Organisation settings"],
  ["/users", "Users & permissions", "admin"],
];

function SignIn({ onSession }: { onSession: (s: Json) => void }) {
  const [register, setRegister] = useState(false);
  const { run, error, busy } = useAction();
  return (
    <main className="mx-auto mt-16 max-w-sm rounded-lg border border-slate-200 bg-white p-6 shadow-xs">
      <h1 className="mb-1">ProcureVision AI</h1>
      <p className="mb-4 text-slate-600">{register ? "Create your organisation workspace" : "Sign in to your workspace"}</p>
      <form
        className="flex flex-col gap-3"
        onSubmit={(e) => {
          const body = formData(e);
          void run(async () => {
            const s = await api.post(register ? "/auth/register" : "/auth/login", body);
            token.set(s.token);
            onSession(s);
          });
        }}
      >
        {register && (
          <>
            <Field label="Organisation name"><input name="organisation" required minLength={2} /></Field>
            <Field label="Your name"><input name="name" required autoComplete="name" /></Field>
          </>
        )}
        <Field label="Email"><input name="email" type="email" required autoComplete="email" /></Field>
        <Field label={register ? "Password (10 characters or more)" : "Password"}>
          <input name="password" type="password" required minLength={register ? 10 : 1}
            autoComplete={register ? "new-password" : "current-password"} />
        </Field>
        <ErrorText>{error}</ErrorText>
        <Button kind="primary" type="submit" disabled={busy}>{register ? "Create workspace" : "Sign in"}</Button>
      </form>
      <button type="button" className="mt-4 text-indigo-700 underline" onClick={() => setRegister(!register)}>
        {register ? "I already have an account" : "Set up a new organisation"}
      </button>
    </main>
  );
}

export function App() {
  const [session, setSession] = useState<Json>(undefined);
  const refresh = () => api.get("/auth/me").then(setSession);
  useEffect(() => {
    if (!token.get()) setSession(null);
    else refresh().catch(() => { token.clear(); setSession(null); });
  }, []);
  if (session === undefined) return <p className="p-8" role="status">Loading…</p>;
  if (!session) return <SignIn onSession={setSession} />;
  return (
    <Session.Provider value={{ ...session, refresh }}>
      <div className="min-h-screen md:flex">
        <nav aria-label="Main" className="bg-slate-900 p-3 text-slate-200 md:w-56 md:shrink-0">
          <div className="px-2 pb-3 font-semibold text-white">ProcureVision AI</div>
          <ul className="flex flex-wrap gap-1 md:flex-col">
            {NAV.filter(([, , need]) => !need || session.permissions.includes(need)).map(([to, label]) => (
              <li key={to}>
                <NavLink to={to} end={to === "/"} className={({ isActive }) =>
                  `block rounded-md px-2 py-1.5 ${isActive ? "bg-indigo-600 text-white" : "hover:bg-slate-800"}`}>
                  {label}
                </NavLink>
              </li>
            ))}
          </ul>
          <div className="mt-4 border-t border-slate-700 px-2 pt-3 text-xs">
            <div>{session.organisation.name}</div>
            <div className="text-slate-400">{session.user.name} · {session.user.role}</div>
            <button type="button" className="mt-2 underline" onClick={() => { token.clear(); setSession(null); }}>
              Sign out
            </button>
          </div>
        </nav>
        <main className="min-w-0 flex-1 p-4 md:p-6">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/requests" element={<Requests />} />
            <Route path="/requests/:id" element={<RequestDetail />} />
            <Route path="/documents" element={<Documents />} />
            <Route path="/quotations" element={<Quotations />} />
            <Route path="/suppliers" element={<Suppliers />} />
            <Route path="/suppliers/:id" element={<SupplierProfile />} />
            <Route path="/orders" element={<Orders />} />
            <Route path="/deliveries" element={<Deliveries />} />
            <Route path="/invoices" element={<Invoices />} />
            <Route path="/risk" element={<Risk />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/assistant" element={<Assistant />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/users" element={<Users />} />
            <Route path="*" element={<Empty>Page not found.</Empty>} />
          </Routes>
        </main>
      </div>
    </Session.Provider>
  );
}
