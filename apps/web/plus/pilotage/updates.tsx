/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.16 : fil des mises à jour d'un projet, d'un cycle ou d'un module, avec commentaires.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { Loader } from "@plane/blocks/skeleton";
import type { TPlusUpdate, TPlusUpdateScope, TPlusUpdateStatus } from "./service";
import { plusPilotageService } from "./service";
import { PlusUpdateStatusBadge, UPDATE_STATUSES, formatDateTime, inputClass } from "./ui";

type Props = {
  workspaceSlug: string;
  projectId: string;
  scope: TPlusUpdateScope;
  /** Membres et administrateurs : publier et commenter. */
  canPost: boolean;
  /** Nombre maximum de mises à jour affichées (toutes par défaut). */
  limit?: number;
  onChanged?: () => void;
};

const fail = (error: unknown) =>
  setToast({ type: "error", title: "Action impossible", message: (error as Error).message });

export const updatesKey = (projectId: string, scope: TPlusUpdateScope) =>
  `PLUS_UPDATES_${projectId}_${scope.cycleId ?? scope.moduleId ?? (scope.projectOnly ? "project" : "all")}`;

function StatusPicker(props: { value: TPlusUpdateStatus; onChange: (value: TPlusUpdateStatus) => void }) {
  return (
    <span className="flex flex-wrap gap-2" role="radiogroup" aria-label="Statut">
      {UPDATE_STATUSES.map((s) => (
        <button
          key={s.value}
          type="button"
          role="radio"
          aria-checked={props.value === s.value}
          onClick={() => props.onChange(s.value)}
          className="flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-caption-md-medium"
          style={
            props.value === s.value
              ? { borderColor: s.color, color: s.color, background: `${s.color}1f` }
              : { borderColor: "var(--border-color-subtle)" }
          }
        >
          <span className="size-2 rounded-full" style={{ background: s.color }} />
          {s.label}
        </button>
      ))}
    </span>
  );
}

/** Formulaire de publication (ou de modification) d'une mise à jour. */
export function PlusUpdateComposer(props: {
  initial?: TPlusUpdate;
  onSubmit: (data: { status: TPlusUpdateStatus; description: string }) => Promise<void>;
  onCancel?: () => void;
}) {
  const [status, setStatus] = useState<TPlusUpdateStatus>(props.initial?.status ?? "on_track");
  const [text, setText] = useState(props.initial?.description ?? "");
  const [isSubmitting, setIsSubmitting] = useState(false);

  const submit = async () => {
    setIsSubmitting(true);
    try {
      await props.onSubmit({ status, description: text.trim() });
      if (!props.initial) setText("");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="flex flex-col gap-2 rounded-md border border-subtle bg-layer-1 p-3">
      <StatusPicker value={status} onChange={setStatus} />
      <textarea
        className={`${inputClass} min-h-20`}
        placeholder="Où en est-on ? Ce qui avance, ce qui bloque, les prochaines étapes…"
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <span className="flex justify-end gap-2">
        {props.onCancel && (
          <button type="button" className="text-body-xs-medium text-secondary hover:underline" onClick={props.onCancel}>
            Annuler
          </button>
        )}
        <button
          type="button"
          className="rounded-md bg-accent-primary px-3 py-1.5 text-body-xs-medium text-on-color disabled:opacity-50"
          disabled={!text.trim() || isSubmitting}
          onClick={submit}
        >
          {props.initial ? "Enregistrer" : "Publier la mise à jour"}
        </button>
      </span>
    </div>
  );
}

const UpdateComments = observer(function UpdateComments(props: {
  workspaceSlug: string;
  projectId: string;
  update: TPlusUpdate;
  canPost: boolean;
  onChanged: () => void;
}) {
  const { workspaceSlug, projectId, update, canPost, onChanged } = props;
  const { data: comments, mutate } = useSWR(`PLUS_UPDATE_COMMENTS_${update.id}`, () =>
    plusPilotageService.comments(workspaceSlug, projectId, update.id)
  );
  const [text, setText] = useState("");

  const add = async () => {
    try {
      await plusPilotageService.addComment(workspaceSlug, projectId, update.id, text.trim());
      setText("");
      await mutate();
      onChanged();
    } catch (error) {
      fail(error);
    }
  };

  return (
    <div className="ml-4 flex flex-col gap-2 border-l border-subtle pl-3">
      {(comments ?? []).map((c) => (
        <div key={c.id} className="flex flex-col gap-0.5">
          <span className="flex items-center gap-2 text-caption-md-regular text-tertiary">
            <span className="text-caption-md-medium text-secondary">
              {c.created_by?.display_name ?? "Ancien membre"}
            </span>
            {formatDateTime(c.created_at)}
            {c.can_delete && (
              <button
                type="button"
                className="text-danger-primary hover:underline"
                onClick={async () => {
                  try {
                    await plusPilotageService.deleteComment(workspaceSlug, projectId, update.id, c.id);
                    await mutate();
                    onChanged();
                  } catch (error) {
                    fail(error);
                  }
                }}
              >
                Supprimer
              </button>
            )}
          </span>
          <p className="text-body-xs-regular whitespace-pre-wrap text-primary">{c.description}</p>
        </div>
      ))}
      {canPost && (
        <span className="flex gap-2">
          <input
            className={inputClass}
            placeholder="Répondre…"
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && text.trim() && add()}
          />
          <button
            type="button"
            className="shrink-0 text-body-xs-medium text-accent-primary hover:underline disabled:opacity-40"
            disabled={!text.trim()}
            onClick={add}
          >
            Commenter
          </button>
        </span>
      )}
    </div>
  );
});

