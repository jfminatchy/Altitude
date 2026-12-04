/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 5 (1.11) : dépendances dessinées dans le Gantt de Plane.
 *
 * Accrochée dans components/gantt-chart/chart/main-content.tsx, au-dessus des barres. Pour chaque
 * dépendance du projet (relations de Plane « bloqué par », « commence avant », « finit avant ») dont les
 * deux tâches sont affichées, une flèche relie les barres. Elle est rouge quand les dates ne respectent
 * pas la dépendance, recalculé en direct pendant qu'on déplace une barre. Un clic sur une flèche
 * l'explique et permet de la supprimer ; tirer la poignée d'une barre vers une autre en crée une.
 */

import { useEffect, useRef, useState } from "react";
import { observer } from "mobx-react";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { setToast } from "@plane/blocks/toast";
import { cn, getDate } from "@plane/utils";
import { BLOCK_HEIGHT } from "@/components/gantt-chart/constants";
import { useTimeLineType } from "@/components/gantt-chart/contexts";
import { useTimeLineChartStore } from "@/hooks/use-timeline-chart";
import { blockIdAt, plusDependencyDrag } from "./dependency-drag";
import type { TPlusDependency } from "./service";
import { dependencyGraphKey, plusBulkService } from "./service";

const GAP = 10; // longueur des segments horizontaux qui sortent d'une barre ou y entrent
const DAY = 24 * 60 * 60 * 1000;
const POPOVER_WIDTH = 288; // w-72

type Point = { x: number; y: number };

const KIND_LABEL: Record<TPlusDependency["kind"], string> = {
  finish_to_start: "bloque",
  start_to_start: "doit commencer avant",
  finish_to_finish: "doit finir avant",
};

/** Contrainte de dates (mêmes règles que le serveur) à partir des dates affichées, mises à jour en direct. */
export function conflictMessage(
  kind: TPlusDependency["kind"],
  predecessor: { label: string; start?: string | null; end?: string | null },
  successor: { label: string; start?: string | null; end?: string | null }
): string | null {
  const day = (value?: string | null) => getDate(value)?.getTime();
  const fr = (value?: string | null) => getDate(value)?.toLocaleDateString("fr-FR") ?? "";
  const [pStart, pEnd, sStart, sEnd] = [
    day(predecessor.start),
    day(predecessor.end),
    day(successor.start),
    day(successor.end),
  ];
  if (kind === "finish_to_start" && pEnd !== undefined && sStart !== undefined && sStart < pEnd + DAY)
    return `${successor.label} commence le ${fr(successor.start)}, avant la fin de ${predecessor.label} qui la bloque (${fr(predecessor.end)}).`;
  if (kind === "start_to_start" && pStart !== undefined && sStart !== undefined && sStart < pStart)
    return `${successor.label} commence le ${fr(successor.start)}, avant ${predecessor.label} qui doit commencer d'abord (${fr(predecessor.start)}).`;
  if (kind === "finish_to_finish" && pEnd !== undefined && sEnd !== undefined && sEnd < pEnd)
    return `${successor.label} finit le ${fr(successor.end)}, avant ${predecessor.label} qui doit finir d'abord (${fr(predecessor.end)}).`;
  return null;
}

/** Tracé en équerre : sort de la barre de départ, rejoint la ligne d'arrivée entre deux lignes si besoin. */
function arrowPath(from: Point, fromEnd: boolean, to: Point, toStart: boolean): string {
  const out = from.x + (fromEnd ? GAP : -GAP);
  const into = to.x + (toStart ? -GAP : GAP);
  if (fromEnd && !toStart) return `M ${from.x} ${from.y} H ${Math.max(out, into)} V ${to.y} H ${to.x}`;
  if (!fromEnd && toStart) return `M ${from.x} ${from.y} H ${Math.min(out, into)} V ${to.y} H ${to.x}`;
  if (out <= into) return `M ${from.x} ${from.y} H ${out} V ${to.y} H ${to.x}`;
  const between = to.y + (to.y > from.y ? -BLOCK_HEIGHT / 2 : BLOCK_HEIGHT / 2);
  return `M ${from.x} ${from.y} H ${out} V ${between} H ${into} V ${to.y} H ${to.x}`;
}

type Props = {
  blockIds: string[];
  showAllBlocks: boolean;
};

