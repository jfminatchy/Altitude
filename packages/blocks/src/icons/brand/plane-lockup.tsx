/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import * as React from "react";
// plane-plus : le logo complet d'Altitude remplace celui de Plane partout où PlaneLockup est affiché.
import { AltitudeLockup } from "../../plus/altitude-brand";

export type PlaneLockupProps = React.ComponentPropsWithoutRef<"svg">;

export function PlaneLockup(props: PlaneLockupProps) {
  return <AltitudeLockup {...props} />;
}
