/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 10 : page « Tableau de bord » (déclarée dans app/routes/extended.ts).
 */

import { observer } from "mobx-react";
import { PlusPortfolioGuard } from "../guard";
import { PlusDashboardPage } from "../dashboards";

function PlusRoute() {
  return (
    <PlusPortfolioGuard title="Tableau de bord">
      <PlusDashboardPage />
    </PlusPortfolioGuard>
  );
}

export default observer(PlusRoute);
