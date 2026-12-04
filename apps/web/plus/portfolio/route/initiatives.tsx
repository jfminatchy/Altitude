/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 10 : page « Initiatives » (déclarée dans app/routes/extended.ts).
 */

import { observer } from "mobx-react";
import { PlusPortfolioGuard } from "../guard";
import { PlusInitiativesPage } from "../initiatives";

function PlusRoute() {
  return (
    <PlusPortfolioGuard title="Initiatives">
      <PlusInitiativesPage />
    </PlusPortfolioGuard>
  );
}

export default observer(PlusRoute);
