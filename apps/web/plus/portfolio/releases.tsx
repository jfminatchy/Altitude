/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 1.20 : versions (releases) d'un ou plusieurs projets : nom, date, état, étiquette de version,
 * étiquettes, tâches incluses, avancement, liste des changements, notes de version, liens et commentaires.
 */

import { useState } from "react";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { Button } from "@makeplane/propel/components/button";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { Loader } from "@plane/blocks/skeleton";
import { setToast } from "@plane/blocks/toast";
import { ExistingIssuesListModal } from "@/components/core/modals/existing-issues-list-modal";
import { useAppRouter } from "@/hooks/use-app-router";
import { PlusCard, PlusProgressBar, formatDate, formatDateTime } from "@/plus/pilotage/ui";
import type { TPlusRelease, TPlusReleaseStatus } from "./service";
import { plusPortfolioService } from "./service";
import {
  PlusChecklist,
  PlusEmpty,
  PlusField,
  PlusFormDialog,
  PlusIssueTable,
  PlusPageHeading,
  fail,
  inputClass,
  textToHtml,
  useWorkspaceOptions,
} from "./ui";

export const RELEASE_STATUSES: { value: TPlusReleaseStatus; label: string; color: string }[] = [
  { value: "unreleased", label: "À venir", color: "#3b82f6" },
  { value: "released", label: "Publiée", color: "#16a34a" },
  { value: "cancelled", label: "Annulée", color: "#a3a3a3" },
];

function StatusBadge(props: { release: TPlusRelease }) {
  const status = RELEASE_STATUSES.find((s) => s.value === props.release.status) ?? RELEASE_STATUSES[0];
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-subtle px-2 py-0.5 text-caption-md-medium text-secondary">
      <span className="size-2 rounded-full" style={{ background: status.color }} />
      {status.label}
      {props.release.is_latest && " · dernière"}
      {props.release.is_prerelease && " · préversion"}
    </span>
  );
}

const decode = (text: string) =>
  text
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#x27;|&#39;/g, "'")
    .replace(/&amp;/g, "&");

/** Notes HTML -> lignes éditables : « ## Titre », « - élément », paragraphes. */
export const notesToText = (html: string) =>
  decode(
    html
      .replace(/<h[1-6][^>]*>(.*?)<\/h[1-6]>/gi, "\n## $1\n")
      .replace(/<li[^>]*>(.*?)<\/li>/gi, "- $1\n")
      .replace(/<\/p>/gi, "\n")
      .replace(/<br\s*\/?>/gi, "\n")
      .replace(/<[^>]+>/g, "")
  )
    .replace(/\n{3,}/g, "\n\n")
    .trim();

/** Lignes -> HTML : « ## » devient un titre, « - » un élément de liste, le reste des paragraphes. */
export const textToNotes = (text: string) => {
  const parts: string[] = [];
  let list: string[] = [];
  const flush = () => {
    if (list.length) parts.push(`<ul>${list.join("")}</ul>`);
    list = [];
  };
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) {
      flush();
      continue;
    }
    if (line.startsWith("- ")) {
      list.push(
        textToHtml(line.slice(2))
          .replace(/^<p>/, "<li>")
          .replace(/<\/p>$/, "</li>")
      );
      continue;
    }
    flush();
    if (line.startsWith("#"))
      parts.push(
        textToHtml(line.replace(/^#+\s*/, ""))
          .replace(/^<p>/, "<h3>")
          .replace(/<\/p>$/, "</h3>")
      );
    else parts.push(textToHtml(line));
  }
  flush();
  return parts.join("");
};