export const PlusGanttDependencies = observer(function PlusGanttDependencies(props: Props) {
  const { blockIds, showAllBlocks } = props;
  const { workspaceSlug, projectId } = useParams();
  const ws = workspaceSlug?.toString();
  const project = projectId?.toString();
  const timelineType = useTimeLineType();
  const { getBlockById } = useTimeLineChartStore();
  const svgRef = useRef<SVGSVGElement>(null);
  const [selected, setSelected] = useState<{ dependency: TPlusDependency; at: Point; flip: boolean } | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  const enabled = timelineType === "ISSUE" && !!ws && !!project;
  const { data, mutate } = useSWR(enabled ? dependencyGraphKey(ws, project) : null, () =>
    plusBulkService.dependencies(ws!, project!)
  );

  // Lâcher d'un tracé commencé sur une poignée : crée « source bloque cible ».
  useEffect(() => {
    if (!enabled) return;
    const onDrop = async () => {
      const sourceId = plusDependencyDrag.sourceId;
      const { x, y } = plusDependencyDrag.pointer;
      const targetId = blockIdAt(x, y, sourceId);
      plusDependencyDrag.stop();
      if (!sourceId || !targetId) return;
      try {
        const graph = await plusBulkService.createDependency(ws!, project!, sourceId, "blocking", [targetId]);
        await mutate(graph, { revalidate: false });
        setToast({ type: "success", title: "Dépendance créée" });
      } catch (error) {
        setToast({ type: "error", title: "Dépendance refusée", message: (error as Error).message });
      }
    };
    window.addEventListener("plus-dependency-drop", onDrop);
    return () => window.removeEventListener("plus-dependency-drop", onDrop);
  }, [enabled, ws, project, mutate]);

  useEffect(() => {
    if (!selected) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setSelected(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [selected]);

  if (!enabled) return null;

  // Ligne de chaque barre affichée (les barres sans date ne sont pas dessinées si showAllBlocks est faux)
  const rows = new Map<string, number>();
  for (const id of blockIds) {
    const block = getBlockById(id);
    if (!block) continue;
    if (!showAllBlocks && !block.start_date && !block.target_date) continue;
    rows.set(id, rows.size);
  }
  const height = rows.size * BLOCK_HEIGHT;

  const anchor = (id: string, side: "start" | "end"): Point | null => {
    const block = getBlockById(id);
    const row = rows.get(id);
    if (!block?.position || row === undefined || !block.start_date || !block.target_date) return null;
    const x = side === "start" ? block.position.marginLeft : block.position.marginLeft + block.position.width;
    return { x, y: row * BLOCK_HEIGHT + BLOCK_HEIGHT / 2 };
  };

  const arrows = (data?.dependencies ?? []).flatMap((dependency) => {
    const fromEnd = dependency.kind !== "start_to_start";
    const toStart = dependency.kind !== "finish_to_finish";
    const from = anchor(dependency.predecessor.id, fromEnd ? "end" : "start");
    const to = anchor(dependency.successor.id, toStart ? "start" : "end");
    if (!from || !to) return [];
    const p = getBlockById(dependency.predecessor.id);
    const s = getBlockById(dependency.successor.id);
    const message = conflictMessage(
      dependency.kind,
      { label: dependency.predecessor.identifier, start: p?.start_date, end: p?.target_date },
      { label: dependency.successor.identifier, start: s?.start_date, end: s?.target_date }
    );
    return [{ dependency, path: arrowPath(from, fromEnd, to, toStart), message, to }];
  });
  const conflicts = arrows.filter((arrow) => arrow.message).length;

  // Trait provisoire pendant le tracé d'une nouvelle dépendance
  let draft: string | null = null;
  const sourceAnchor = plusDependencyDrag.sourceId ? anchor(plusDependencyDrag.sourceId, "end") : null;
  if (sourceAnchor && svgRef.current) {
    const rect = svgRef.current.getBoundingClientRect();
    const target = { x: plusDependencyDrag.pointer.x - rect.left, y: plusDependencyDrag.pointer.y - rect.top };
    draft = `M ${sourceAnchor.x} ${sourceAnchor.y} H ${sourceAnchor.x + GAP} V ${target.y} H ${target.x}`;
  }

  const removeSelected = async () => {
    if (!selected) return;
    const { dependency } = selected;
    // La relation est enregistrée sur la tâche « bloquée » pour bloqué par, sur la première sinon.
    const [issueId, relatedId] =
      dependency.relation_type === "blocked_by"
        ? [dependency.successor.id, dependency.predecessor.id]
        : [dependency.predecessor.id, dependency.successor.id];
    setIsSaving(true);
    try {
      await plusBulkService.removeDependency(ws, project, issueId, relatedId);
      await mutate();
      setSelected(null);
      setToast({ type: "success", title: "Dépendance supprimée" });
    } catch (error) {
      setToast({ type: "error", title: "Suppression refusée", message: (error as Error).message });
    } finally {
      setIsSaving(false);
    }
  };

  const selectedMessage = selected
    ? arrows.find((arrow) => arrow.dependency.id === selected.dependency.id)?.message
    : null;

  return (
    <>
      <svg
        ref={svgRef}
        className="pointer-events-none absolute top-0 left-0 z-[6] w-full overflow-visible"
        style={{ height }}
        data-testid="plus-gantt-dependencies"
        aria-label={`${arrows.length} dépendance(s), dont ${conflicts} non respectée(s)`}
      >
        <defs>
          <marker
            id="plus-dep-arrow"
            viewBox="0 0 8 8"
            refX="7"
            refY="4"
            markerWidth="7"
            markerHeight="7"
            orient="auto"
          >
            <path d="M 0 0 L 8 4 L 0 8 z" className="fill-current text-tertiary" />
          </marker>
          <marker
            id="plus-dep-arrow-conflict"
            viewBox="0 0 8 8"
            refX="7"
            refY="4"
            markerWidth="7"
            markerHeight="7"
            orient="auto"
          >
            <path d="M 0 0 L 8 4 L 0 8 z" className="fill-current text-danger-primary" />
          </marker>
        </defs>
        {arrows.map(({ dependency, path, message }) => (
          <g
            key={dependency.id}
            className={cn("text-tertiary", { "text-danger-primary": !!message })}
            data-testid={message ? "plus-dependency-conflict" : "plus-dependency"}
          >
            <title>
              {message ??
                `${dependency.predecessor.identifier} ${KIND_LABEL[dependency.kind]} ${dependency.successor.identifier}`}
            </title>
            <path
              d={path}
              fill="none"
              stroke="currentColor"
              strokeWidth={selected?.dependency.id === dependency.id ? 2.5 : 1.5}
              strokeDasharray={message ? "5 3" : undefined}
              markerEnd={`url(#${message ? "plus-dep-arrow-conflict" : "plus-dep-arrow"})`}
            />
            {/* zone de clic plus large que le trait */}
            <path
              d={path}
              fill="none"
              stroke="transparent"
              strokeWidth={10}
              className="pointer-events-auto cursor-pointer"
              onClick={(e) => {
                const rect = svgRef.current?.getBoundingClientRect();
                setSelected({
                  dependency,
                  at: { x: e.clientX - (rect?.left ?? 0), y: e.clientY - (rect?.top ?? 0) },
                  // près du bord droit de la fenêtre, la bulle s'ouvre à gauche du clic
                  flip: e.clientX + POPOVER_WIDTH + 16 > window.innerWidth,
                });
              }}
            />
          </g>
        ))}
        {/* repère rouge au début de chaque tâche qui ne respecte pas sa dépendance */}
        {arrows
          .filter((arrow) => arrow.message)
          .map(({ dependency, to }) => (
            <circle
              key={`alerte-${dependency.id}`}
              cx={to.x}
              cy={to.y - BLOCK_HEIGHT / 2 + 5}
              r={4}
              className="fill-current text-danger-primary"
            />
          ))}
        {draft && (
          <path
            d={draft}
            fill="none"
            stroke="currentColor"
            strokeWidth={1.5}
            strokeDasharray="4 3"
            className="text-accent-primary"
            markerEnd="url(#plus-dep-arrow)"
          />
        )}
      </svg>
      {selected && (
        <div
          role="dialog"
          aria-label="Dépendance"
          className="absolute z-[20] w-72 rounded-lg border border-subtle bg-surface-1 p-3 shadow-raised-200"
          style={{
            left: selected.flip ? selected.at.x - POPOVER_WIDTH - 8 : selected.at.x + 8,
            top: selected.at.y + 8,
          }}
          data-testid="plus-dependency-popover"
        >
          <p className="text-body-sm-medium text-primary">
            {selected.dependency.predecessor.identifier} {KIND_LABEL[selected.dependency.kind]}{" "}
            {selected.dependency.successor.identifier}
          </p>
          <p className={cn("mt-1 text-body-xs-regular", selectedMessage ? "text-danger-primary" : "text-tertiary")}>
            {selectedMessage ?? "Dépendance respectée par les dates."}
          </p>
          <div className="mt-3 flex justify-end gap-2">
            <button
              type="button"
              className="rounded-md px-2 py-1 text-body-xs-medium text-secondary hover:bg-layer-1"
              onClick={() => setSelected(null)}
            >
              Fermer
            </button>
            <button
              type="button"
              disabled={isSaving}
              className="rounded-md px-2 py-1 text-body-xs-medium text-danger-primary hover:bg-danger-subtle disabled:opacity-50"
              onClick={() => void removeSelected()}
            >
              Supprimer la dépendance
            </button>
          </div>
        </div>
      )}
    </>
  );
});
