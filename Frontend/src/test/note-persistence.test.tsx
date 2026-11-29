/**
 * Account notes — a note written in the account drawer must reach the backend.
 *
 * The real dashboard page runs against an in-memory stand-in for the API that
 * stores what POST /accounts/{id}/notes sent, so "still there after a reload"
 * is decided by the requests the page actually made.
 *
 *   1. A note is saved, and survives closing the drawer and reloading the page.
 *   2. It is listed and announced only once the server has stored it.
 *   3. A failed save keeps the typed text, says why, and lists nothing.
 *   4. A validation error from the API is reported in words, not "[object Object]".
 *   5. Nothing can be sent while the box is blank or a save is in flight.
 *   6. Existing notes load with author and time; loading, empty and error states.
 *   7. Notes belong to the account they were written on.
 */

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { act, fireEvent, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import type { Company } from "@/types/dashboard";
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
const ME = { id: "user-1", name: "Dana Rep" };

interface ServerNote {
  id: string;
  accountId: string;
  body: string;
  author: { id: string; name: string } | null;
  createdAt: string;
}

function company(id: string, name: string): Company {
  return {
    id,
    name,
    website: `${id}.example.com`,
    industry: "SaaS",
    employeeCount: 120,
    fundingStage: "Series B",
    opportunityScore: 34.5,
    opportunityProbability: 0.35,
    signals: [],
    whyNow: "Just raised.",
    recommendedBuyerPersona: ["VP Sales"],
    suggestedOutreachAngle: "Congratulate them on the round.",
    status: "New",
    strategicIntelligence: null,
  };
}

interface PostCall {
  accountId: string;
  body: unknown;
  headers: Record<string, string>;
}

let accounts: Company[];
let notes: ServerNote[];
let posts: PostCall[];
let nextId: number;
/** How the backend answers GET .../notes. Default: the stored notes, oldest first. */
let answerList: (accountId: string) => Promise<Response>;
/** How the backend answers POST .../notes. Default: store the note and return it. */
let answerPost: (call: PostCall) => Promise<Response>;

function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function listStored(accountId: string): Response {
  return json({ data: notes.filter((n) => n.accountId === accountId) });
}

function storeAndReturn(call: PostCall): Response {
  const note: ServerNote = {
    id: `note-${nextId++}`,
    accountId: call.accountId,
    body: (call.body as { body: string }).body.trim(),
    author: ME,
    createdAt: new Date().toISOString(),
  };
  notes.push(note);
  return json({ data: note }, 201);
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((r) => (resolve = r));
  return { promise, resolve };
}

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem(WORKSPACE_STORAGE_KEY, WORKSPACE.id);
  accounts = [company("acct-1", "Acme Robotics"), company("acct-2", "Borealis Health")];
  notes = [];
  posts = [];
  nextId = 1;
  answerList = async (accountId) => listStored(accountId);
  answerPost = async (call) => storeAndReturn(call);

  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const { pathname } = new URL(String(input), "http://localhost");
      const method = init?.method ?? "GET";

      if (method === "GET" && pathname === "/workspaces") return json({ data: [WORKSPACE] });
      if (method === "GET" && pathname === "/accounts/dashboard") return json({ data: accounts });

      const notesPath = pathname.match(/^\/accounts\/([^/]+)\/notes$/);
      if (notesPath && method === "GET") return answerList(notesPath[1]);
      if (notesPath && method === "POST") {
        const call: PostCall = {
          accountId: notesPath[1],
          body: JSON.parse(String(init?.body)),
          headers: init?.headers as Record<string, string>,
        };
        posts.push(call);
        return answerPost(call);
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

function renderDashboard(client: QueryClient = createTestQueryClient()) {
  return render(
    <QueryClientProvider client={client}>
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

/** Click the account's table row and return its open drawer. */
async function openDrawer(name: string): Promise<HTMLElement> {
  fireEvent.click(await screen.findByRole("row", { name: new RegExp(name) }));
  return screen.findByRole("dialog", { name });
}

const closeDrawer = (drawer: HTMLElement) =>
  fireEvent.click(within(drawer).getByRole("button", { name: "Close" }));

const noteBox = (drawer: HTMLElement) =>
  within(drawer).getByRole("textbox", { name: "New note" }) as HTMLTextAreaElement;
const addButton = (drawer: HTMLElement) => within(drawer).getByRole("button", { name: "Add note" });

function writeNote(drawer: HTMLElement, text: string) {
  fireEvent.change(noteBox(drawer), { target: { value: text } });
  fireEvent.click(addButton(drawer));
}

/** The notes as listed in the drawer, in display order. */
const listedNotes = (drawer: HTMLElement) =>
  within(drawer)
    .queryAllByRole("listitem")
    .map((item) => item.querySelector("p")?.textContent);

const isAnnounced = (text: string | RegExp) => screen.queryAllByText(text).length > 0;

/** Give a request that should NOT happen enough time to happen anyway. */
const settle = () => act(() => new Promise<void>((r) => setTimeout(r, 25)));

// ── Tests ────────────────────────────────────────────────────────────────────

describe("account notes", () => {
  it("are saved, and still there after closing the drawer and after a reload", async () => {
    const view = renderDashboard();
    let drawer = await openDrawer("Acme Robotics");
    await within(drawer).findByText("No notes yet.");

    writeNote(drawer, "  Met their COO at the expo; follow up in January.  ");

    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0].accountId).toBe("acct-1");
    expect(posts[0].body).toEqual({ body: "Met their COO at the expo; follow up in January." });
    expect(posts[0].headers).toMatchObject({
      Authorization: "Bearer test-token-123",
      "X-Workspace-Id": "ws-1",
    });
    await waitFor(() =>
      expect(listedNotes(drawer)).toEqual(["Met their COO at the expo; follow up in January."])
    );
    expect(within(drawer).getByText("Dana Rep")).toBeInTheDocument();
    expect(noteBox(drawer).value).toBe("");
    await waitFor(() => expect(isAnnounced("Note added")).toBe(true));

    closeDrawer(drawer);
    drawer = await openDrawer("Acme Robotics");
    await waitFor(() =>
      expect(listedNotes(drawer)).toEqual(["Met their COO at the expo; follow up in January."])
    );

    view.unmount();
    renderDashboard(); // fresh cache, as after a page reload
    drawer = await openDrawer("Acme Robotics");
    await waitFor(() =>
      expect(listedNotes(drawer)).toEqual(["Met their COO at the expo; follow up in January."])
    );
  });

  it("is listed and announced only after the server has stored it", async () => {
    const save = deferred<Response>();
    answerPost = () => save.promise;
    renderDashboard();
    const drawer = await openDrawer("Acme Robotics");
    await within(drawer).findByText("No notes yet.");

    writeNote(drawer, "Pricing call booked");

    await waitFor(() => expect(addButton(drawer)).toBeDisabled());
    expect(listedNotes(drawer)).toEqual([]);
    expect(isAnnounced("Note added")).toBe(false);

    save.resolve(
      json(
        {
          data: {
            id: "note-9",
            accountId: "acct-1",
            body: "Pricing call booked",
            author: ME,
            createdAt: "2026-11-20T15:04:00Z",
          },
        },
        201
      )
    );

    await waitFor(() => expect(listedNotes(drawer)).toEqual(["Pricing call booked"]));
    expect(isAnnounced("Note added")).toBe(true);
    expect(noteBox(drawer).value).toBe("");
  });

  it("keeps the typed text and says why when the save fails", async () => {
    answerPost = async () => json({ detail: "Database unavailable" }, 500);
    renderDashboard();
    const drawer = await openDrawer("Acme Robotics");
    await within(drawer).findByText("No notes yet.");

    writeNote(drawer, "Do not lose this");

    await waitFor(() => expect(isAnnounced(/Database unavailable/)).toBe(true));
    expect(isAnnounced("Note not saved")).toBe(true);
    expect(isAnnounced("Note added")).toBe(false);
    expect(noteBox(drawer).value).toBe("Do not lose this");
    expect(listedNotes(drawer)).toEqual([]);
    expect(within(drawer).getByText("No notes yet.")).toBeInTheDocument();
    expect(addButton(drawer)).toBeEnabled(); // the user can try again
  });

  it("reports an API validation error in words", async () => {
    answerPost = async () =>
      json(
        {
          detail: [
            {
              type: "string_too_long",
              loc: ["body", "body"],
              msg: "String should have at most 5000 characters",
              input: "…",
            },
          ],
        },
        422
      );
    renderDashboard();
    const drawer = await openDrawer("Acme Robotics");
    await within(drawer).findByText("No notes yet.");

    writeNote(drawer, "x");

    await waitFor(() =>
      expect(isAnnounced(/String should have at most 5000 characters/)).toBe(true)
    );
    expect(isAnnounced(/object Object/)).toBe(false);
  });

  it("cannot be sent while blank or while a save is in flight", async () => {
    const save = deferred<Response>();
    answerPost = () => save.promise;
    renderDashboard();
    const drawer = await openDrawer("Acme Robotics");
    await within(drawer).findByText("No notes yet.");

    expect(addButton(drawer)).toBeDisabled();
    fireEvent.change(noteBox(drawer), { target: { value: "   \n  " } });
    expect(addButton(drawer)).toBeDisabled();
    fireEvent.click(addButton(drawer));
    await settle();
    expect(posts).toHaveLength(0);

    writeNote(drawer, "Only once");
    await waitFor(() => expect(posts).toHaveLength(1));
    fireEvent.click(addButton(drawer));
    await settle();
    expect(posts).toHaveLength(1);

    save.resolve(storeAndReturn(posts[0]));
    await waitFor(() => expect(listedNotes(drawer)).toEqual(["Only once"]));
  });

  it("shows existing notes oldest first, with author and time", async () => {
    notes = [
      {
        id: "n-1",
        accountId: "acct-1",
        body: "Intro call went well",
        author: { id: "user-2", name: "Sam Lead" },
        createdAt: "2026-11-02T09:30:00Z",
      },
      {
        id: "n-2",
        accountId: "acct-1",
        body: "Sent the case study",
        author: null,
        createdAt: "2026-11-20T15:04:00Z",
      },
    ];
    renderDashboard();
    const drawer = await openDrawer("Acme Robotics");

    await waitFor(() =>
      expect(listedNotes(drawer)).toEqual(["Intro call went well", "Sent the case study"])
    );
    const [first, second] = within(drawer).getAllByRole("listitem");
    expect(within(first).getByText("Sam Lead")).toBeInTheDocument();
    expect(within(second).getByText("Unknown author")).toBeInTheDocument();
    const time = second.querySelector("time");
    expect(time).toHaveAttribute("dateTime", "2026-11-20T15:04:00Z");
    expect(time?.textContent).toMatch(/2026/);
  });

  it("shows a loading state, then a retryable error when notes cannot be loaded", async () => {
    const firstLoad = deferred<Response>();
    answerList = () => firstLoad.promise;
    renderDashboard();
    const drawer = await openDrawer("Acme Robotics");

    expect(await within(drawer).findByText("Loading notes…")).toBeInTheDocument();
    firstLoad.resolve(json({ detail: "Database unavailable" }, 500));

    const retry = await within(drawer).findByRole("button", { name: "Retry" });
    expect(within(drawer).getByText(/Couldn't load notes/)).toBeInTheDocument();
    expect(within(drawer).queryByText("No notes yet.")).not.toBeInTheDocument();

    notes = [
      {
        id: "n-1",
        accountId: "acct-1",
        body: "Back again",
        author: ME,
        createdAt: "2026-11-02T09:30:00Z",
      },
    ];
    answerList = async (accountId) => listStored(accountId);
    fireEvent.click(retry);

    await waitFor(() => expect(listedNotes(drawer)).toEqual(["Back again"]));
  });

  it("belong to the account they were written on", async () => {
    // Cache like the app does (src/lib/query-client.ts): data stays fresh for
    // 30 s and is kept after the drawer closes, so a cache shared between
    // accounts would show up here instead of being refetched away.
    renderDashboard(
      new QueryClient({
        defaultOptions: { queries: { retry: false, staleTime: 30_000 }, mutations: { retry: false } },
      })
    );
    let drawer = await openDrawer("Acme Robotics");
    await within(drawer).findByText("No notes yet.");
    writeNote(drawer, "Only about Acme");
    await waitFor(() => expect(listedNotes(drawer)).toEqual(["Only about Acme"]));
    closeDrawer(drawer);

    drawer = await openDrawer("Borealis Health");

    expect(await within(drawer).findByText("No notes yet.")).toBeInTheDocument();
    expect(listedNotes(drawer)).toEqual([]);
  });
});
