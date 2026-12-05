/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus : affichage zoomable d'un diagramme Mermaid, dans la page et en plein écran.
 *
 * Dans la page : le diagramme est ajusté à la largeur (hauteur plafonnée), avec des boutons
 * « − », « + », « Ajuster » et « Plein écran » ; Ctrl (ou ⌘) + molette zoome, la molette seule fait
 * défiler la page ; on déplace le diagramme en le faisant glisser.
 * En plein écran : la molette zoome sous le pointeur, glisser déplace, Échap ferme, les touches
 * + − 0 et les flèches zooment, ajustent et déplacent.
 */

import { AddOutline, CloseOutline, FullScreenOutline, MinusOutline, RefreshOutline } from "@makeplane/propel/icons";
import { Icon } from "@makeplane/propel/components/icon";
import { Toolbar, ToolbarButton, ToolbarGroup, ToolbarSeparator } from "@makeplane/propel/elements/toolbar";
import type { PointerEvent as ReactPointerEvent } from "react";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import ReactDOM from "react-dom";
import {
  MAX_SCALE,
  MIN_SCALE,
  ZOOM_STEP,
  fitView,
  inlineHeight,
  panBy,
  svgNaturalSize,
  wheelFactor,
  zoomAt,
} from "./mermaid-zoom";
import type { TSize, TView } from "./mermaid-zoom";

type TVariant = "inline" | "lightbox";

const LIGHTBOX_PADDING = 48;
/** Hauteur réservée en bas du plein écran à la barre de zoom. */
const LIGHTBOX_TOOLBAR = 64;
/** En plein écran, un petit diagramme peut être agrandi jusqu'à ce zoom pour remplir l'écran. */
const LIGHTBOX_MAX_FIT = 3;
const KEY_PAN = 60;

/** Taille de l'élément, suivie quand elle change. */
const useElementSize = (ref: React.RefObject<HTMLElement | null>): TSize => {
  const [size, setSize] = useState<TSize>({ width: 0, height: 0 });
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return;
    const update = () =>
      setSize((previous) =>
        previous.width === element.clientWidth && previous.height === element.clientHeight
          ? previous
          : { width: element.clientWidth, height: element.clientHeight }
      );
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(update);
    observer.observe(element);
    return () => observer.disconnect();
  }, [ref]);
  return size;
};

type TCanvasProps = {
  svg: string;
  variant: TVariant;
  /** Dans la page : ouvre le plein écran. */
  onExpand?: () => void;
  /** En plein écran : ferme. */
  onClose?: () => void;
  /** Double-clic sur le diagramme (dans la page : ouvrir le source). */
  onDoubleClick?: () => void;
};