function UpdateItem(props: {
  workspaceSlug: string;
  projectId: string;
  update: TPlusUpdate;
  canPost: boolean;
  showScope: boolean;
  onChanged: () => void;
}) {
  const { workspaceSlug, projectId, update, canPost, showScope, onChanged } = props;
  const [isEditing, setIsEditing] = useState(false);
  const [showComments, setShowComments] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const scopeLabel = update.cycle_name
    ? `Cycle ${update.cycle_name}`
    : update.module_name
      ? `Module ${update.module_name}`
      : null;

  if (isEditing) {
    return (
      <PlusUpdateComposer
        initial={update}
        onCancel={() => setIsEditing(false)}
        onSubmit={async (data) => {
          try {
            await plusPilotageService.editUpdate(workspaceSlug, projectId, update.id, data);
            setIsEditing(false);
            onChanged();
          } catch (error) {
            fail(error);
          }
        }}
      />
    );
  }

  return (
    <article className="flex flex-col gap-2 rounded-md border border-subtle p-3" data-plus-update={update.id}>
      <header className="flex flex-wrap items-center gap-2">
        <PlusUpdateStatusBadge status={update.status} />
        <span className="text-body-xs-medium text-primary">{update.created_by?.display_name ?? "Ancien membre"}</span>
        <span className="text-caption-md-regular text-tertiary">
          {formatDateTime(update.created_at)}
          {update.edited_at ? " · modifiée" : ""}
        </span>
        {showScope && scopeLabel && (
          <span className="rounded bg-layer-3 px-1.5 py-0.5 text-caption-md-regular text-secondary">{scopeLabel}</span>
        )}
        <span className="ml-auto flex gap-3 text-caption-md-medium">
          {update.can_edit && (
            <button type="button" className="text-secondary hover:underline" onClick={() => setIsEditing(true)}>
              Modifier
            </button>
          )}
          {update.can_delete && (
            <button
              type="button"
              className="text-danger-primary hover:underline"
              onClick={() => setConfirmDelete(true)}
            >
              Supprimer
            </button>
          )}
        </span>
      </header>
      <p className="text-body-sm-regular whitespace-pre-wrap text-primary">{update.description}</p>
      <button
        type="button"
        className="self-start text-caption-md-medium text-secondary hover:underline"
        onClick={() => setShowComments(!showComments)}
      >
        {update.comment_count
          ? `${update.comment_count} commentaire${update.comment_count > 1 ? "s" : ""}`
          : "Commenter"}
      </button>
      {showComments && (
        <UpdateComments
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          update={update}
          canPost={canPost}
          onChanged={onChanged}
        />
      )}
      {confirmDelete && (
        <ConfirmDialog
          isOpen
          handleClose={() => setConfirmDelete(false)}
          handleSubmit={async () => {
            try {
              await plusPilotageService.deleteUpdate(workspaceSlug, projectId, update.id);
              setConfirmDelete(false);
              onChanged();
            } catch (error) {
              fail(error);
            }
          }}
          isSubmitting={false}
          variant="danger"
          title="Supprimer cette mise à jour ?"
          content="La mise à jour et ses commentaires seront supprimés."
          primaryButtonText={{ default: "Supprimer", loading: "Suppression…" }}
          secondaryButtonText="Annuler"
        />
      )}
    </article>
  );
}

export const PlusUpdatesFeed = observer(function PlusUpdatesFeed(props: Props) {
  const { workspaceSlug, projectId, scope, canPost, limit, onChanged } = props;
  const {
    data: updates,
    mutate,
    isLoading,
  } = useSWR(updatesKey(projectId, scope), () => plusPilotageService.updates(workspaceSlug, projectId, scope));
  const refresh = () => {
    void mutate();
    onChanged?.();
  };
  const shown = limit ? (updates ?? []).slice(0, limit) : (updates ?? []);

  return (
    <div className="flex flex-col gap-3">
      {canPost && (
        <PlusUpdateComposer
          onSubmit={async (data) => {
            try {
              await plusPilotageService.createUpdate(workspaceSlug, projectId, {
                ...data,
                cycle_id: scope.cycleId,
                module_id: scope.moduleId,
              });
              setToast({ type: "success", title: "Mise à jour publiée" });
              refresh();
            } catch (error) {
              fail(error);
            }
          }}
        />
      )}
      {isLoading && (
        <Loader>
          <Loader.Item height="80px" />
        </Loader>
      )}
      {!isLoading && shown.length === 0 && (
        <p className="text-body-xs-regular text-tertiary">Aucune mise à jour publiée pour le moment.</p>
      )}
      {shown.map((update) => (
        <UpdateItem
          key={update.id}
          workspaceSlug={workspaceSlug}
          projectId={projectId}
          update={update}
          canPost={canPost}
          showScope={!scope.cycleId && !scope.moduleId}
          onChanged={refresh}
        />
      ))}
    </div>
  );
});
