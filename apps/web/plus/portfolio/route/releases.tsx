/**
 * SPDX-License-Identifier: AGPL-3.0-only
 * plane-plus — lot 10 : page « Versions » (déclarée dans app/routes/extended.ts).
 */

import { observer } from "mobx-react";
import { PlusPortfolioGuard } from "../guard";
import { PlusReleasesPage } from "../releases";

function PlusRoute() {
  return (
    <PlusPortfolioGuard title="Versions">
      <PlusReleasesPage />
    </PlusPortfolioGuard>
  );
}

export default observer(PlusRoute);
