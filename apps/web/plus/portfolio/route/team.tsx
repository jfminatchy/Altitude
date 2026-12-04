/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 10 : page « Équipe » (déclarée dans app/routes/extended.ts).
 */

import { observer } from "mobx-react";
import { PlusPortfolioGuard } from "../guard";
import { PlusTeamPage } from "../teams";

function PlusRoute() {
  return (
    <PlusPortfolioGuard title="Équipe">
      <PlusTeamPage />
    </PlusPortfolioGuard>
  );
}

export default observer(PlusRoute);
