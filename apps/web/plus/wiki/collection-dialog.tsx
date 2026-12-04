/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.2 : créer une collection du wiki, ou la gérer (nom, membres, suppression).
 */

import { useState } from "react";
import { observer } from "mobx-react";
import useSWR from "swr";
import { ConfirmDialog } from "@plane/blocks/dialog";
import { setToast } from "@plane/blocks/toast";
import { useMember } from "@/hooks/store/use-member";
import { PlusMemberPicker, ACCESS_OPTIONS } from "./member-picker";
import type { TPlusAccessLevel, TPlusCollection } from "./service";
import { plusWikiService } from "./service";

type Props = {
  workspaceSlug: string;
  /** null : création d'une nouvelle collection. */
  collection: TPlusCollection | null;
  onClose: () => void;
  onChanged: () => Promise<void> | void;
};

const inputClass =
  "w-full rounded-md border border-subtle bg-layer-1 px-2 py-1.5 text-body-sm-regular text-primary outline-none focus:border-accent-strong";

export const PlusCollectionDialog = observer(function PlusCollectionDialog(props: Props) {
  const { workspaceSlug, collection, onClose, onChanged } = props;
  const isCreation = collection === null;
  const [name, setName] = useState(collection?.name ?? "");
  const [access, setAccess] = useState<0 | 1>(collection?.access ?? 0);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [archivePages, setArchivePages] = useState(true);
  const {
    workspace: { getWorkspaceMemberDetails },
  } = useMember();

  const { data: members, mutate: refreshMembers } = useSWR(
    collection ? `PLUS_WIKI_COLLECTION_MEMBERS_${collection.id}` : null,
    () => plusWikiService.collectionMembers(workspaceSlug, collection?.id ?? "")
  );

  const fail = (error: unknown) =>
    setToast({ type: "error", title: "Action impossible", message: (error as Error).message });

  const submit = async () => {
    if (!name.trim()) {
      setToast({ type: "error", title: "Nom obligatoire", message: "Donnez un nom à la collection." });
      return;
    }
    setIsSubmitting(true);
    try {
      if (isCreation) {
        await plusWikiService.createCollection(workspaceSlug, { name: name.trim(), access });
        setToast({ type: "success", title: "Collection créée" });
      } else if (name.trim() !== collection.name) {
        await plusWikiService.updateCollection(workspaceSlug, collection.id, { name: name.trim() });
        setToast({ type: "success", title: "Collection renommée" });
      }
      await onChanged();
      onClose();
    } catch (error) {
      fail(error);
    } finally {
      setIsSubmitting(false);
    }
  };

  const addMember = async (userId: string, level: TPlusAccessLevel) => {
    if (!collection) return;
    try {
      await plusWikiService.addCollectionMember(workspaceSlug, collection.id, userId, level);
      await refreshMembers();
      await onChanged();
    } catch (error) {
      fail(error);
    }
  };

  const removeCollection = async () => {
    if (!collection) return;
    setIsSubmitting(true);
    try {
      await plusWikiService.deleteCollection(workspaceSlug, collection.id, archivePages);
      setToast({ type: "success", title: "Collection supprimée" });
      await onChanged();
      onClose();
    } catch (error) {
      fail(error);
    } finally {
      setIsSubmitting(false);
    }
  };

  if (confirmDelete && collection) {
    return (
      <ConfirmDialog
        isOpen
        handleClose={() => setConfirmDelete(false)}
        handleSubmit={removeCollection}
        isSubmitting={isSubmitting}
        variant="danger"
        title={`Supprimer la collection « ${collection.name} » ?`}
        content={
          <span className="flex flex-col gap-3">
            <span>Les pages ne sont jamais supprimées avec la collection.</span>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={archivePages} onChange={(e) => setArchivePages(e.target.checked)} />
              <span>Archiver ses pages (sinon elles passent dans « Pages non classées »)</span>
            </label>
          </span>
        }
        primaryButtonText={{ default: "Supprimer", loading: "Suppression…" }}
        secondaryButtonText="Annuler"
      />
    );
  }

  return (
    <ConfirmDialog
      isOpen
      handleClose={onClose}
      handleSubmit={submit}
      isSubmitting={isSubmitting}
      variant="primary"
      hideIcon
      title={isCreation ? "Nouvelle collection" : `Collection « ${collection.name} »`}
      content={
        <span className="flex flex-col gap-4">
          <label className="flex flex-col gap-1">
            <span className="text-body-xs-medium text-secondary">Nom</span>
            <input
              className={inputClass}
              value={name}
              maxLength={255}
              placeholder="Ex. : Procédures, Produit, Direction"
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          {isCreation ? (
            <fieldset className="flex flex-col gap-1">
              <legend className="text-body-xs-medium text-secondary">Visibilité (fixée à la création)</legend>
              <label className="flex items-center gap-2">
                <input type="radio" checked={access === 0} onChange={() => setAccess(0)} />
                <span>Publique : tous les membres de l&apos;espace voient ses pages publiques</span>
              </label>
              <label className="flex items-center gap-2">
                <input type="radio" checked={access === 1} onChange={() => setAccess(1)} />
                <span>Privée : seuls vous et les membres de la collection la voient</span>
              </label>
            </fieldset>
          ) : (
            <span className="flex flex-col gap-2">
              <span className="text-body-xs-medium text-secondary">
                Membres {collection.access === 1 ? "(collection privée)" : "(collection publique)"}
              </span>
              <ul className="flex flex-col gap-1">
                {(members ?? []).map((m) => (
                  <li key={m.id} className="flex items-center gap-2">
                    <span className="flex-1 truncate">
                      {getWorkspaceMemberDetails(m.member)?.member?.display_name ?? "Membre"}
                    </span>
                    <select
                      className="rounded-md border border-subtle bg-layer-1 px-1 py-1 text-body-xs-regular"
                      value={m.access}
                      aria-label="Niveau d'accès"
                      onChange={async (e) => {
                        try {
                          await plusWikiService.updateCollectionMember(
                            workspaceSlug,
                            collection.id,
                            m.id,
                            Number(e.target.value) as TPlusAccessLevel
                          );
                          await refreshMembers();
                        } catch (error) {
                          fail(error);
                        }
                      }}
                    >
                      {ACCESS_OPTIONS.map((o) => (
                        <option key={o.value} value={o.value}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      className="text-body-xs-medium text-danger-primary hover:underline"
                      onClick={async () => {
                        try {
                          await plusWikiService.removeCollectionMember(workspaceSlug, collection.id, m.id);
                          await refreshMembers();
                        } catch (error) {
                          fail(error);
                        }
                      }}
                    >
                      Retirer
                    </button>
                  </li>
                ))}
              </ul>
              <PlusMemberPicker
                excludedUserIds={[collection.owned_by_id, ...(members ?? []).map((m) => m.member)]}
                onAdd={addMember}
                addLabel="Ajouter"
              />
              <button
                type="button"
                className="self-start text-body-xs-medium text-danger-primary hover:underline"
                onClick={() => setConfirmDelete(true)}
              >
                Supprimer la collection…
              </button>
            </span>
          )}
        </span>
      }
      primaryButtonText={{
        default: isCreation ? "Créer" : "Enregistrer",
        loading: isCreation ? "Création…" : "Enregistrement…",
      }}
      secondaryButtonText="Fermer"
    />
  );
});
