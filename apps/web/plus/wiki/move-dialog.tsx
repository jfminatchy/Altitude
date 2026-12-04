/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.8 et 4.2 : ranger une page sous une autre page (ou au premier niveau),
 * et pour une page du wiki, choisir sa collection.
 */

import { useMemo, useState } from "react";
import { observer } from "mobx-react";
import useSWR, { mutate as globalMutate } from "swr";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { getPageName } from "@plane/utils";
import { ROOT, childrenByParent } from "./sidebar";
import type { TPlusTreePage } from "./service";
import { plusWikiService } from "./service";

type Props = {
  workspaceSlug: string;
  page: {
    id?: string;
    name?: string;
    project_ids?: string[];
    parent_id?: string | null;
    collection_id?: string | null;
  };
  onClose: () => void;
  onMoved?: () => Promise<unknown> | void;
};

const NONE = "";

/** Options de parente : toutes les pages sauf la page elle-même et ses sous-pages, en retrait selon la profondeur. */
const parentOptions = (pages: TPlusTreePage[], pageId: string) => {
  const map = childrenByParent(pages.filter((p) => !p.archived_at));
  const options: { id: string; label: string }[] = [];
  const walk = (parentKey: string, depth: number) => {
    for (const child of map.get(parentKey) ?? []) {
      if (child.id === pageId) continue; // ni la page, ni ses sous-pages
      options.push({ id: child.id, label: `${"  ".repeat(depth)}${getPageName(child.name)}` });
      walk(child.id, depth + 1);
    }
  };
  walk(ROOT, 0);
  return options;
};

export const PlusPageMoveDialog = observer(function PlusPageMoveDialog(props: Props) {
  const { workspaceSlug, page, onClose, onMoved } = props;
  const pageId = page.id ?? "";
  const projectId = page.project_ids?.[0];
  const [parentId, setParentId] = useState<string>(page.parent_id ?? NONE);
  const [collectionId, setCollectionId] = useState<string>(page.collection_id ?? NONE);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const { data: wikiTree } = useSWR(!projectId ? `PLUS_WIKI_MOVE_TREE_${workspaceSlug}` : null, () =>
    plusWikiService.tree(workspaceSlug)
  );
  const { data: projectPages } = useSWR(projectId ? `PLUS_PROJECT_PAGE_TREE_${projectId}` : null, () =>
    plusWikiService.projectTree(workspaceSlug, projectId ?? "")
  );
  const options = useMemo(
    () => parentOptions(projectId ? (projectPages ?? []) : (wikiTree?.pages ?? []), pageId),
    [projectId, projectPages, wikiTree, pageId]
  );
  const collections = (wikiTree?.collections ?? []).filter((c) => c.current_user_access === 2);

  const submit = async () => {
    setIsSubmitting(true);
    try {
      if ((page.parent_id ?? NONE) !== parentId) {
        await plusWikiService.move(workspaceSlug, pageId, parentId || null);
      }
      if (!projectId && !parentId && (page.collection_id ?? NONE) !== collectionId) {
        await plusWikiService.setCollection(workspaceSlug, pageId, collectionId || null);
      }
      setToast({ type: "success", title: "Page déplacée" });
      await Promise.all([
        globalMutate(`PLUS_WIKI_TREE_${workspaceSlug}`),
        projectId ? globalMutate(`PLUS_PROJECT_PAGE_TREE_${projectId}`) : undefined,
        globalMutate(`PLUS_PAGE_BREADCRUMB_${pageId}`),
        onMoved?.(),
      ]);
      onClose();
    } catch (error) {
      setToast({ type: "error", title: "Déplacement impossible", message: (error as Error).message });
    } finally {
      setIsSubmitting(false);
    }
  };

  const selectClass = "w-full rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary";

  return (
    <ConfirmDialog
      isOpen
      handleClose={onClose}
      handleSubmit={submit}
      isSubmitting={isSubmitting}
      variant="primary"
      hideIcon
      title={`Ranger « ${getPageName(page.name)} »`}
      content={
        <span className="flex flex-col gap-4">
          <label className="flex flex-col gap-1">
            <span className="text-body-xs-medium text-secondary">Page parente</span>
            <select className={selectClass} value={parentId} onChange={(e) => setParentId(e.target.value)}>
              <option value={NONE}>Aucune : premier niveau</option>
              {options.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.label}
                </option>
              ))}
            </select>
            <span className="text-caption-sm-regular text-tertiary">
              Les sous-pages de cette page la suivent.
              {!projectId && " Dans le wiki, elles rejoignent aussi la collection de la nouvelle parente."}
            </span>
          </label>
          {!projectId && (
            <label className="flex flex-col gap-1">
              <span className="text-body-xs-medium text-secondary">Collection</span>
              <select
                className={selectClass}
                value={collectionId}
                disabled={!!parentId}
                onChange={(e) => setCollectionId(e.target.value)}
              >
                <option value={NONE}>Aucune : pages non classées</option>
                {collections.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
              {parentId && (
                <span className="text-caption-sm-regular text-tertiary">
                  Une sous-page est toujours dans la collection de sa parente.
                </span>
              )}
            </label>
          )}
        </span>
      }
      primaryButtonText={{ default: "Déplacer", loading: "Déplacement…" }}
      secondaryButtonText="Annuler"
    />
  );
});
