/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 6 : route du wiki de l'espace (déclarée dans app/routes/extended.ts).
 */

import { Outlet } from "react-router";
import { PlusWikiLayout } from "@/plus/wiki/layout";

export default function WikiLayout() {
  return (
    <PlusWikiLayout>
      <Outlet />
    </PlusWikiLayout>
  );
}
