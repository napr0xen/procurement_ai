import { useEffect, useState } from "react";
import { NavLink, Route, Routes, useLocation } from "react-router";
import { api, token, type Json } from "./api";
import Jump from "./Jump";
import { Icon, Logo, ThreeWay } from "./visuals";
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

const NAV: [string, [string, string, string?][]][] = [
  ["", [["/", "Dashboard"]]],
  ["Buying", [["/requests", "Procurement requests"], ["/documents", "Document centre"],
    ["/quotations", "Supplier quotations"], ["/suppliers", "Suppliers"]]],
  ["Fulfilment", [["/orders", "Purchase orders"], ["/deliveries", "Delivery verification"], ["/invoices", "Invoice reconciliation"]]],
  ["Oversight", [["/risk", "Risks & anomalies"], ["/reports", "Reports & analytics"], ["/assistant", "Assistant"]]],
  ["Administration", [["/settings", "Organisation settings"], ["/users", "Users & permissions", "admin"]]],
];

function SignIn({ onSession }: { onSession: (s: Json) => void }) {
  const [register, setRegister] = useState(false);
  const { run, error, busy } = useAction();
  return (
    <main className="grid min-h-screen lg:grid-cols-2">
      <div className="grid place-items-center p-4">
      <div className="enter w-full max-w-sm rounded-xl border border-neutral-200 bg-white p-6 md:p-8">
      <h1 className="mb-3"><Logo /></h1>
      <p className="mb-1 text-neutral-600">Compare supplier quotations, check deliveries and match invoices</p>
      <h2 className="mb-4 mt-6">{register ? "Create your organisation workspace" : "Sign in to your workspace"}</h2>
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
      <button type="button" className="link mt-4" onClick={() => setRegister(!register)}>
        {register ? "I already have an account" : "Set up a new organisation"}
      </button>
      </div>
      </div>
      <aside aria-label="Example invoice check" className="hidden place-items-center bg-accent-50 p-8 lg:grid">
        <figure className="w-full max-w-md rounded-2xl border border-accent-200 bg-white p-6">
          <figcaption className="mb-4">
            <span className="text-xs text-neutral-500">Example invoice check</span>
            <span className="mt-1 block text-base font-semibold">50 laptops ordered, 45 delivered, 50 billed</span>
          </figcaption>
          <ThreeWay ordered={50} received={45} invoiced={50} />
          <p className="mt-4 text-neutral-600">The 5 undelivered units are flagged for a person to decide. Nothing is paid automatically.</p>
        </figure>
      </aside>
    </main>
  );
}

export function App() {
  const [session, setSession] = useState<Json>(undefined);
  const [menu, setMenu] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => setMenu(false), [pathname]);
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
        <header className="border-b border-neutral-200 bg-white md:sticky md:top-0 md:flex md:h-screen md:w-60 md:shrink-0 md:flex-col md:overflow-y-auto md:border-r md:border-b-0">
          <div className="flex items-center justify-between px-4 py-3">
            <Logo />
            <Button className="md:hidden" aria-expanded={menu} aria-controls="main-nav" onClick={() => setMenu(!menu)}>
              {menu ? "Close" : "Menu"}
            </Button>
          </div>
          <div id="main-nav" className={`${menu ? "flex" : "hidden"} flex-1 flex-col px-2 pb-3 md:flex`}>
            <Jump pages={NAV.flatMap(([, links]) => links).filter(([, , need]) => !need || session.permissions.includes(need)).map(([to, text]) => [to, text])} />
            <nav aria-label="Main">
              {NAV.map(([group, links]) => (
                <div key={group} className="mb-4">
                  {group && <div className="px-2 pb-1 text-xs text-neutral-500">{group}</div>}
                  <ul>
                    {links.filter(([, , need]) => !need || session.permissions.includes(need)).map(([to, text]) => (
                      <li key={to}>
                        <NavLink to={to} end={to === "/"} onClick={() => setMenu(false)} className={({ isActive }) =>
                          `flex items-center gap-2.5 rounded-lg px-2 py-1.5 transition-colors max-md:py-2.5 ${isActive ? "bg-accent-50 font-medium text-accent-800" : "text-neutral-700 hover:bg-neutral-100"}`}>
                          <Icon name={to} />{text}
                        </NavLink>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </nav>
            <div className="mt-auto border-t border-neutral-200 px-2 pt-3 text-xs">
              <div className="font-medium">{session.organisation.name}</div>
              <div className="text-neutral-500">{session.user.name} · {session.user.role}</div>
              <button type="button" className="link mt-2 py-1" onClick={() => { token.clear(); setSession(null); }}>
                Sign out
              </button>
            </div>
          </div>
        </header>
        <main className="mx-auto w-full min-w-0 max-w-7xl flex-1 p-4 md:p-8">
          <div key={pathname} className="enter">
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
          </div>
        </main>
      </div>
    </Session.Provider>
  );
}
