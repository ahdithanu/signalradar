/**
 * Workspace recovery tests — failure paths that must never corrupt state.
 *
 *   1. A persisted workspace selection survives a page reload.
 *   2. A failed GET /workspaces is an error, not "this user has no workspaces"
 *      (which would auto-create a duplicate workspace).
 *   3. "Try again" after a failed auto-create actually retries.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { type ReactNode } from "react";
import { WORKSPACE_STORAGE_KEY } from "./workspace-helpers";

vi.mock("@/lib/supabase", () => {
  const session = {
    access_token: "test-token-123",
    user: { id: "user-1", email: "test@test.com" },
  };
  return {
    supabase: {
      auth: {
        // Resolve on a later tick, like the real client restoring a session.
        getSession: () =>
          new Promise((resolve) => setTimeout(() => resolve({ data: { session } }), 5)),
        onAuthStateChange: () => ({
          data: { subscription: { unsubscribe: () => {} } },
        }),
        signOut: () => Promise.resolve({ error: null }),
      },
    },
  };
});

vi.mock("@/lib/query-client", () => ({
  queryClient: null,
  clearQueryCache: () => {},
}));

import { AuthProvider } from "@/auth/AuthProvider";
import { WorkspaceProvider, useWorkspace } from "@/auth/WorkspaceProvider";
import { WorkspaceGate } from "@/auth/WorkspaceGate";

type FetchImpl = (url: string, opts?: RequestInit) => Promise<Response>;
let fetchImpl: FetchImpl;
let posts = 0;

function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function Providers({ children }: { children: ReactNode }) {
  return (
    <AuthProvider>
      <WorkspaceProvider>{children}</WorkspaceProvider>
    </AuthProvider>
  );
}

function ActiveWorkspace() {
  const { activeWorkspaceId } = useWorkspace();
  return <span data-testid="ws-active">{activeWorkspaceId ?? "null"}</span>;
}

const TWO_WORKSPACES = [
  { id: "ws-1", name: "First", role: "owner" },
  { id: "ws-2", name: "Second", role: "member" },
];

beforeEach(() => {
  localStorage.clear();
  posts = 0;
  fetchImpl = async () => json({ data: [] });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === "POST") posts++;
      return fetchImpl(typeof input === "string" ? input : input.toString(), init);
    })
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("persisted workspace selection", () => {
  it("survives a reload when the user belongs to several workspaces", async () => {
    localStorage.setItem(WORKSPACE_STORAGE_KEY, "ws-2");
    fetchImpl = async () => json({ data: TWO_WORKSPACES });

    render(
      <Providers>
        <WorkspaceGate>
          <span data-testid="app">app</span>
        </WorkspaceGate>
        <ActiveWorkspace />
      </Providers>
    );

    // Goes straight back into the stored workspace — no selector.
    await waitFor(() => expect(screen.getByTestId("app")).toBeInTheDocument());
    expect(screen.getByTestId("ws-active").textContent).toBe("ws-2");
    expect(localStorage.getItem(WORKSPACE_STORAGE_KEY)).toBe("ws-2");
    expect(screen.queryByText("Select workspace")).not.toBeInTheDocument();
  });
});

describe("GET /workspaces failure", () => {
  it("shows a retryable error and never auto-creates a workspace", async () => {
    let healthy = false;
    fetchImpl = async (_url, opts) => {
      if (opts?.method === "POST") return json({ data: { id: "dup", name: "My Workspace", role: "owner" } }, 201);
      return healthy
        ? json({ data: [{ id: "ws-1", name: "First", role: "owner" }] })
        : json({ detail: "Bad gateway" }, 502);
    };

    render(
      <Providers>
        <WorkspaceGate>
          <span data-testid="app">app</span>
        </WorkspaceGate>
      </Providers>
    );

    const retry = await screen.findByRole("button", { name: /retry/i });
    expect(posts).toBe(0);
    expect(screen.queryByTestId("app")).not.toBeInTheDocument();

    healthy = true;
    fireEvent.click(retry);

    await waitFor(() => expect(screen.getByTestId("app")).toBeInTheDocument());
    expect(posts).toBe(0);
    expect(localStorage.getItem(WORKSPACE_STORAGE_KEY)).toBe("ws-1");
  });
});

describe("first-workspace creation failure", () => {
  it("'Try again' re-attempts the creation", async () => {
    let created = false;
    fetchImpl = async (_url, opts) => {
      if (opts?.method === "POST") {
        if (posts === 1) return json({ detail: "Database unavailable" }, 500);
        created = true;
        return json({ data: { id: "ws-new", name: "My Workspace", role: "owner" } }, 201);
      }
      return json({ data: created ? [{ id: "ws-new", name: "My Workspace", role: "owner" }] : [] });
    };

    render(
      <Providers>
        <WorkspaceGate>
          <span data-testid="app">app</span>
        </WorkspaceGate>
      </Providers>
    );

    fireEvent.click(await screen.findByRole("button", { name: /try again/i }));

    await waitFor(() => expect(screen.getByTestId("app")).toBeInTheDocument());
    expect(posts).toBe(2);
  });
});
