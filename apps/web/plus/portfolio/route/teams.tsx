/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 10 : page « Équipes » (déclarée dans app/routes/extended.ts).
 */

import { observer } from "mobx-react";
import { PlusPortfolioGuard } from "../guard";
import { PlusTeamsPage } from "../teams";

function PlusRoute() {
  return (
    <PlusPortfolioGuard title="Équipes">
      <PlusTeamsPage />
    </PlusPortfolioGuard>
  );
}

export default observer(PlusRoute);