function MermaidCanvas(props: TCanvasProps) {
  const { svg, variant, onExpand, onClose, onDoubleClick } = props;
  const lightbox = variant === "lightbox";
  const viewportRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const [natural, setNatural] = useState<TSize | null>(null);
  const [view, setView] = useState<TView>({ scale: 1, x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  // Tant que l'utilisateur n'a ni zoomé ni déplacé, la vue suit la taille de la zone.
  const fitted = useRef(true);
  const drag = useRef<{ id: number; x: number; y: number } | null>(null);
  const viewport = useElementSize(viewportRef);

  // SVG produit par Mermaid en securityLevel "strict" (voir mermaid-render.ts), affiché à sa taille
  // naturelle : c'est la vue qui le met à l'échelle.
  useLayoutEffect(() => {
    const content = contentRef.current;
    if (!content) return;
    content.innerHTML = svg;
    const element = content.querySelector("svg");
    const size = element ? svgNaturalSize(element) : null;
    if (element && size) {
      element.setAttribute("width", String(size.width));
      element.setAttribute("height", String(size.height));
      element.style.maxWidth = "none";
    }
    fitted.current = true;
    setNatural(size);
  }, [svg]);

  const height = lightbox ? viewport.height : natural ? inlineHeight(natural, viewport.width) : 0;
  const fit = useMemo<TView | null>(() => {
    if (!natural || viewport.width <= 0 || height <= 0) return null;
    const area = { width: viewport.width, height };
    if (!lightbox) return fitView(natural, area);
    // La barre de zoom occupe le bas de l'écran : le diagramme ajusté reste au-dessus.
    return fitView(
      natural,
      { ...area, height: Math.max(1, height - LIGHTBOX_TOOLBAR) },
      LIGHTBOX_MAX_FIT,
      LIGHTBOX_PADDING
    );
  }, [natural, viewport.width, height, lightbox]);

  useLayoutEffect(() => {
    if (fit && fitted.current) setView(fit);
  }, [fit]);

  const center = useCallback(() => ({ x: viewport.width / 2, y: height / 2 }), [viewport.width, height]);

  const zoom = useCallback(
    (factor: number) => {
      fitted.current = false;
      setView((current) => zoomAt(current, factor, center()));
    },
    [center]
  );

  const reset = useCallback(() => {
    fitted.current = true;
    if (fit) setView(fit);
  }, [fit]);

  // Molette : écouteur non passif pour pouvoir empêcher le défilement de la page.
  useEffect(() => {
    const element = viewportRef.current;
    if (!element) return;
    const onWheel = (event: WheelEvent) => {
      if (!lightbox && !event.ctrlKey && !event.metaKey) return;
      event.preventDefault();
      const rect = element.getBoundingClientRect();
      fitted.current = false;
      const point = { x: event.clientX - rect.left, y: event.clientY - rect.top };
      setView((current) => zoomAt(current, wheelFactor(event.deltaY, event.deltaMode), point));
    };
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, [lightbox]);

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.button !== 0 || (event.target as Element).closest("button")) return;
    // Empêche aussi le mousedown qui suit : l'éditeur ne sélectionne pas le bloc pendant le glisser.
    event.preventDefault();
    event.currentTarget.setPointerCapture?.(event.pointerId);
    drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY };
    setDragging(true);
  };
  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const start = drag.current;
    if (!start || start.id !== event.pointerId) return;
    const dx = event.clientX - start.x;
    const dy = event.clientY - start.y;
    if (dx === 0 && dy === 0) return;
    drag.current = { ...start, x: event.clientX, y: event.clientY };
    fitted.current = false;
    setView((current) => panBy(current, dx, dy));
  };
  const endDrag = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (drag.current?.id !== event.pointerId) return;
    drag.current = null;
    setDragging(false);
  };

  // Clavier du plein écran : écouté sur le document, en capture. La fenêtre est modale, et l'éditeur
  // de la page peut garder ou reprendre le focus : sans cela, « + » ou une flèche y écrirait.
  const onKey = useRef<(event: KeyboardEvent) => void>(() => undefined);
  onKey.current = (event: KeyboardEvent) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const actions: Record<string, () => void> = {
      Escape: () => onClose?.(),
      "+": () => zoom(ZOOM_STEP),
      "=": () => zoom(ZOOM_STEP),
      "-": () => zoom(1 / ZOOM_STEP),
      "0": reset,
      ArrowLeft: () => setView((current) => panBy(current, KEY_PAN, 0)),
      ArrowRight: () => setView((current) => panBy(current, -KEY_PAN, 0)),
      ArrowUp: () => setView((current) => panBy(current, 0, KEY_PAN)),
      ArrowDown: () => setView((current) => panBy(current, 0, -KEY_PAN)),
    };
    const action = actions[event.key];
    if (!action) return;
    event.preventDefault();
    event.stopPropagation();
    if (event.key.startsWith("Arrow")) fitted.current = false;
    action();
  };
  useEffect(() => {
    if (!lightbox) return;
    const listener = (event: KeyboardEvent) => onKey.current(event);
    document.addEventListener("keydown", listener, true);
    return () => document.removeEventListener("keydown", listener, true);
  }, [lightbox]);

  const percent = Math.round(view.scale * 100);
  const toolbar = (
    <Toolbar size={lightbox ? "md" : "sm"} elevation="raised" role="group" aria-label="Zoom du diagramme">
      <ToolbarGroup role="group" aria-label="Zoom">
        <ToolbarButton
          type="button"
          size={lightbox ? "md" : "sm"}
          labeled={false}
          aria-label="Zoom arrière"
          title="Zoom arrière"
          disabled={view.scale <= MIN_SCALE}
          onClick={() => zoom(1 / ZOOM_STEP)}
        >
          <Icon icon={MinusOutline} />
        </ToolbarButton>
        <span className="w-11 text-center text-caption-sm-regular text-secondary tabular-nums" aria-live="polite">
          {percent}%
        </span>
        <ToolbarButton
          type="button"
          size={lightbox ? "md" : "sm"}
          labeled={false}
          aria-label="Zoom avant"
          title="Zoom avant"
          disabled={view.scale >= MAX_SCALE}
          onClick={() => zoom(ZOOM_STEP)}
        >
          <Icon icon={AddOutline} />
        </ToolbarButton>
        <ToolbarButton
          type="button"
          size={lightbox ? "md" : "sm"}
          labeled={false}
          aria-label="Ajuster à la zone"
          title="Ajuster à la zone"
          onClick={reset}
        >
          <Icon icon={RefreshOutline} />
        </ToolbarButton>
      </ToolbarGroup>
      {onExpand && (
        <>
          <ToolbarSeparator />
          <ToolbarButton
            type="button"
            size="sm"
            labeled={false}
            aria-label="Plein écran"
            title="Plein écran"
            onClick={onExpand}
          >
            <Icon icon={FullScreenOutline} />
          </ToolbarButton>
        </>
      )}
      {onClose && (
        <>
          <ToolbarSeparator />
          <ToolbarButton
            type="button"
            size="md"
            labeled={false}
            aria-label="Fermer"
            title="Fermer (Échap)"
            onClick={onClose}
          >
            <Icon icon={CloseOutline} />
          </ToolbarButton>
        </>
      )}
    </Toolbar>
  );

  return (
    <div
      role="group"
      aria-label="Diagramme Mermaid"
      className={lightbox ? "relative size-full" : "group/mermaid relative"}
    >
      <div
        ref={viewportRef}
        data-testid="plus-mermaid-viewport"
        className={`relative overflow-hidden ${dragging ? "cursor-grabbing" : "cursor-grab"} ${lightbox ? "size-full" : "w-full"}`}
        style={{ height: lightbox ? undefined : height || undefined, touchAction: lightbox ? "none" : "pan-x pan-y" }}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        onDoubleClick={onDoubleClick}
      >
        <div
          ref={contentRef}
          className="absolute top-0 left-0 origin-top-left select-none"
          style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})` }}
        />
      </div>
      <div
        className={
          lightbox
            ? "absolute bottom-8 left-1/2 -translate-x-1/2"
            : "absolute right-2 bottom-2 opacity-0 transition-opacity group-hover/mermaid:opacity-100 focus-within:opacity-100 [@media(hover:none)]:opacity-100"
        }
      >
        {toolbar}
      </div>
    </div>
  );
}

function MermaidLightbox(props: { svg: string; onClose: () => void }) {
  const { svg, onClose } = props;
  const dialogRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    // À l'image suivante : l'éditeur reprend le focus juste après le clic sur « Plein écran ».
    const frame = requestAnimationFrame(() => dialogRef.current?.focus());
    return () => {
      cancelAnimationFrame(frame);
      opener?.focus({ preventScroll: true });
    };
  }, []);

  const dialog = (
    <div
      ref={dialogRef}
      role="dialog"
      aria-modal="true"
      aria-label="Diagramme Mermaid en plein écran"
      tabIndex={-1}
      className="plus-mermaid-lightbox fixed inset-0 z-50 bg-surface-1 outline-none"
    >
      <MermaidCanvas svg={svg} variant="lightbox" onClose={onClose} />
    </div>
  );
  const portal = document.querySelector("#editor-portal") ?? document.body;
  return ReactDOM.createPortal(dialog, portal);
}

/** Diagramme rendu, zoomable dans la page, avec son plein écran. */
export function MermaidViewer(props: { svg: string; onDoubleClick?: () => void }) {
  const { svg, onDoubleClick } = props;
  const [expanded, setExpanded] = useState(false);
  const close = useCallback(() => setExpanded(false), []);
  return (
    <>
      <MermaidCanvas
        svg={svg}
        variant="inline"
        onExpand={() => setExpanded(true)}
        onDoubleClick={onDoubleClick ?? (() => setExpanded(true))}
      />
      {expanded && <MermaidLightbox svg={svg} onClose={close} />}
    </>
  );
}
