/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import type { EAuthModes } from "@plane/constants";

interface TermsAndConditionsProps {
  authType?: EAuthModes;
}

// plane-plus : une instance auto-hébergée n'a pas les conditions ni la politique de confidentialité de plane.so.
export function TermsAndConditions(_props: TermsAndConditionsProps) {
  return null;
}
