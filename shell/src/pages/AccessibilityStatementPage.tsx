// SPDX-License-Identifier: Apache-2.0
import { t } from "../i18n";
import { useDocumentMeta } from "../shell/useDocumentMeta";
import { DECLARATION, rgaaStatus } from "./accessibility/declaration";
import "../i18n/domains/misc";

const DEFENSEUR_URL = "https://formulaire.defenseurdesdroits.fr/";

export function AccessibilityStatementPage() {
  useDocumentMeta({
    title: t("a11yStatement.title"),
    description: t("a11yStatement.description"),
    canonicalUrl: `${window.location.origin}/accessibilite`,
  });
  const d = DECLARATION;
  const status = rgaaStatus(d.conformityRate);
  const list = (items: string[], empty: string) =>
    items.length ? (
      <ul className="list-disc pl-6">
        {items.map((i) => (
          <li key={i}>{i}</li>
        ))}
      </ul>
    ) : (
      <p>{empty}</p>
    );
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-4 p-6 text-ink">
      <h1 className="text-2xl font-semibold">{t("a11yStatement.title")}</h1>
      <p>{t("a11yStatement.scope", { referential: d.referential })}</p>

      <h2 className="text-lg font-semibold">{t("a11yStatement.statusHeading")}</h2>
      <p>{t("a11yStatement.statusText", { status: t(`a11yStatus.${status}`) })}</p>

      <h2 className="text-lg font-semibold">{t("a11yStatement.resultsHeading")}</h2>
      <p>
        {d.conformityRate === null
          ? t("a11yStatement.noAudit")
          : t("a11yStatement.rate", {
              rate: d.conformityRate,
              date: d.auditDate ?? "",
              auditor: d.auditor ?? "",
            })}
      </p>

      <h2 className="text-lg font-semibold">{t("a11yStatement.inaccessibleHeading")}</h2>
      <h3 className="font-semibold">{t("a11yStatement.nonConformitiesHeading")}</h3>
      {list(d.nonConformities, t("a11yStatement.pendingAudit"))}
      <h3 className="font-semibold">{t("a11yStatement.derogationsHeading")}</h3>
      {list(d.derogations, t("a11yStatement.none"))}

      <h2 className="text-lg font-semibold">{t("a11yStatement.establishedHeading")}</h2>
      <p>{t("a11yStatement.environmentIntro")}</p>
      {list(
        // Identifiants connus traduits ; toute autre entrée (lecteur d'écran, navigateur, OS
        // consignés par l'auditeur) est restituée telle quelle.
        d.environment.map((k) =>
          k === "Automated"
            ? t("a11yStatement.envAutomated")
            : k === "NoManual"
              ? t("a11yStatement.envNoManual")
              : k,
        ),
        t("a11yStatement.none"),
      )}
      <p>{t("a11yStatement.toolsIntro")}</p>
      {list(d.tools, t("a11yStatement.none"))}
      <p>{t("a11yStatement.sampleIntro")}</p>
      {list(d.sample, t("a11yStatement.none"))}

      <h2 className="text-lg font-semibold">{t("a11yStatement.contactHeading")}</h2>
      <p>
        {t("a11yStatement.contactText")}{" "}
        {d.contactUrl ? (
          <a className="underline" href={d.contactUrl}>
            {t("a11yStatement.contactLink")}
          </a>
        ) : (
          t("a11yStatement.contactPlaceholder")
        )}
      </p>
      <p>{t("a11yStatement.operatorNote")}</p>

      <h2 className="text-lg font-semibold">{t("a11yStatement.recourseHeading")}</h2>
      <p>{t("a11yStatement.recourseText")}</p>
      <ul className="list-disc pl-6">
        <li>
          <a className="underline" href={DEFENSEUR_URL}>
            {t("a11yStatement.recourseForm")}
          </a>
        </li>
        <li>{t("a11yStatement.recourseDelegate")}</li>
        <li>{t("a11yStatement.recourseMail")}</li>
      </ul>
    </main>
  );
}
