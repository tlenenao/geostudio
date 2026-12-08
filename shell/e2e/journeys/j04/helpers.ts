import { execFileSync } from "node:child_process";
import type { Page } from "@playwright/test";

export function psql(sql: string): string {
  return execFileSync(
    "docker",
    [
      "exec",
      "geostudio-postgis-1",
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

import { loginOidc, spaGo, type PersonaName } from "../_fixtures/env";

export async function openBuilder(page: Page, id: string, persona: PersonaName = "creator") {
  await loginOidc(page, persona);
  await spaGo(page, `/apps/${id}/edit`);
}

export async function openRuntime(page: Page, path: string, persona: PersonaName = "creator") {
  await loginOidc(page, persona);
  await spaGo(page, path);
}

export const widgetBtn = (page: Page) =>
  page.getByRole("button", {
    name: /^Sélectionner (Texte|Table|Bouton|Filtre|Formulaire|Carte|Section riche)/,
  });

import { test as baseTest } from "@playwright/test";
// Tests qui révèlent un bug : `test.fixme` par défaut ; J04_VERIFY=1 les exécute pour rejouer la preuve.
export const fixme: typeof baseTest.fixme = (
  process.env.AUDIT_VERIFY || process.env.J04_VERIFY ? baseTest : baseTest.fixme
) as never;
