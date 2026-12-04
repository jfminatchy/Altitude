/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.1 et 4.2 : accueil du wiki (collections, pages récentes, création).
 */

import { useState } from "react";
import { orderBy } from "lodash-es";
import { observer } from "mobx-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AddPageOutline,
  CreateFolderOutline,
  FolderLockOutline,
  FolderOutline,
  PagesOutline,
} from "@makeplane/propel/icons";
import { Button } from "@makeplane/propel/elements/button";
import { setToast } from "@plane/blocks/toast";
import { getPageName, renderFormattedDate } from "@plane/utils";
import { PageHead } from "@/components/core/page-title";
import { EPageStoreType, usePageStore } from "@/hooks/store";
import { useWorkspace } from "@/hooks/store/use-workspace";
import { useAppRouter } from "@/hooks/use-app-router";
import { PlusCollectionDialog } from "./collection-dialog";

export const PlusWikiHome = observer(function PlusWikiHome() {
  const { workspaceSlug } = useParams();
  const slug = workspaceSlug?.toString() ?? "";
  const router = useAppRouter();
  const { currentWorkspace } = useWorkspace();
  const { tree, collections, canCreateInWiki, isTreeLoaded, fetchTree, createWikiPage } = usePageStore(
    EPageStoreType.WORKSPACE
  );
  const [isCreatingCollection, setIsCreatingCollection] = useState(false);

  // orderBy plutôt que toReversed() : la cible TypeScript du front s'arrête avant ES2023.
  const recent = orderBy(tree, [(p) => p.updated_at ?? ""], ["desc"]).slice(0, 8);

  const createPage = async () => {
    try {
      const page = await createWikiPage(slug, {});
      router.push(`/${slug}/wiki/${page.id}`);
    } catch (error) {
      setToast({ type: "error", title: "Création impossible", message: (error as Error).message });
    }
  };

  return (
    <div className="h-full overflow-y-auto">
      <PageHead title={currentWorkspace?.name ? `${currentWorkspace.name} - Wiki` : "Wiki"} />
      <div className="mx-auto flex max-w-4xl flex-col gap-8 px-6 py-8">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex flex-col gap-1">
            <h1 className="text-h4-semibold text-primary">Wiki de l&apos;espace</h1>
            <p className="max-w-xl text-body-sm-regular text-secondary">
              Des pages qui n&apos;appartiennent à aucun projet, rangées en collections et en sous-pages, modifiables à
              plusieurs en temps réel.
            </p>
          </div>
          {canCreateInWiki && (
            <div className="flex gap-2">
              <Button variant="secondary" size="sm" stretch="auto" onClick={() => setIsCreatingCollection(true)}>
                <CreateFolderOutline className="size-4" />
                Nouvelle collection
              </Button>
              <Button variant="primary" size="sm" stretch="auto" onClick={() => void createPage()}>
                <AddPageOutline className="size-4" />
                Nouvelle page
              </Button>
            </div>
          )}
        </header>

        <section className="flex flex-col gap-3">
          <h2 className="text-body-md-semibold text-primary">Collections</h2>
          {collections.length === 0 ? (
            <p className="text-body-sm-regular text-tertiary">
              Aucune collection. Une collection regroupe des pages ; privée, elle n&apos;est visible que de ses membres.
            </p>
          ) : (
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {collections.map((collection) => {
                const count = tree.filter((p) => p.collection_id === collection.id).length;
                return (
                  <li
                    key={collection.id}
                    className="flex flex-col gap-1 rounded-lg border border-subtle bg-layer-1 p-4"
                  >
                    <span className="flex items-center gap-2 text-body-sm-medium text-primary">
                      {collection.access === 1 ? (
                        <FolderLockOutline className="size-4 text-tertiary" />
                      ) : (
                        <FolderOutline className="size-4 text-tertiary" />
                      )}
                      <span className="truncate">{collection.name}</span>
                    </span>
                    <span className="text-caption-sm-regular text-tertiary">
                      {count} page{count > 1 ? "s" : ""} · {collection.access === 1 ? "privée" : "publique"}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section className="flex flex-col gap-3">
          <h2 className="text-body-md-semibold text-primary">Pages récentes</h2>
          {!isTreeLoaded ? (
            <p className="text-body-sm-regular text-tertiary">Chargement…</p>
          ) : recent.length === 0 ? (
            <p className="text-body-sm-regular text-tertiary">
              Le wiki est vide. Créez une première page : elle sera visible de tous les membres de l&apos;espace, sauf
              si vous la rendez privée.
            </p>
          ) : (
            <ul className="flex flex-col divide-y divide-subtle rounded-lg border border-subtle bg-layer-1">
              {recent.map((page) => (
                <li key={page.id}>
                  <Link
                    href={`/${slug}/wiki/${page.id}`}
                    className="flex items-center gap-2 px-4 py-2.5 hover:bg-layer-transparent-hover"
                  >
                    <PagesOutline className="size-4 shrink-0 text-tertiary" />
                    <span className="flex-1 truncate text-body-sm-medium text-primary">{getPageName(page.name)}</span>
                    <span className="shrink-0 text-caption-sm-regular text-tertiary">
                      {renderFormattedDate(page.updated_at)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
      {isCreatingCollection && (
        <PlusCollectionDialog
          workspaceSlug={slug}
          collection={null}
          onClose={() => setIsCreatingCollection(false)}
          onChanged={() => fetchTree(slug)}
        />
      )}
    </div>
  );
});
