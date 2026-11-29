/**
 * Shape returned by GET and POST /accounts/{id}/notes.
 * Mirrors AccountNoteOut in Backend/app/schemas/account.py.
 */
export interface AccountNote {
  id: string;
  accountId: string;
  body: string;
  /** null when the author's user record has since been removed. */
  author: { id: string; name: string } | null;
  /** ISO 8601 timestamp with time zone, set by the server. */
  createdAt: string;
}

/** Longest note the API accepts, in characters. */
export const NOTE_MAX_LENGTH = 5000;
