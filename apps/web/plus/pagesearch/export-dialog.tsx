/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.11 : exporter une page (et ses sous-pages), une collection, un projet ou le wiki
 * en Markdown, HTML ou PDF, dans une archive zip produite par la file d'export du lot 3.
 */

import { useState } from "react";
import { mutate } from "swr";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogHeader,
  DialogHeading,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { setToast } from "@plane/blocks/toast";
import { cn } from "@plane/utils";
import { jobsKey, PlusExportJobs } from "@/plus/exports/export-jobs";
import { plusExportService } from "@/plus/exports/service";

export type TPlusPageExportScope =
  | { scope: "page"; page_id: string }
  | { scope: "collection"; collection_id: string }
  | { scope: "project"; project_id: string }
  | { scope: "wiki" };

export const PAGE_EXPORT_FORMATS = [
  { key: "md", label: "Markdown", hint: "Texte simple, lisible partout (.md)" },
  { key: "html", label: "HTML", hint: "Pages web autonomes, avec un sommaire" },
  { key: "pdf", label: "PDF", hint: "Un PDF par page, texte seulement" },
] as const;

export type TPlusPageExportFormat = (typeof PAGE_EXPORT_FORMATS)[number]["key"];

/** Met l'export en file ; renvoie vrai si la demande est acceptée. */
export const requestPageExport = async (
  workspaceSlug: string,
  target: TPlusPageExportScope,
  format: TPlusPageExportFormat,
  options: { include_children?: boolean; include_archived?: boolean } = {}
) => {
  try {
    await plusExportService.create(workspaceSlug, { kind: "pages", format, params: { ...target, ...options } });
    await mutate(jobsKey(workspaceSlug));
    setToast({
      type: "success",
      title: "Export demandé",
      message: "L'archive est en préparation ; elle se télécharge depuis la liste des exports.",
    });
    return true;
  } catch (error) {
    setToast({ type: "error", title: "Export impossible", message: (error as Error).message });
    return false;
  }
};

export function PlusFormatPicker(props: {
  value: TPlusPageExportFormat;
  onChange: (value: TPlusPageExportFormat) => void;
}) {
  return (
    <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Format">
      {PAGE_EXPORT_FORMATS.map((option) => (
        <button
          key={option.key}
          type="button"
          role="radio"
          aria-checked={props.value === option.key}
          onClick={() => props.onChange(option.key)}
          className={cn(
            "flex flex-col items-start gap-0.5 rounded-md border border-subtle bg-layer-1 px-3 py-2 text-left hover:bg-layer-transparent-hover",
            { "border-accent-strong bg-accent-subtle": props.value === option.key }
          )}
        >
          <span className="text-body-xs-medium text-primary">{option.label}</span>
          <span className="text-caption-sm-regular text-tertiary">{option.hint}</span>
        </button>
      ))}
    </div>
  );
}

export function PlusPageExportDialog(props: {
  workspaceSlug: string;
  target: TPlusPageExportScope;
  title: string;
  onClose: () => void;
}) {
  const { workspaceSlug, target, title, onClose } = props;
  const [format, setFormat] = useState<TPlusPageExportFormat>("md");
  const [includeChildren, setIncludeChildren] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const submit = async () => {
    setIsSubmitting(true);
    await requestPageExport(
      workspaceSlug,
      target,
      format,
      target.scope === "page" ? { include_children: includeChildren } : {}
    );
    setIsSubmitting(false);
  };

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent size="md" aria-label="Exporter">
        <DialogMain>
          <DialogHeader>
            <DialogHeading>
              <DialogTitle>Exporter « {title} »</DialogTitle>
            </DialogHeading>
          </DialogHeader>
          <DialogBody tabIndex={0}>
            <div className="flex flex-col gap-4">
              <PlusFormatPicker value={format} onChange={setFormat} />
              {target.scope === "page" && (
                <label className="flex items-center gap-2 text-body-xs-regular text-secondary">
                  <input
                    type="checkbox"
                    checked={includeChildren}
                    onChange={(e) => setIncludeChildren(e.target.checked)}
                  />
                  Inclure les sous-pages (rangées dans des dossiers)
                </label>
              )}
              <p className="text-caption-md-regular text-tertiary">
                L&apos;archive zip est préparée en arrière-plan puis reste téléchargeable 7 jours. Seules les pages que
                vous pouvez lire y figurent.
              </p>
              <section className="flex flex-col gap-2">
                <h3 className="text-body-sm-semibold text-primary">Mes exports de pages</h3>
                <PlusExportJobs workspaceSlug={workspaceSlug} kinds={["pages"]} />
              </section>
            </div>
          </DialogBody>
        </DialogMain>
        <DialogActions>
          <Button stretch="auto" variant="secondary" size="lg" type="button" onClick={onClose} label="Fermer" />
          <Button
            stretch="auto"
            variant="primary"
            size="lg"
            type="button"
            loading={isSubmitting}
            onClick={() => void submit()}
            label="Exporter"
          />
        </DialogActions>
      </DialogContent>
    </Dialog>
  );
}
