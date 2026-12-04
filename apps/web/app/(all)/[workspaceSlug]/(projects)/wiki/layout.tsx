/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 6 : route du wiki de l'espace (déclarée dans app/routes/extended.ts).
 */

import { Outlet } from "react-router";
import { PlusWikiLayout } from "@/plus/wiki/layout";
// plane-plus : enregistre la consultation de la page du wiki ouverte (lot 8)
import { PlusPageViewTracker } from "@/plus/pagesearch/view-tracker";

export default function WikiLayout() {
  return (
    <PlusWikiLayout>
      <PlusPageViewTracker />
      <Outlet />
    </PlusWikiLayout>
  );
}
