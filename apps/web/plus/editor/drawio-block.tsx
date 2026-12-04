/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 7.8 : bloc « diagramme Draw.io » d'une page.
 *
 * L'éditeur diagrams.net s'ouvre en plein écran dans une iframe (mode « embed », protocole JSON par
 * postMessage). À l'enregistrement, on demande à diagrams.net un SVG modifiable (XML compris), que
 * l'API garde comme fichier joint de la page ; le bloc reçoit l'identifiant de cette nouvelle révision.
 * L'URL de diagrams.net vient du serveur (PLUS_DRAWIO_URL, pour une instance hors ligne).
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { setToast } from "@plane/blocks/toast";
import type { TPlusDrawioAttributes, TPlusNodeViewProps } from "@plane/editor";
import { cn } from "@plane/utils";
import { plusEditorService } from "./service";

type TDrawioMessage = { event: string; xml?: string; data?: string; exit?: boolean; modified?: boolean };

/** Contenu d'une URL data:image/svg+xml (base64 ou texte). */
export const svgFromDataUrl = (dataUrl: string): string => {
  const [header, payload = ""] = dataUrl.split(",", 2);
  if (!header.includes(";base64")) return decodeURIComponent(payload);
  const bytes = Uint8Array.from(atob(payload), (c) => c.charCodeAt(0));
  return new TextDecoder().decode(bytes);
};

type EditorProps = {
  drawioUrl: string;
  workspaceSlug: string;
  pageId: string;
  attrs: TPlusDrawioAttributes;
  onSaved: (diagramId: string) => void;
  onClose: () => void;
};

function DrawioEditor(props: EditorProps) {
  const { drawioUrl, workspaceSlug, pageId, attrs, onSaved, onClose } = props;
  const frameRef = useRef<HTMLIFrameElement>(null);
  const exitAfterSave = useRef(false);
  const previousId = useRef(attrs.diagram_id);
  const origin = new URL(drawioUrl).origin;
  const src = `${drawioUrl}/?embed=1&proto=json&spin=1&lang=fr&saveAndExit=1&noExitBtn=0&libraries=1`;

  const post = useCallback(
    (message: Record<string, unknown>) => frameRef.current?.contentWindow?.postMessage(JSON.stringify(message), origin),
    [origin]
  );

  useEffect(() => {
    const onMessage = async (event: MessageEvent) => {
      if (event.origin !== origin || event.source !== frameRef.current?.contentWindow) return;
      let message: TDrawioMessage;
      try {
        message = JSON.parse(String(event.data)) as TDrawioMessage;
      } catch {
        return;
      }
      if (message.event === "init") {
        const xml = previousId.current
          ? ((await plusEditorService.diagram(workspaceSlug, previousId.current).catch(() => null))?.xml ?? "")
          : "";
        post({ action: "load", xml, autosave: 0, title: attrs.title ?? "Diagramme" });
      } else if (message.event === "save") {
        exitAfterSave.current = !!message.exit;
        post({ action: "export", format: "xmlsvg", xml: message.xml, spinKey: "saving" });
      } else if (message.event === "export" && message.data) {
        try {
          const diagram = await plusEditorService.saveDiagram(workspaceSlug, pageId, {
            xml: message.xml ?? "",
            svg: svgFromDataUrl(message.data),
            title: attrs.title ?? undefined,
            previous_id: previousId.current,
          });
          previousId.current = diagram.id;
          onSaved(diagram.id);
          post({ action: "status", message: "Enregistré", modified: false });
          if (exitAfterSave.current) onClose();
        } catch (error) {
          post({ action: "spinner", show: false });
          setToast({ type: "error", title: "Diagramme non enregistré", message: (error as Error).message });
        }
      } else if (message.event === "exit") {
        onClose();
      }
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [attrs.title, onClose, onSaved, origin, pageId, post, workspaceSlug]);

  return createPortal(
    <div className="fixed inset-0 z-[100] flex flex-col bg-surface-1" role="dialog" aria-label="Éditeur de diagramme">
      <iframe
        ref={frameRef}
        src={src}
        title="Éditeur diagrams.net"
        className="size-full border-0"
        // diagrams.net est un autre domaine : allow-same-origin lui garde son propre stockage, sans accès à Plane.
        // oxlint-disable-next-line react/iframe-missing-sandbox
        sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-downloads allow-modals"
      />
    </div>,
    document.body
  );
}

export function PlusDrawioBlock(props: TPlusNodeViewProps<TPlusDrawioAttributes>) {
  const { attrs, editable, selected, updateAttributes, deleteNode } = props;
  const { workspaceSlug: slugParam, pageId: pageParam } = useParams();
  const workspaceSlug = slugParam?.toString() ?? "";
  const pageId = pageParam?.toString() ?? "";
  const [isEditing, setIsEditing] = useState(false);
  const { data: config } = useSWR(workspaceSlug ? `PLUS_EDITOR_CONFIG_${workspaceSlug}` : null, () =>
    plusEditorService.config(workspaceSlug)
  );

  // Un bloc qu'on vient d'insérer ouvre directement l'éditeur.
  useEffect(() => {
    if (editable && !attrs.diagram_id && config) setIsEditing(true);
  }, [attrs.diagram_id, config, editable]);

  const handleClose = useCallback(() => {
    setIsEditing(false);
    if (!attrs.diagram_id) deleteNode();
  }, [attrs.diagram_id, deleteNode]);

  const handleSaved = useCallback(
    (diagramId: string) => updateAttributes({ diagram_id: diagramId }),
    [updateAttributes]
  );

  return (
    <div
      contentEditable={false}
      className={cn("group/drawio relative my-2 rounded-md border border-transparent", {
        "border-accent-strong": selected,
      })}
    >
      {attrs.diagram_id ? (
        <img
          src={plusEditorService.diagramImageUrl(workspaceSlug, attrs.diagram_id)}
          alt={attrs.title || "Diagramme"}
          className="mx-auto max-h-[640px] max-w-full"
          onDoubleClick={() => editable && setIsEditing(true)}
        />
      ) : (
        <div className="rounded-md border border-dashed border-subtle px-3 py-6 text-center text-body-xs-regular text-tertiary">
          Diagramme vide
        </div>
      )}
      {editable && (
        <div className="absolute top-2 right-2 hidden group-hover/drawio:block">
          <Button
            variant="secondary"
            size="sm"
            stretch="auto"
            label="Modifier le diagramme"
            onClick={() => setIsEditing(true)}
          />
        </div>
      )}
      {isEditing && config && pageId && (
        <DrawioEditor
          drawioUrl={config.drawio_url}
          workspaceSlug={workspaceSlug}
          pageId={pageId}
          attrs={attrs}
          onSaved={handleSaved}
          onClose={handleClose}
        />
      )}
    </div>
  );
}
