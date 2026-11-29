/**
 * Account status persistence — a status picked in the UI must reach the backend.
 *
 * The real dashboard page runs against an in-memory stand-in for the API that
 * remembers what PATCH /accounts/{id} wrote, so "survives a reload" is decided
 * by the request the page actually sent.
 *
 *   1. A status picked in the table is saved and is still there after a reload.
 *   2. The new status shows at once, but success is announced only when the
 *      server confirms it.
 *   3. A rejected save puts the old status back and passes on the reason.
 *   4. The drawer's status control saves through the same path.
 *   5. An account's control is locked while its save is in flight, so two
 *      writes for one account can never race.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, fireEvent, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import { QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import type { Company, Status } from "@/types/dashboard";
import { createTestQueryClient, WORKSPACE_STORAGE_KEY } from "./workspace-helpers";

vi.mock("@/lib/supabase", () => {
  const session = {
    access_token: "test-token-123",
    user: { id: "user-1", email: "test@test.com" },
  };
  return {
    supabase: {
      auth: {
        getSession: () => Promise.resolve({ data: { session } }),
        onAuthStateChange: () => ({
          data: { subscription: { unsubscribe: () => {} } },
        }),
        signOut: () => Promise.resolve({ error: null }),
      },
    },
  };
});

import { AuthProvider } from "@/auth/AuthProvider";
import { WorkspaceProvider } from "@/auth/WorkspaceProvider";
import { Toaster } from "@/components/ui/toaster";
import { useToast } from "@/hooks/use-toast";
import Index from "@/pages/Index";

// ── In-memory backend ────────────────────────────────────────────────────────

const WORKSPACE = { id: "ws-1", name: "Acme GTM", role: "owner" };

function company(id: string, name: string, status: Status): Company {
  return {
    id,
    name,
    website: `${id}.example.com`,
    industry: "SaaS",
    employeeCount: 120,
    fundingStage: "Series B",
    opportunityScore: 34.5,
    opportunityProbability: 0.35,
    signals: [
      {
        type: "funding",
        description: `${name} raised a Series B`,
        date: "2026-11-10",
        daysAgo: 5,
        scoreContribution: 34.5,
        interpretation: "Fresh budget.",
      },
    ],
    whyNow: "Just raised.",
    recommendedBuyerPersona: ["VP Sales"],
    suggestedOutreachAngle: "Congratulate them on the round.",
    status,
    strategicIntelligence: null,
  };
}

interface PatchCall {
  accountId: string;
  body: { status?: Status };
  headers: Record<string, string>;
}

let accounts: Company[];
let patches: PatchCall[];
/** How the backend answers a PATCH. Default: store the status and confirm it. */
let answerPatch: (call: PatchCall) => Promise<Response>;

function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function storeAndConfirm(call: PatchCall): Response {
  const account = accounts.find((a) => a.id === call.accountId);
  if (!account || !call.body.status) return json({ detail: "Account not found" }, 404);
  account.status = call.body.status;
  return json({ data: { id: account.id, status: account.status } });
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((r) => (resolve = r));
  return { promise, resolve };
}

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem(WORKSPACE_STORAGE_KEY, WORKSPACE.id);
  accounts = [
    company("acct-1", "Acme Robotics", "New"),
    company("acct-2", "Borealis Health", "Reviewing"),
  ];
  patches = [];
  answerPatch = async (call) => storeAndConfirm(call);

  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const { pathname } = new URL(String(input), "http://localhost");
      const method = init?.method ?? "GET";

      if (method === "GET" && pathname === "/workspaces") return json({ data: [WORKSPACE] });
      if (method === "GET" && pathname === "/accounts/dashboard") return json({ data: accounts });

      const account = pathname.match(/^\/accounts\/([^/]+)$/);
      if (method === "PATCH" && account) {
        const call: PatchCall = {
          accountId: account[1],
          body: JSON.parse(String(init?.body)),
          headers: init?.headers as Record<string, string>,
        };
        patches.push(call);
        return answerPatch(call);
      }
      return json({ detail: "Not found" }, 404);
    })
  );
});

afterEach(() => {
  // Toast state is module-level; close anything this test left open.
  const { result } = renderHook(() => useToast());
  act(() => result.current.dismiss());
  vi.unstubAllGlobals();
  localStorage.clear();
});

// ── Page helpers ─────────────────────────────────────────────────────────────

function renderDashboard() {
  return render(
    <QueryClientProvider client={createTestQueryClient()}>
      <MemoryRouter>
        <AuthProvider>
          <WorkspaceProvider>
            <Index />
          </WorkspaceProvider>
        </AuthProvider>
      </MemoryRouter>
      <Toaster />
    </QueryClientProvider>
  );
}

const tableRow = (name: string) => screen.findByRole("row", { name: new RegExp(name) });

/** The status control of a table row (its only button while the menu is closed). */
const statusControl = (row: HTMLElement) => within(row).getByRole("button");

/** Open the status menu inside `scope` and choose `next`. */
function pickStatus(scope: HTMLElement, current: Status, next: Status) {
  fireEvent.click(within(scope).getByRole("button", { name: current }));
  fireEvent.click(within(scope).getByRole("button", { name: next }));
}

