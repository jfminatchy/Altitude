/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.13 : petit panneau flottant (éditeur de cellule, tris, filtres, colonnes).
 *
 * Il s'affiche sous l'élément qui le contient, dans un portail : le tableau défile horizontalement
 * et couperait un panneau placé à l'intérieur. Le bloc vit dans l'éditeur de la page (ProseMirror) :
 * les touches tapées dans le panneau ne remontent pas à l'éditeur. Fermeture : clic dehors, Échap,
 * défilement de la page.
 */

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { CSSProperties, ReactNode } from "react";
import { createPortal } from "react-dom";
import { cn } from "@plane/utils";

type Props = {
  onClose: () => void;
  children: ReactNode;
  className?: string;
  align?: "left" | "right";
};

export function PlusPopover(props: Props) {
  const { onClose, children, className, align = "left" } = props;
  const anchor = useRef<HTMLSpanElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const [style, setStyle] = useState<CSSProperties | null>(null);

  useLayoutEffect(() => {
    const rect = anchor.current?.parentElement?.getBoundingClientRect();
    if (!rect) return;
    const top = Math.min(rect.bottom + 4, window.innerHeight - 120);
    setStyle(align === "right" ? { top, right: window.innerWidth - rect.right } : { top, left: rect.left });
  }, [align]);

  useEffect(() => {
    const inside = (target: EventTarget | null) => !!panel.current && panel.current.contains(target as Node);
    const onDown = (event: MouseEvent) => {
      if (!inside(event.target)) onClose();
    };
    const onScroll = (event: Event) => {
      if (!inside(event.target)) onClose();
    };
    document.addEventListener("mousedown", onDown);
    window.addEventListener("scroll", onScroll, true);
    return () => {
      document.removeEventListener("mousedown", onDown);
      window.removeEventListener("scroll", onScroll, true);
    };
  }, [onClose]);

  return (
    <span ref={anchor} className="hidden">
      {style &&
        createPortal(
          <div
            ref={panel}
            role="dialog"
            style={style}
            className={cn(
              "fixed z-[60] max-h-[70vh] min-w-56 overflow-y-auto rounded-md border border-subtle bg-surface-1 p-2 shadow-raised-200",
              className
            )}
            onKeyDown={(event) => {
              event.stopPropagation();
              if (event.key === "Escape") onClose();
            }}
          >
            {children}
          </div>,
          document.body
        )}
    </span>
  );
}

export const inputClass =
  "w-full rounded-md border border-subtle bg-surface-1 px-2 py-1 text-body-xs-regular text-primary outline-none focus:border-accent-strong";
