/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 5 (1.11) : poignée au bout d'une barre du Gantt pour tirer une dépendance.
 *
 * Accrochée dans components/gantt-chart/helpers/draggable.tsx (Plane y passe déjà `enableDependency`
 * sans s'en servir). Tirer de la poignée d'une tâche vers une autre barre : « cette tâche bloque l'autre ».
 */

import { observer } from "mobx-react";
import { cn } from "@plane/utils";
import { useTimeLineType } from "@/components/gantt-chart/contexts";
import { plusDependencyDrag } from "./dependency-drag";

type Props = {
  blockId: string;
  enabled: boolean;
};

export const PlusGanttDependencyHandle = observer(function PlusGanttDependencyHandle(props: Props) {
  const { blockId, enabled } = props;
  const timelineType = useTimeLineType();
  const isDragging = plusDependencyDrag.sourceId === blockId;
  const isTarget = !!plusDependencyDrag.sourceId && plusDependencyDrag.hoverId === blockId;

  if (!enabled || timelineType !== "ISSUE") return null;

  const handleMouseDown = (e: React.MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    e.stopPropagation();
    plusDependencyDrag.start(blockId, e.clientX, e.clientY);
    const onMove = (event: MouseEvent) => plusDependencyDrag.move(event.clientX, event.clientY);
    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
      // La couche des flèches lit la cible et crée la dépendance (voir gantt-dependencies).
      window.dispatchEvent(new CustomEvent("plus-dependency-drop"));
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  return (
    <>
      {isTarget && (
        <span className="pointer-events-none absolute inset-0 z-[7] rounded-sm ring-2 ring-accent-strong" aria-hidden />
      )}
      <button
        type="button"
        aria-label="Tirer vers une autre tâche pour créer une dépendance (cette tâche la bloque)"
        title="Tirer vers une autre tâche : cette tâche la bloque"
        data-testid="plus-dependency-handle"
        onMouseDown={handleMouseDown}
        className={cn(
          "absolute top-1/2 -right-5 z-[7] size-3 -translate-y-1/2 cursor-crosshair rounded-full border-2 border-accent-strong bg-surface-1 opacity-0 transition-opacity group-hover:opacity-100",
          { "opacity-100": isDragging }
        )}
      />
    </>
  );
});
