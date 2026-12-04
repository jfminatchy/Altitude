/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.13 : bloc « base de données » d'une page (« / » > « Base de données »).
 *
 * Le bloc ne porte que l'identifiant de la base : son contenu est lu et modifié par api/plus/pagedb/,
 * avec les droits de la page qui contient la base. Un bloc inséré par la commande « / » dans cet
 * onglet crée sa base aussitôt ; un bloc vide reçu d'une autre personne propose de créer une base
 * ou de réinsérer une base de la page retirée du contenu.
 */

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { TableOutline } from "@makeplane/propel/icons";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import type { TPlusDatabaseAttributes, TPlusNodeViewProps } from "@plane/editor";
import { takeFreshPlusDatabaseBlock } from "@plane/editor";
import { cn } from "@plane/utils";
import { PlusBoardView } from "./board-view";
import { plusPageDbService } from "./service";
import { PlusTableView } from "./table-view";
import { PlusDatabaseToolbar } from "./toolbar";
import { usePlusDatabase } from "./use-database";

type BlockProps = TPlusNodeViewProps<TPlusDatabaseAttributes>;

function EmptyBlock(props: {
  workspaceSlug: string;
  pageId: string;
  onPick: (databaseId: string) => void;
  onCancel: () => void;
}) {
  const { workspaceSlug, pageId, onPick, onCancel } = props;
  const [isCreating, setIsCreating] = useState(false);
  const { data } = useSWR(pageId ? `PLUS_PAGEDB_PAGE_${pageId}` : null, () =>
    plusPageDbService.pageDatabases(workspaceSlug, pageId)
  );
  const detached = (data ?? []).filter((d) => !d.in_page);

  const create = async () => {
    setIsCreating(true);
    try {
      onPick((await plusPageDbService.createDatabase(workspaceSlug, pageId)).id);
    } catch (error) {
      setToast({ type: "error", title: "Base non créée", message: (error as Error).message });
    } finally {
      setIsCreating(false);
    }
  };

  return (
    <div className="flex flex-col gap-2 rounded-md border border-dashed border-subtle p-3">
      <div className="flex items-center gap-2 text-body-xs-medium text-secondary">
        <TableOutline className="size-4" />
        Base de données
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="primary"
          size="sm"
          stretch="auto"
          label={isCreating ? "Création…" : "Créer une base"}
          loading={isCreating}
          onClick={() => void create()}
        />
        <Button variant="secondary" size="sm" stretch="auto" label="Annuler" onClick={onCancel} />
      </div>
      {detached.length > 0 && (
        <div className="flex flex-col gap-1">
          <span className="text-caption-md-regular text-tertiary">Ou réinsérer une base de cette page :</span>
          {detached.map((d) => (
            <button
              key={d.id}
              type="button"
              className="self-start rounded-sm px-1.5 py-1 text-body-xs-regular text-primary hover:bg-layer-transparent-hover"
              onClick={() => onPick(d.id)}
            >
              {d.name} · {d.row_count} ligne(s)
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function DatabaseView(props: {
  databaseId: string;
  workspaceSlug: string;
  pageId: string;
  onDeleted: () => void;
  onReplace: (id: string) => void;
  editable: boolean;
}) {
  const { databaseId, workspaceSlug, pageId, onDeleted, onReplace, editable } = props;
  const api = usePlusDatabase(workspaceSlug, databaseId, !editable);
  const { data, error } = api;

  if (error) {
    return (
      <div className="rounded-md border border-subtle px-3 py-2 text-body-xs-regular text-tertiary">
        Base inaccessible : elle a été supprimée, ou vous ne pouvez pas lire la page qui la contient.
      </div>
    );
  }
  if (!data) {
    return (
      <Loader className="flex flex-col gap-2">
        <Loader.Item height="28px" width="40%" />
        <Loader.Item height="120px" />
      </Loader>
    );
  }

  const foreign = pageId && String(data.page.id) !== pageId;
  return (
    <div className="flex flex-col gap-2">
      {foreign && (
        <div className="flex flex-wrap items-center gap-2 rounded-md bg-layer-1 px-3 py-2 text-caption-md-regular text-secondary">
          <span className="flex-1">
            Cette base appartient à la page{" "}
            <Link href={data.page.url} className="text-accent-primary hover:underline">
              {data.page.name || "Sans titre"}
            </Link>{" "}
            : ses droits sont ceux de cette page.
          </span>
          {editable && (
            <Button
              variant="secondary"
              size="sm"
              stretch="auto"
              label="En faire une copie ici"
              onClick={async () => {
                try {
                  onReplace((await plusPageDbService.duplicate(workspaceSlug, data.id, pageId)).id);
                } catch (err) {
                  setToast({ type: "error", title: "Copie impossible", message: (err as Error).message });
                }
              }}
            />
          )}
        </div>
      )}
      <PlusDatabaseToolbar api={api} workspaceSlug={workspaceSlug} onDeleted={onDeleted} />
      {api.view.layout === "board" ? (
        <PlusBoardView api={api} workspaceSlug={workspaceSlug} />
      ) : (
        <PlusTableView api={api} workspaceSlug={workspaceSlug} />
      )}
    </div>
  );
}

export function PlusDatabaseBlock(props: BlockProps) {
  const { attrs, editable, selected, updateAttributes, deleteNode } = props;
  const { workspaceSlug: slugParam, pageId: pageParam } = useParams();
  const workspaceSlug = slugParam?.toString() ?? "";
  const pageId = pageParam?.toString() ?? "";
  const creating = useRef(false);
  const [isCreating, setIsCreating] = useState(false);

  // Bloc inséré par « / » dans cet onglet : la base est créée tout de suite.
  useEffect(() => {
    if (attrs.database_id || !editable || !pageId || creating.current || !takeFreshPlusDatabaseBlock(attrs.id)) return;
    creating.current = true;
    setIsCreating(true);
    plusPageDbService
      .createDatabase(workspaceSlug, pageId)
      .then((database) => updateAttributes({ database_id: database.id }))
      .catch((error: Error) => {
        setToast({ type: "error", title: "Base non créée", message: error.message });
        creating.current = false;
      })
      .finally(() => setIsCreating(false));
  }, [attrs.database_id, attrs.id, editable, pageId, updateAttributes, workspaceSlug]);

  let content;
  if (attrs.database_id) {
    content = (
      <DatabaseView
        key={attrs.database_id}
        databaseId={attrs.database_id}
        workspaceSlug={workspaceSlug}
        pageId={pageId}
        editable={editable}
        onDeleted={deleteNode}
        onReplace={(id) => updateAttributes({ database_id: id })}
      />
    );
  } else if (isCreating) {
    content = <div className="px-3 py-2 text-body-xs-regular text-tertiary">Création de la base…</div>;
  } else if (editable) {
    content = (
      <EmptyBlock
        workspaceSlug={workspaceSlug}
        pageId={pageId}
        onPick={(id) => updateAttributes({ database_id: id })}
        onCancel={deleteNode}
      />
    );
  } else {
    return null;
  }

  return (
    <div
      contentEditable={false}
      role="group"
      aria-label="Base de données"
      // Les touches tapées dans la base ne doivent pas modifier le document de la page.
      onKeyDown={(event) => event.stopPropagation()}
      // L'enveloppe de l'éditeur (editor-content.tsx de Plane) redonne le focus à l'éditeur dès qu'un
      // élément reçoit le focus en dessous d'elle : les menus de la base se refermeraient aussitôt.
      onFocus={(event) => event.stopPropagation()}
      className={cn("my-3 rounded-md border border-transparent", { "border-accent-strong": selected })}
    >
      {content}
    </div>
  );
}
