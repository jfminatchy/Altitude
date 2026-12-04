/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 10 : page « Version » (déclarée dans app/routes/extended.ts).
 */

import { observer } from "mobx-react";
import { PlusPortfolioGuard } from "../guard";
import { PlusReleasePage } from "../releases";

function PlusRoute() {
  return (
    <PlusPortfolioGuard title="Version">
      <PlusReleasePage />
    </PlusPortfolioGuard>
  );
}

export default observer(PlusRoute);