const isAnnounced = (text: string | RegExp) => screen.queryAllByText(text).length > 0;

/** Give a request that should NOT happen enough time to happen anyway. */
const settle = () => act(() => new Promise<void>((r) => setTimeout(r, 25)));

// ── Tests ────────────────────────────────────────────────────────────────────

describe("account status", () => {
  it("is saved when picked in the table and is still there after a reload", async () => {
    const view = renderDashboard();
    pickStatus(await tableRow("Acme Robotics"), "New", "Reviewing");

    await waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0].accountId).toBe("acct-1");
    expect(patches[0].body).toEqual({ status: "Reviewing" });
    expect(patches[0].headers).toMatchObject({
      Authorization: "Bearer test-token-123",
      "X-Workspace-Id": "ws-1",
    });
    await waitFor(() => expect(isAnnounced("Status Updated")).toBe(true));

    view.unmount();
    renderDashboard(); // fresh cache, as after a page reload

    expect(statusControl(await tableRow("Acme Robotics"))).toHaveTextContent("Reviewing");
    expect(statusControl(await tableRow("Borealis Health"))).toHaveTextContent("Reviewing");
  });

  it("shows at once but is only announced as saved after the server confirms", async () => {
    const save = deferred<Response>();
    answerPatch = () => save.promise;
    renderDashboard();
    const row = await tableRow("Acme Robotics");

    pickStatus(row, "New", "Dismissed");

    await waitFor(() => expect(statusControl(row)).toHaveTextContent("Dismissed"));
    expect(isAnnounced("Status Updated")).toBe(false);
    expect(patches).toHaveLength(1);

    save.resolve(json({ data: { id: "acct-1", status: "Dismissed" } }));

    await waitFor(() => expect(isAnnounced("Status Updated")).toBe(true));
    expect(statusControl(row)).toHaveTextContent("Dismissed");
  });

  it("goes back to the old value and reports why when the save is rejected", async () => {
    answerPatch = async () => json({ detail: "Database unavailable" }, 500);
    renderDashboard();
    const row = await tableRow("Acme Robotics");

    pickStatus(row, "New", "Reviewing");

    await waitFor(() => expect(isAnnounced(/Database unavailable/)).toBe(true));
    expect(statusControl(row)).toHaveTextContent("New");
    expect(isAnnounced("Status Updated")).toBe(false);
  });

  it("is saved when picked in the account drawer", async () => {
    renderDashboard();
    const row = await tableRow("Borealis Health");
    fireEvent.click(row);
    const drawerHeader = (
      await screen.findByRole("heading", { level: 2, name: "Borealis Health" })
    ).parentElement as HTMLElement;

    pickStatus(drawerHeader, "Reviewing", "Ready for Outreach");

    await waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0].accountId).toBe("acct-2");
    expect(patches[0].body).toEqual({ status: "Ready for Outreach" });
    // Table and drawer show the same, saved value.
    await waitFor(() => expect(statusControl(row)).toHaveTextContent("Ready for Outreach"));
    expect(
      within(drawerHeader).getByRole("button", { name: "Ready for Outreach" })
    ).toBeInTheDocument();
  });

  it("locks an account's control while its save is in flight", async () => {
    const save = deferred<Response>();
    answerPatch = () => save.promise;
    renderDashboard();
    const row = await tableRow("Acme Robotics");
    const otherRow = await tableRow("Borealis Health");

    pickStatus(row, "New", "Reviewing");

    await waitFor(() => expect(statusControl(row)).toBeDisabled());
    expect(statusControl(otherRow)).toBeEnabled();

    save.resolve(json({ data: { id: "acct-1", status: "Reviewing" } }));

    await waitFor(() => expect(statusControl(row)).toBeEnabled());
    expect(patches).toHaveLength(1);
  });

  it("ignores a second change for an account whose save is still in flight", async () => {
    const save = deferred<Response>();
    answerPatch = () => save.promise;
    renderDashboard();
    const row = await tableRow("Acme Robotics");
    // A menu left open in the table before the save starts from the drawer.
    fireEvent.click(statusControl(row));
    fireEvent.click(row);
    const drawerHeader = (
      await screen.findByRole("heading", { level: 2, name: "Acme Robotics" })
    ).parentElement as HTMLElement;
    pickStatus(drawerHeader, "New", "Reviewing");
    await waitFor(() => expect(patches).toHaveLength(1));

    fireEvent.click(within(row).getByRole("button", { name: "Dismissed" }));
    await settle();

    expect(patches).toHaveLength(1);
    save.resolve(json({ data: { id: "acct-1", status: "Reviewing" } }));
    await waitFor(() => expect(isAnnounced("Status Updated")).toBe(true));
    expect(within(drawerHeader).getByRole("button", { name: "Reviewing" })).toBeInTheDocument();
  });

  it("sends nothing when the status picked is the one it already has", async () => {
    renderDashboard();
    const row = await tableRow("Acme Robotics");

    fireEvent.click(statusControl(row));
    // [0] is the control itself, [1] the menu entry for the current status.
    fireEvent.click(within(row).getAllByRole("button", { name: "New" })[1]);
    await settle();

    expect(patches).toHaveLength(0);
    expect(isAnnounced("Status Updated")).toBe(false);
  });
});