const ReleaseDialog = observer(function ReleaseDialog(props: {
  slug: string;
  release: TPlusRelease | null;
  onClose: () => void;
  onSaved: (release: TPlusRelease) => void;
}) {
  const { slug, release } = props;
  const { members, projects } = useWorkspaceOptions();
  const { data: tags, mutate: mutateTags } = useSWR(`PLUS_RELEASE_TAGS_${slug}`, () =>
    plusPortfolioService.releaseTags(slug)
  );
  const { data: labels } = useSWR(`PLUS_RELEASE_LABELS_${slug}`, () => plusPortfolioService.releaseLabels(slug));
  const [draft, setDraft] = useState({
    name: release?.name ?? "",
    status: release?.status ?? ("unreleased" as TPlusReleaseStatus),
    release_date: release?.release_date ?? "",
    tag_id: release?.tag_id ?? "",
    lead_id: release?.lead_id ?? "",
    description: notesToText(release?.description_html ?? ""),
    is_latest: release?.is_latest ?? false,
    is_prerelease: release?.is_prerelease ?? false,
  });
  const [projectIds, setProjectIds] = useState<string[]>(release?.project_ids ?? []);
  const [labelIds, setLabelIds] = useState<string[]>(release?.label_ids ?? []);
  const [newTag, setNewTag] = useState("");
  const set = (patch: Partial<typeof draft>) => setDraft((d) => ({ ...d, ...patch }));
  const save = async () => {
    const { description, ...rest } = draft;
    const data = {
      ...rest,
      release_date: draft.release_date || null,
      tag_id: draft.tag_id || null,
      lead_id: draft.lead_id || null,
      description_html: textToHtml(description),
      project_ids: projectIds,
      label_ids: labelIds,
    };
    try {
      const saved = release
        ? await plusPortfolioService.updateRelease(slug, release.id, data)
        : await plusPortfolioService.createRelease(slug, data);
      setToast({ type: "success", title: release ? "Version enregistrée" : `Version « ${saved.name} » créée` });
      props.onSaved(saved);
      props.onClose();
    } catch (error) {
      fail("Version non enregistrée")(error);
    }
  };
  const addTag = async () => {
    if (!newTag.trim()) return;
    try {
      const tag = await plusPortfolioService.createReleaseTag(slug, { version: newTag.trim() });
      await mutateTags();
      set({ tag_id: tag.id });
      setNewTag("");
    } catch (error) {
      fail("Étiquette de version non créée")(error);
    }
  };
  return (
    <PlusFormDialog
      title={release ? "Modifier la version" : "Nouvelle version"}
      onClose={props.onClose}
      onSubmit={save}
      size="lg"
    >
      <PlusField label="Nom">
        <input
          className={inputClass}
          value={draft.name}
          onChange={(e) => set({ name: e.target.value })}
          placeholder="Ex. Version 1.0"
        />
      </PlusField>
      <div className="grid grid-cols-2 gap-3">
        <PlusField label="État">
          <select
            className={inputClass}
            value={draft.status}
            onChange={(e) => set({ status: e.target.value as TPlusReleaseStatus })}
          >
            {RELEASE_STATUSES.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
        </PlusField>
        <PlusField label="Date de version">
          <input
            type="date"
            className={inputClass}
            value={draft.release_date}
            onChange={(e) => set({ release_date: e.target.value })}
          />
        </PlusField>
        <PlusField label="Étiquette de version (numéro)">
          <select className={inputClass} value={draft.tag_id} onChange={(e) => set({ tag_id: e.target.value })}>
            <option value="">—</option>
            {(tags ?? []).map((t) => (
              <option key={t.id} value={t.id}>
                {t.version}
              </option>
            ))}
          </select>
        </PlusField>
        <PlusField label="Responsable">
          <select className={inputClass} value={draft.lead_id} onChange={(e) => set({ lead_id: e.target.value })}>
            <option value="">—</option>
            {members.map((m) => (
              <option key={m.id} value={m.id}>
                {m.label}
              </option>
            ))}
          </select>
        </PlusField>
      </div>
      <div className="flex gap-2">
        <input
          className={inputClass}
          value={newTag}
          onChange={(e) => setNewTag(e.target.value)}
          placeholder="Nouveau numéro, ex. v1.1.0"
          aria-label="Nouveau numéro de version"
        />
        <Button
          size="sm"
          stretch="auto"
          variant="secondary"
          type="button"
          label="Créer"
          onClick={() => void addTag()}
        />
      </div>
      <div className="flex gap-4 text-body-xs-regular text-secondary">
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={draft.is_latest} onChange={(e) => set({ is_latest: e.target.checked })} />{" "}
          Dernière version
        </label>
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={draft.is_prerelease}
            onChange={(e) => set({ is_prerelease: e.target.checked })}
          />{" "}
          Préversion
        </label>
      </div>
      <PlusField label="Description">
        <textarea
          className={`${inputClass} min-h-16`}
          value={draft.description}
          onChange={(e) => set({ description: e.target.value })}
        />
      </PlusField>
      <PlusChecklist label="Projets" options={projects} value={projectIds} onChange={setProjectIds} />
      <PlusChecklist
        label="Étiquettes"
        options={(labels ?? []).map((l) => ({ id: l.id, label: l.name }))}
        value={labelIds}
        onChange={setLabelIds}
        emptyText="Aucune étiquette de version."
      />
    </PlusFormDialog>
  );
});

export const PlusReleasesPage = observer(function PlusReleasesPage() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const router = useAppRouter();
  const { projectName } = useWorkspaceOptions();
  const { data } = useSWR(slug ? `PLUS_RELEASES_${slug}` : null, () => plusPortfolioService.releases(slug));
  const [creating, setCreating] = useState(false);
  return (
    <div className="flex h-full flex-col gap-5 overflow-y-auto p-6">
      <PlusPageHeading
        title="Versions"
        description="Une version regroupe les tâches livrées ensemble, sur un ou plusieurs projets, avec sa date, son état, ses notes de version et la liste des changements."
        action={
          <Button
            size="sm"
            stretch="auto"
            variant="primary"
            label="Nouvelle version"
            onClick={() => setCreating(true)}
          />
        }
      />
      {!data && (
        <Loader className="h-32 w-full">
          <Loader.Item height="100%" />
        </Loader>
      )}
      {data && data.length === 0 && <PlusEmpty>Aucune version pour l&apos;instant.</PlusEmpty>}
      {data && data.length > 0 && (
        <div className="overflow-x-auto rounded-lg border border-subtle">
          <table className="w-full text-body-xs-regular">
            <thead className="bg-layer-2 text-left text-tertiary">
              <tr>
                <th className="px-3 py-2 font-medium">Version</th>
                <th className="px-3 py-2 font-medium">Numéro</th>
                <th className="px-3 py-2 font-medium">État</th>
                <th className="px-3 py-2 font-medium">Date</th>
                <th className="px-3 py-2 font-medium">Projets</th>
                <th className="w-1/4 px-3 py-2 font-medium">Avancement</th>
              </tr>
            </thead>
            <tbody>
              {data.map((release) => (
                <tr key={release.id} className="border-t border-subtle">
                  <td className="px-3 py-2">
                    <Link
                      href={`/${slug}/releases/${release.id}/`}
                      className="text-body-xs-medium text-primary hover:underline"
                    >
                      {release.name}
                    </Link>
                  </td>
                  <td className="px-3 py-2 text-secondary">{release.tag_version ?? "—"}</td>
                  <td className="px-3 py-2">
                    <StatusBadge release={release} />
                  </td>
                  <td className="px-3 py-2 text-secondary">{formatDate(release.release_date)}</td>
                  <td className="max-w-60 truncate px-3 py-2 text-secondary">
                    {release.project_ids.map(projectName).join(", ") || "—"}
                  </td>
                  <td className="px-3 py-2">
                    {release.progress && <PlusProgressBar progress={release.progress} showLegend={false} />}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {creating && (
        <ReleaseDialog
          slug={slug}
          release={null}
          onClose={() => setCreating(false)}
          onSaved={(r) => router.push(`/${slug}/releases/${r.id}/`)}
        />
      )}
    </div>
  );
});

const ReleaseNotes = observer(function ReleaseNotes(props: { slug: string; releaseId: string }) {
  const { slug, releaseId } = props;
  const { data, mutate } = useSWR(`PLUS_RELEASE_NOTES_${releaseId}`, () =>
    plusPortfolioService.changelog(slug, releaseId)
  );
  const [editing, setEditing] = useState<string | null>(null);
  const save = async () => {
    try {
      await plusPortfolioService.saveChangelog(slug, releaseId, textToNotes(editing ?? ""));
      setEditing(null);
      await mutate();
    } catch (error) {
      fail("Notes non enregistrées")(error);
    }
  };
  const draft = async () => {
    try {
      const generated = await plusPortfolioService.draftChangelog(slug, releaseId);
      setEditing(notesToText(generated.description_html));
    } catch (error) {
      fail("Brouillon impossible")(error);
    }
  };
  return (
    <PlusCard
      title="Notes de version"
      action={
        editing === null ? (
          <span className="flex gap-2">
            <Button
              size="sm"
              stretch="auto"
              variant="secondary"
              label="Générer un brouillon"
              onClick={() => void draft()}
            />
            <Button
              size="sm"
              stretch="auto"
              variant="secondary"
              label="Modifier"
              onClick={() => setEditing(notesToText(data?.description_html ?? ""))}
            />
          </span>
        ) : null
      }
    >
      {editing !== null ? (
        <div className="flex flex-col gap-2">
          <textarea
            className={`${inputClass} font-mono min-h-48`}
            value={editing}
            onChange={(e) => setEditing(e.target.value)}
            aria-label="Notes de version"
          />
          <span className="text-caption-md-regular text-tertiary">
            « ## » pour un titre, « - » pour un élément de liste.
          </span>
          <span className="flex gap-2">
            <Button size="sm" stretch="auto" variant="primary" label="Enregistrer" onClick={() => void save()} />
            <Button size="sm" stretch="auto" variant="secondary" label="Annuler" onClick={() => setEditing(null)} />
          </span>
        </div>
      ) : data?.description_html ? (
        <div
          className="prose-sm max-w-none text-body-xs-regular text-primary prose [&_h2]:text-body-sm-semibold [&_h3]:mt-2 [&_h3]:text-body-xs-medium [&_ul]:list-disc [&_ul]:pl-5"
          // Contenu nettoyé par le serveur (validate_html_content de Plane).
          dangerouslySetInnerHTML={{ __html: data.description_html }}
        />
      ) : (
        <p className="text-body-xs-regular text-placeholder">
          Pas encore de notes : générez un brouillon à partir des tâches terminées.
        </p>
      )}
    </PlusCard>
  );
});

const Discussion = observer(function Discussion(props: { slug: string; releaseId: string }) {
  const { slug, releaseId } = props;
  const { data: comments, mutate: mutateComments } = useSWR(`PLUS_RELEASE_COMMENTS_${releaseId}`, () =>
    plusPortfolioService.comments(slug, releaseId)
  );
  const { data: links, mutate: mutateLinks } = useSWR(`PLUS_RELEASE_LINKS_${releaseId}`, () =>
    plusPortfolioService.links(slug, releaseId)
  );
  const [comment, setComment] = useState("");
  const [link, setLink] = useState({ title: "", url: "" });
  const run = async (action: () => Promise<unknown>, title: string) => {
    try {
      await action();
    } catch (error) {
      fail(title)(error);
    }
  };
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <PlusCard title={`Liens (${links?.length ?? 0})`}>
        <ul className="flex flex-col gap-1">
          {(links ?? []).map((l) => (
            <li key={l.id} className="flex items-center justify-between gap-2 text-body-xs-regular">
              <a href={l.url} target="_blank" rel="noreferrer" className="truncate text-accent-primary hover:underline">
                {l.title || l.url}
              </a>
              <button
                type="button"
                className="text-caption-md-medium text-tertiary hover:text-danger-primary"
                onClick={() =>
                  void run(async () => {
                    await plusPortfolioService.deleteLink(slug, releaseId, l.id);
                    await mutateLinks();
                  }, "Lien non supprimé")
                }
              >
                Retirer
              </button>
            </li>
          ))}
        </ul>
        <div className="grid grid-cols-[1fr_2fr_auto] gap-2">
          <input
            className={inputClass}
            placeholder="Titre"
            value={link.title}
            onChange={(e) => setLink({ ...link, title: e.target.value })}
            aria-label="Titre du lien"
          />
          <input
            className={inputClass}
            placeholder="https://…"
            value={link.url}
            onChange={(e) => setLink({ ...link, url: e.target.value })}
            aria-label="Adresse du lien"
          />
          <Button
            size="sm"
            stretch="auto"
            variant="secondary"
            label="Ajouter"
            disabled={!link.url.trim()}
            onClick={() =>
              void run(async () => {
                await plusPortfolioService.addLink(slug, releaseId, link);
                setLink({ title: "", url: "" });
                await mutateLinks();
              }, "Lien non ajouté")
            }
          />
        </div>
      </PlusCard>
      <PlusCard title={`Commentaires (${comments?.length ?? 0})`}>
        <ul className="flex flex-col gap-2">
          {(comments ?? []).map((c) => (
            <li key={c.id} className="flex flex-col gap-0.5 border-b border-subtle pb-2">
              <span className="text-caption-md-regular text-tertiary">
                {c.author_name} · {formatDateTime(c.created_at)}
              </span>
              <div className="text-body-xs-regular text-primary" dangerouslySetInnerHTML={{ __html: c.comment_html }} />
            </li>
          ))}
        </ul>
        <textarea
          className={`${inputClass} min-h-12`}
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          placeholder="Ajouter un commentaire…"
          aria-label="Commentaire"
        />
        <div>
          <Button
            size="sm"
            stretch="auto"
            variant="primary"
            label="Commenter"
            disabled={!comment.trim()}
            onClick={() =>
              void run(async () => {
                await plusPortfolioService.addComment(slug, releaseId, textToHtml(comment));
                setComment("");
                await mutateComments();
              }, "Commentaire non publié")
            }
          />
        </div>
      </PlusCard>
    </div>
  );
});

export const PlusReleasePage = observer(function PlusReleasePage() {
  const { workspaceSlug, releaseId } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const id = releaseId?.toString() ?? "";
  const router = useAppRouter();
  const { memberName } = useWorkspaceOptions();
  const {
    data: release,
    mutate,
    error,
  } = useSWR(slug && id ? `PLUS_RELEASE_${id}` : null, () => plusPortfolioService.release(slug, id));
  const { data: changes, mutate: mutateChanges } = useSWR(slug && id ? `PLUS_RELEASE_CHANGES_${id}` : null, () =>
    plusPortfolioService.releaseChanges(slug, id)
  );
  const { data: labels } = useSWR(slug ? `PLUS_RELEASE_LABELS_${slug}` : null, () =>
    plusPortfolioService.releaseLabels(slug)
  );
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [picking, setPicking] = useState(false);

  if (error) return <PlusEmpty>{(error as Error).message}</PlusEmpty>;
  if (!release || !changes)
    return (
      <Loader className="m-6 h-64">
        <Loader.Item height="100%" />
      </Loader>
    );
  const link = async (add: string[], remove: string[]) => {
    try {
      await plusPortfolioService.releaseWorkItems(slug, id, add, remove);
      await Promise.all([mutate(), mutateChanges()]);
    } catch (err) {
      fail("Tâches non rattachées")(err);
    }
  };
  const done = changes.work_items.filter((row) => row.state_group === "completed");
  const pending = changes.work_items.filter((row) => row.state_group !== "completed");

  return (
    <div className="flex h-full flex-col gap-5 overflow-y-auto p-6">
      <PlusPageHeading
        title={release.tag_version ? `${release.name} (${release.tag_version})` : release.name}
        description={notesToText(release.description_html) || "Version sans description."}
        action={
          <div className="flex gap-2">
            <Button size="sm" stretch="auto" variant="secondary" label="Modifier" onClick={() => setEditing(true)} />
            <Button size="sm" stretch="auto" variant="secondary" label="Supprimer" onClick={() => setDeleting(true)} />
          </div>
        }
      />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <PlusCard title="Avancement" className="lg:col-span-2">
          <PlusProgressBar progress={changes.progress} />
          {changes.projects.map((project) => (
            <div key={project.id} className="flex flex-col gap-1">
              <span className="text-body-xs-medium text-primary">
                {project.name} <span className="text-tertiary">({project.identifier})</span>
              </span>
            </div>
          ))}
        </PlusCard>
        <PlusCard title="Propriétés">
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-body-xs-regular">
            <dt className="text-tertiary">État</dt>
            <dd>
              <StatusBadge release={release} />
            </dd>
            <dt className="text-tertiary">Date</dt>
            <dd className="text-primary">{formatDate(release.release_date)}</dd>
            <dt className="text-tertiary">Responsable</dt>
            <dd className="text-primary">{memberName(release.lead_id)}</dd>
            <dt className="text-tertiary">Étiquettes</dt>
            <dd className="flex flex-wrap gap-1">
              {release.label_ids.length === 0 && <span className="text-placeholder">—</span>}
              {(labels ?? [])
                .filter((label) => release.label_ids.includes(label.id))
                .map((label) => (
                  <span
                    key={label.id}
                    className="rounded-full px-2 py-0.5 text-caption-md-medium text-white"
                    style={{ background: label.color }}
                  >
                    {label.name}
                  </span>
                ))}
            </dd>
          </dl>
        </PlusCard>
      </div>
      <PlusCard
        title={`Changements (${changes.work_items.length} tâche(s))`}
        action={
          <Button
            size="sm"
            stretch="auto"
            variant="secondary"
            label="Ajouter des tâches"
            onClick={() => setPicking(true)}
          />
        }
      >
        <span className="text-body-xs-medium text-secondary">Livrés ({done.length})</span>
        <PlusIssueTable
          workspaceSlug={slug}
          rows={done}
          emptyText="Aucune tâche terminée."
          action={(row) => (
            <button
              type="button"
              className="text-caption-md-medium text-tertiary hover:text-danger-primary"
              onClick={() => void link([], [row.id])}
            >
              Retirer
            </button>
          )}
        />
        <span className="text-body-xs-medium text-secondary">Restant à livrer ({pending.length})</span>
        <PlusIssueTable
          workspaceSlug={slug}
          rows={pending}
          emptyText="Tout est livré."
          action={(row) => (
            <button
              type="button"
              className="text-caption-md-medium text-tertiary hover:text-danger-primary"
              onClick={() => void link([], [row.id])}
            >
              Retirer
            </button>
          )}
        />
      </PlusCard>
      <ReleaseNotes slug={slug} releaseId={id} />
      <Discussion slug={slug} releaseId={id} />
      <ExistingIssuesListModal
        workspaceSlug={slug}
        isOpen={picking}
        handleClose={() => setPicking(false)}
        searchParams={{}}
        handleOnSubmit={async (issues) =>
          link(
            issues.map((issue) => issue.id),
            []
          )
        }
      />
      {editing && (
        <ReleaseDialog slug={slug} release={release} onClose={() => setEditing(false)} onSaved={() => void mutate()} />
      )}
      {deleting && (
        <ConfirmDialog
          isOpen
          handleClose={() => setDeleting(false)}
          handleSubmit={async () => {
            try {
              await plusPortfolioService.deleteRelease(slug, id);
              router.push(`/${slug}/releases/`);
            } catch (err) {
              fail("Suppression impossible")(err);
            }
          }}
          isSubmitting={false}
          variant="danger"
          title={`Supprimer la version « ${release.name} » ?`}
          content="Les tâches ne sont pas supprimées."
        />
      )}
    </div>
  );
});
