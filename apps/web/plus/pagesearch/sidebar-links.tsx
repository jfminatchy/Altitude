/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — 4.7 et 4.12 : champ de recherche et lien « Statistiques et exports » en haut de
 * l'arborescence du wiki (plus/wiki/sidebar.tsx).
 */

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnalyticsOutline, SearchOutline } from "@makeplane/propel/icons";
import { cn } from "@plane/utils";
import { useAppRouter } from "@/hooks/use-app-router";

export function PlusWikiSidebarLinks(props: { workspaceSlug: string }) {
  const { workspaceSlug } = props;
  const router = useAppRouter();
  const pathname = usePathname();
  const [query, setQuery] = useState("");
  const insightsHref = `/${workspaceSlug}/wiki/insights`;

  return (
    <div className="flex flex-col gap-1">
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          router.push(`/${workspaceSlug}/wiki/search?q=${encodeURIComponent(query.trim())}`);
        }}
        className="flex items-center gap-1.5 rounded-md border border-subtle bg-layer-1 px-2 py-1 focus-within:border-accent-strong"
      >
        <SearchOutline className="size-3.5 shrink-0 text-tertiary" />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Rechercher dans les pages"
          aria-label="Rechercher dans les pages"
          className="w-full bg-transparent text-body-xs-regular text-primary outline-none placeholder:text-placeholder"
        />
      </form>
      <Link
        href={insightsHref}
        className={cn(
          "flex items-center gap-1.5 rounded-md px-1 py-1 text-body-xs-medium text-secondary hover:bg-layer-transparent-hover",
          { "bg-layer-transparent-active text-primary": pathname?.endsWith("/wiki/insights") }
        )}
      >
        <AnalyticsOutline className="size-3.5 text-tertiary" />
        Statistiques et exports
      </Link>
    </div>
  );
}
