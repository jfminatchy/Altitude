/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.4 : comparer une version d'une page avec son contenu actuel, et la restaurer.
 *
 * La comparaison est calculée par le serveur (bloc par bloc, puis mot par mot dans un bloc modifié).
 * La restauration passe par le serveur temps réel : les personnes qui éditent la page la reçoivent en
 * direct, et le contenu d'avant reste dans l'historique.
 */

import { useState } from "react";
import { useParams } from "next/navigation";
import useSWR, { mutate as globalMutate } from "swr";
import { cn } from "@plane/utils";
import type { TPlusVersionDiffBlock } from "./service";
import { plusEditorService } from "./service";

const KIND_CLASS: Record<string, string> = {
  heading: "text-body-md-semibold",
  code: "font-mono text-body-xs-regular",
};

/** Plus de N blocs identiques à la suite : on les replie. */
const FOLD_AFTER = 3;

function DiffBlock(props: { block: TPlusVersionDiffBlock }) {
  const { block } = props;
  const prefix = block.kind === "list_item" ? "• " : "";
  if (block.op === "changed") {
    return (
      <p className={cn("rounded-sm border-l-2 border-warning-strong px-3 py-1", KIND_CLASS[block.kind])}>
        {prefix}
        {block.segments?.map((segment, index) => (
          <span
            // oxlint-disable-next-line react/no-array-index-key -- la position est l'identité d'un segment de diff
            key={index}
            className={cn({
              "bg-success-subtle text-success-primary": segment.op === "added",
              "bg-danger-subtle text-danger-primary line-through": segment.op === "removed",
            })}
          >
            {segment.text}
          </span>
        ))}
      </p>
    );
  }
  return (
    <p
      className={cn("rounded-sm border-l-2 px-3 py-1", KIND_CLASS[block.kind], {
        "border-transparent text-secondary": block.op === "equal",
        "border-success-strong bg-success-subtle text-success-primary": block.op === "added",
        "border-danger-strong bg-danger-subtle text-danger-primary line-through": block.op === "removed",
      })}
    >
      <span className="sr-only">{block.op === "added" ? "Ajouté : " : block.op === "removed" ? "Retiré : " : ""}</span>
      {prefix}
      {block.text}
    </p>
  );
}

export function PlusVersionDiff(props: { pageId: string; versionId: string }) {
  const { pageId, versionId } = props;
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const [unfolded, setUnfolded] = useState<Set<number>>(new Set());
  const { data, error } = useSWR(`PLUS_VERSION_COMPARE_${versionId}`, () =>
    plusEditorService.compareVersion(slug, pageId, versionId)
  );

  if (error) return <p className="px-10 text-body-sm-regular text-danger-primary">{(error as Error).message}</p>;
  if (!data) return <p className="px-10 text-body-sm-regular text-tertiary">Comparaison en cours…</p>;

  // Regroupe les blocs identiques consécutifs pour pouvoir les replier.
  const groups: { start: number; blocks: TPlusVersionDiffBlock[]; equal: boolean }[] = [];
  data.blocks.forEach((block, index) => {
    const equal = block.op === "equal";
    const last = groups[groups.length - 1];
    if (last && last.equal === equal) last.blocks.push(block);
    else groups.push({ start: index, blocks: [block], equal });
  });

  return (
    <div className="flex flex-col gap-4 px-10 pb-32">
      <p className="text-body-sm-regular text-secondary">
        {data.identical
          ? "Cette version est identique au contenu actuel."
          : `Par rapport à cette version, le contenu actuel a ${data.stats.added} bloc(s) ajouté(s), ${data.stats.removed} retiré(s) et ${data.stats.changed} modifié(s).`}
      </p>
      <div className="flex flex-col gap-1">
        {groups.map((group) =>
          group.equal && group.blocks.length > FOLD_AFTER && !unfolded.has(group.start) ? (
            <button
              key={group.start}
              type="button"
              className="self-start px-3 py-1 text-caption-md-regular text-tertiary hover:underline"
              onClick={() => setUnfolded(new Set(unfolded).add(group.start))}
            >
              … {group.blocks.length} blocs identiques
            </button>
          ) : (
            group.blocks.map((block, index) => (
              // oxlint-disable-next-line react/no-array-index-key -- la position est l'identité d'un bloc de diff
              <DiffBlock key={group.start + index} block={block} />
            ))
          )
        )}
      </div>
    </div>
  );
}

/** Restaure une version par le serveur (et rafraîchit l'historique). */
export const plusRestorePageVersion = async (workspaceSlug: string, pageId: string, versionId: string) => {
  await plusEditorService.restoreVersion(workspaceSlug, pageId, versionId);
  await globalMutate(`PAGE_VERSIONS_LIST_${pageId}`);
};
