import { execFileSync } from "node:child_process";

export function psql(sql: string): string {
  return execFileSync(
    "docker",
    [
      "exec",
      process.env.AUDIT_POSTGIS_CONTAINER ?? "geostudio-postgis-1",
      "psql",
      "-U",
      "gis",
      "-d",
      "gis",
      "-At",
      "-v",
      "ON_ERROR_STOP=1",
      "-c",
      sql,
    ],
    { stdio: ["ignore", "pipe", "ignore"] },
  ).toString();
}

// SEC-07 : le limiteur compte par utilisateur, or tous les parcours partagent les mêmes personas.
// Remet à zéro un groupe de budget pour qu'un parcours ne paie pas les requêtes d'un autre.
export function resetBudget(group: "collections_empty" | "sql" | "harvest"): void {
  psql(`DELETE FROM rate_limit_counters WHERE grp='${group}'`);
}

export { spaGo } from "../_fixtures/env";

export function seedNotifications(readerId: string, itemId: string, appId: string, tag: string) {
  psql(`DELETE FROM notifications WHERE recipient_user_id='${readerId}'`);
  psql(
    `INSERT INTO notifications (id, tenant_id, recipient_user_id, kind, status, item_id, item_resource_type, item_title, error_message, created_at) VALUES ` +
      `(md5('${tag}ok'),'default','${readerId}','ingestion','success','${itemId}','dataset','${tag}-notif-ok',NULL,now()),` +
      `(md5('${tag}ko'),'default','${readerId}','report','failure','${appId}','app','${tag}-notif-ko','boom <b>html</b>',now() - interval '1 minute')`,
  );
  return { okId: `md5('${tag}ok')`, koId: `md5('${tag}ko')` };
}
