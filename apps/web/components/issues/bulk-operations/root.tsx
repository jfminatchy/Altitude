/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
// hooks
import type { TSelectionHelper } from "@/hooks/use-multiple-select";
// plane-plus : barre de modification en masse à la place du bandeau de remplacement de Plane (lot 5, voir PATCHES.md)
import { PlusBulkOperationsBar } from "@/plus/bulk/bulk-operations-bar";

type Props = {
  className?: string;
  selectionHelpers: TSelectionHelper;
};

export const IssueBulkOperationsRoot = observer(function IssueBulkOperationsRoot(props: Props) {
  return <PlusBulkOperationsBar {...props} />;
});
