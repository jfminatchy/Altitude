/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.5 : pages qui citent une tâche, dans le détail de la tâche.
 *
 * Une page cite la tâche par un bloc « tâche » dans son contenu, ou par un lien posé par l'API
 * (outil MCP « page », attach_to_workitem). Seules les pages que la personne peut ouvrir sont listées.
 */

import { useState } from "react";
import Link from "next/link";
import useSWR from "swr";
import { PagesOutline } from "@makeplane/propel/icons";
import { EntityDetailWidgetSection } from "@plane/blocks/entity-detail";
import { getPageName } from "@plane/utils";
import { plusEditorService } from "./service";

type Props = { workspaceSlug: string; issueId: string };

export function PlusWorkItemPages(props: Props) {
  const { workspaceSlug, issueId } = props;
  const [isOpen, setIsOpen] = useState(true);
  const { data } = useSWR(issueId ? `PLUS_WORK_ITEM_PAGES_${issueId}` : null, () =>
    plusEditorService.workItemPages(workspaceSlug, issueId)
  );

  if (!data || data.length === 0) return null;

  return (
    <EntityDetailWidgetSection
      title="Pages liées"
      count={data.length}
      isOpen={isOpen}
      onToggle={() => setIsOpen(!isOpen)}
    >
      <ul className="flex flex-col gap-1 py-1">
        {data.map((page) => (
          <li key={page.id}>
            <Link
              href={page.url}
              className="flex items-center gap-2 rounded-md px-2 py-1.5 hover:bg-layer-transparent-hover"
            >
              <PagesOutline className="size-4 shrink-0 text-tertiary" />
              <span className="truncate text-body-sm-regular text-primary">{getPageName(page.name)}</span>
              <span className="ml-auto shrink-0 text-caption-md-regular text-tertiary">
                {page.is_wiki ? "Wiki" : "Projet"}
                {page.sources.includes("embed") ? " · intégrée dans la page" : " · lien"}
                {page.archived_at ? " · archivée" : ""}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </EntityDetailWidgetSection>
  );
}
