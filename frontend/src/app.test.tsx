// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { errorText, money } from "./api";
import { contributions } from "./visuals";

const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

afterEach(() => { cleanup(); vi.unstubAllGlobals(); sessionStorage.clear(); });

describe("formatting", () => {
  it("shows missing money as a dash, not zero", () => {
    expect(money(null)).toBe("—");
    expect(money("1234.5", "AED")).toBe("AED 1,234.50");
  });
  it("flattens validation errors", () => {
    expect(errorText([{ loc: ["body", "email"], msg: "invalid" }], "x")).toBe("email: invalid");
  });
});

describe("sign in", () => {
  it("shows the server's error", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => reply({ detail: "Email or password is incorrect" }, 401)));
    render(<MemoryRouter><App /></MemoryRouter>);
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "a@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("incorrect"));
  });

  it("opens the workspace and hides administration from non-administrators", async () => {
    sessionStorage.setItem("pv-token", "t");
    vi.stubGlobal("fetch", vi.fn(async (url: string) => reply(url.endsWith("/auth/me")
      ? { user: { name: "Vee", role: "Viewer" }, organisation: { name: "Org" }, permissions: ["read"] }
      : { currency: "AED", active_requests: 3, supplier_performance: [], estimated_savings: "0", savings_definition: "",
          purchase_order_value: "0", pending_evaluations: 0, outstanding_purchase_orders: 0, unmatched_invoices: 0,
          open_discrepancies: 0, open_alerts: 0, purchase_orders_without_rate: 0 })));
    render(<MemoryRouter><App /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText("Active procurement requests")).toBeTruthy());
    expect(screen.queryByText("Users & permissions")).toBeNull();
  });
});

describe("recovery", () => {
  it("offers to try again when a page fails to load", async () => {
    sessionStorage.setItem("pv-token", "t");
    let calls = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => url.endsWith("/auth/me")
      ? reply({ user: { name: "Vee", role: "Viewer" }, organisation: { name: "Org" }, permissions: ["read"] })
      : (calls++, reply({ detail: "Server is busy" }, 503))));
    render(<MemoryRouter><App /></MemoryRouter>);
    const before = await screen.findByRole("button", { name: "Try again" }).then((b) => (fireEvent.click(b), 1));
    await waitFor(() => expect(calls).toBeGreaterThan(before));
  });
});

describe("score breakdown", () => {
  it("adds up to the server's score, with missing data shown as assumed", () => {
    const { parts, assumed } = contributions({ score: 70, criteria: {
      price: { weight: 60, score: 100, label: "Price" }, warranty: { weight: 40, score: null, label: "Warranty" },
    } });
    expect(parts.map((p) => p.points)).toEqual([60, 0]);
    expect(assumed).toBe(10);
  });
});
