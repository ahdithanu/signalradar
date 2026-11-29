/**
 * Notes on one account: the stored list and adding to it.
 *
 * Adding is not optimistic. The typed text stays in the box until the server
 * has stored the note, so a failed save loses nothing and the list never
 * shows a note the server does not have. On success the server's copy (with
 * its id, author and time) is appended to the cached list.
 */

import {
  useMutation,
  useQuery,
  useQueryClient,
  type MutateOptions,
} from "@tanstack/react-query";
import { useCallback } from "react";
import { api } from "@/api/client";
import { toast } from "@/hooks/use-toast";
import type { AccountNote } from "@/types/notes";

export const accountNotesKey = (accountId: string | null) =>
  ["account-notes", accountId] as const;

export function useAccountNotes(accountId: string | null, accountName: string) {
  const queryClient = useQueryClient();

  const notes = useQuery({
    queryKey: accountNotesKey(accountId),
    queryFn: async () => (await api.listAccountNotes(accountId as string)).data,
    enabled: accountId !== null,
  });

  const { mutate, isPending: isAdding } = useMutation({
    mutationFn: (body: string) => api.addAccountNote(accountId as string, body),

    // These run even if the drawer was closed while the save was in flight.
    onSuccess: ({ data: note }) => {
      const key = accountNotesKey(note.accountId);
      if (queryClient.getQueryData<AccountNote[]>(key)) {
        queryClient.setQueryData<AccountNote[]>(key, (list) => [...(list ?? []), note]);
      } else {
        // The list never loaded; fetch it whole rather than show one note.
        void queryClient.invalidateQueries({ queryKey: key });
      }
      toast({ title: "Note added", description: `Note saved for ${accountName}` });
    },

    onError: (error) => {
      toast({
        variant: "destructive",
        title: "Note not saved",
        description: `Couldn't save the note for ${accountName}: ${error.message}`,
      });
    },
  });

  const addNote = useCallback(
    (body: string, options?: MutateOptions<{ data: AccountNote }, Error, string>) => {
      const text = body.trim();
      if (!text || accountId === null) return;
      mutate(text, options);
    },
    [mutate, accountId]
  );

  return { notes, addNote, isAdding };
}
