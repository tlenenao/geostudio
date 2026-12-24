// SPDX-License-Identifier: Apache-2.0
import type { ShareRole, Sharing } from "../api/types";

/** REV-508 : un PUT …/sharing remplace tous les partages — l'échéance d'un partage existant est
 *  renvoyée telle quelle, sinon un partage daté deviendrait permanent à la ré-écriture. */
export function shareGroupsPayload(
  roles: Record<string, ShareRole | undefined>,
  existing: Sharing["groups"] = [],
): Sharing["groups"] {
  const expiries = new Map(existing.map((g) => [g.groupId, g.expiresAt]));
  return Object.entries(roles).flatMap(([groupId, role]) => {
    if (!role) return [];
    const expiresAt = expiries.get(groupId);
    return [expiresAt ? { groupId, role, expiresAt } : { groupId, role }];
  });
}
