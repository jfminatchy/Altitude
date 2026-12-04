/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 10 : page « Initiative » (déclarée dans app/routes/extended.ts).
 */

import { observer } from "mobx-react";
import { PlusPortfolioGuard } from "../guard";
import { PlusInitiativePage } from "../initiatives";

function PlusRoute() {
  return (
    <PlusPortfolioGuard title="Initiative">
      <PlusInitiativePage />
    </PlusPortfolioGuard>
  );
}

export default observer(PlusRoute);
