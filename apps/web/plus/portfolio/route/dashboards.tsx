/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 10 : page « Tableaux de bord » (déclarée dans app/routes/extended.ts).
 */

import { observer } from "mobx-react";
import { PlusPortfolioGuard } from "../guard";
import { PlusDashboardsPage } from "../dashboards";

function PlusRoute() {
  return (
    <PlusPortfolioGuard title="Tableaux de bord">
      <PlusDashboardsPage />
    </PlusPortfolioGuard>
  );
}

export default observer(PlusRoute);
