/**
 * Saving an account's pipeline status.
 *
 * The dashboard query cache is the single source of truth for what status an
 * account shows. A change is written there at once (so the UI responds even
 * when the backend is slow to wake), sent to PATCH /accounts/{id}, and put
 * back if the server rejects it.
 *
 * At most one save per account is in flight: `savingIds` lets the UI lock that
 * account's control, and `updateStatus` ignores a second change until the
 * first settles. That keeps two writes for one account from racing and makes
 * the rollback exact.
 */

import { useCallback, useMemo } from "react";
import {
  useMutation,
  useMutationState,
  useQueryClient,
  type QueryClient,
} from "@tanstack/react-query";
import { api } from "@/api/client";
import { toast } from "@/hooks/use-toast";
import { DASHBOARD_QUERY_KEY } from "@/hooks/useDashboard";
import type { Company, Status } from "@/types/dashboard";

const STATUS_MUTATION_KEY = ["account-status"] as const;

interface StatusChange {
  companyId: string;
  status: Status;
}

function cachedCompany(queryClient: QueryClient, companyId: string): Company | undefined {
  return queryClient
    .getQueryData<Company[]>(DASHBOARD_QUERY_KEY)
    ?.find((c) => c.id === companyId);
}

function setCachedStatus(queryClient: QueryClient, companyId: string, status: Status): void {
  queryClient.setQueryData<Company[]>(DASHBOARD_QUERY_KEY, (companies) =>
    companies?.map((c) => (c.id === companyId ? { ...c, status } : c))
  );
}

export function useAccountStatus() {
  const queryClient = useQueryClient();

  const { mutate } = useMutation({
    mutationKey: STATUS_MUTATION_KEY,
    mutationFn: ({ companyId, status }: StatusChange) =>
      api.updateAccountStatus(companyId, status),

    onMutate: async ({ companyId, status }) => {
      // A dashboard fetch already in flight would overwrite the new value.
      await queryClient.cancelQueries({ queryKey: DASHBOARD_QUERY_KEY });
      const company = cachedCompany(queryClient, companyId);
      setCachedStatus(queryClient, companyId, status);
      return { previous: company?.status, name: company?.name ?? "Account" };
    },

    onSuccess: ({ data }, _change, context) => {
      // Show what the server stored, not what we hoped it stored.
      setCachedStatus(queryClient, data.id, data.status);
      toast({
        title: "Status Updated",
        description: `${context?.name ?? "Account"} status changed to ${data.status}`,
      });
    },

    onError: (error, { companyId }, context) => {
      if (context?.previous) setCachedStatus(queryClient, companyId, context.previous);
      toast({
        variant: "destructive",
        title: "Status not saved",
        description: `Couldn't update ${context?.name ?? "the account"}: ${error.message}`,
      });
    },
  });

  const pendingIds = useMutationState({
    filters: { mutationKey: STATUS_MUTATION_KEY, status: "pending" },
    select: (mutation) => (mutation.state.variables as StatusChange).companyId,
  });
  const savingIds = useMemo(() => new Set(pendingIds), [pendingIds]);

  const updateStatus = useCallback(
    (companyId: string, status: Status) => {
      // Checked against the mutation cache, not `savingIds`, so a change made
      // before the next render (or from a menu left open) is still caught.
      const alreadySaving =
        queryClient.isMutating({
          mutationKey: STATUS_MUTATION_KEY,
          predicate: (m) =>
            (m.state.variables as StatusChange | undefined)?.companyId === companyId,
        }) > 0;
      if (alreadySaving) return;
      // Re-picking the current status is not a change: no request, no toast.
      if (cachedCompany(queryClient, companyId)?.status === status) return;
      mutate({ companyId, status });
    },
    [mutate, queryClient]
  );

  return { updateStatus, savingIds };
}
