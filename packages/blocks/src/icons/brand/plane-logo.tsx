/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import * as React from "react";
// plane-plus : l'icône d'Altitude remplace celle de Plane partout où PlaneLogo est affiché.
import { AltitudeIcon } from "../../plus/altitude-brand";

export type PlaneLogoProps = React.ComponentPropsWithoutRef<"svg">;

export function PlaneLogo(props: PlaneLogoProps) {
  return <AltitudeIcon {...props} />;
}
