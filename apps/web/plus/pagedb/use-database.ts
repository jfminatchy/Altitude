/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.13 : données d'une base et actions de modification.
 *
 * La base est relue toutes les 15 secondes et au retour sur l'onglet (les autres personnes qui
 * l'éditent). Une cellule modifiée s'affiche aussitôt, puis la base est relue depuis le serveur.
 * Tri et filtres : enregistrés dans la vue de la base par ceux qui peuvent la modifier, gardés
 * dans l'onglet seulement pour les lecteurs.
 */

import { useCallback, useState } from "react";
import useSWR from "swr";
import { setToast } from "@plane/blocks/toast";
import type { TPlusColumn, TPlusDatabase, TPlusFilter, TPlusSort, TPlusValue, TPlusView } from "./service";
import { plusPageDbService } from "./service";

const REFRESH_MS = 15_000;

export const showError = (title: string) => (error: unknown) =>
  setToast({ type: "error", title, message: (error as Error).message });

export function usePlusDatabase(workspaceSlug: string, databaseId: string | null, readOnly = false) {
  const [local, setLocal] = useState<{ sorts: TPlusSort[]; filters: TPlusFilter[] } | null>(null);
  const key = databaseId ? ["PLUS_PAGEDB", workspaceSlug, databaseId, JSON.stringify(local)] : null;
  const { data, error, mutate, isLoading } = useSWR(
    key,
    () => plusPageDbService.database(workspaceSlug, databaseId ?? "", local ?? undefined),
    { refreshInterval: REFRESH_MS, revalidateOnFocus: true }
  );
  const id = databaseId ?? "";
  // readOnly : bloc affiché dans un éditeur en lecture seule (aperçu d'une version de la page).
  const canEdit = !!data?.can_edit && !readOnly;

  const run = useCallback(
    async <T>(title: string, action: () => Promise<T>): Promise<T | undefined> => {
      try {
        return await action();
      } catch (err) {
        showError(title)(err);
        return undefined;
      } finally {
        void mutate();
      }
    },
    [mutate]
  );

  const view: TPlusView = data
    ? { ...data.view, ...(local && !canEdit ? local : {}) }
    : { layout: "table", sorts: [], filters: [], group_by: null };

  const setView = useCallback(
    (patch: Partial<TPlusView>) => {
      if (!data) return;
      if (!canEdit) {
        if (patch.sorts || patch.filters)
          setLocal((current) => ({
            sorts: patch.sorts ?? current?.sorts ?? data.view.sorts,
            filters: patch.filters ?? current?.filters ?? data.view.filters,
          }));
        return;
      }
      void mutate({ ...data, view: { ...data.view, ...patch } }, false);
      void run("Vue non enregistrée", () => plusPageDbService.updateDatabase(workspaceSlug, id, { view: patch }));
    },
    [canEdit, data, id, mutate, run, workspaceSlug]
  );

  const setCell = useCallback(
    (rowId: string, columnId: string, value: TPlusValue) => {
      if (!data) return;
      const rows = data.rows.map((row) =>
        row.id === rowId ? { ...row, values: { ...row.values, [columnId]: value } } : row
      );
      void mutate({ ...data, rows }, false);
      void run("Valeur non enregistrée", () =>
        plusPageDbService.updateRow(workspaceSlug, id, rowId, { [columnId]: value })
      );
    },
    [data, id, mutate, run, workspaceSlug]
  );

  return {
    data: data as TPlusDatabase | undefined,
    error: error as Error | undefined,
    isLoading,
    view,
    canEdit,
    refresh: () => void mutate(),
    setView,
    setCell,
    rename: (name: string) =>
      run("Nom non enregistré", () => plusPageDbService.updateDatabase(workspaceSlug, id, { name })),
    addRow: (values: Record<string, TPlusValue> = {}) =>
      run("Ligne non ajoutée", () => plusPageDbService.addRow(workspaceSlug, id, values)),
    deleteRows: (ids: string[]) =>
      run("Ligne non supprimée", () => plusPageDbService.deleteRows(workspaceSlug, id, ids)),
    addColumn: (column: Partial<TPlusColumn>) =>
      run("Colonne non ajoutée", () => plusPageDbService.addColumn(workspaceSlug, id, column)),
    updateColumn: (columnId: string, patch: Parameters<typeof plusPageDbService.updateColumn>[3]) =>
      run("Colonne non modifiée", () => plusPageDbService.updateColumn(workspaceSlug, id, columnId, patch)),
    deleteColumn: (columnId: string) =>
      run("Colonne non supprimée", () => plusPageDbService.deleteColumn(workspaceSlug, id, columnId)),
    importCsv: (csv: string) => run("Import refusé", () => plusPageDbService.importCsv(workspaceSlug, id, csv)),
  };
}

export type TPlusDatabaseApi = ReturnType<typeof usePlusDatabase>;
