// SPDX-License-Identifier: Apache-2.0
// F05 (V11) : visite guidée du premier usage — quatre étapes sur les espaces de l'app,
// la dernière mène à la galerie de gabarits (/create) quand l'utilisateur peut s'en servir.
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { t, type MessageKey } from "../../i18n";
import { Button } from "../../ui/kit/Button";
import { Dialog } from "../../ui/kit/Dialog";
import "../../i18n/domains/misc";

const STEPS: [MessageKey, MessageKey][] = [
  ["tour.welcomeTitle", "tour.welcomeBody"],
  ["tour.createTitle", "tour.createBody"],
  ["tour.dataTitle", "tour.dataBody"],
  ["tour.searchTitle", "tour.searchBody"],
];

export function FirstUseTour({
  open,
  onOpenChange,
  canBrowseTemplates,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  canBrowseTemplates: boolean;
}) {
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const last = step === STEPS.length - 1;
  const [title, body] = STEPS[step]!;

  function close() {
    onOpenChange(false);
    setStep(0);
  }

  return (
    <Dialog open={open} onOpenChange={(o) => (o ? onOpenChange(true) : close())} title={t(title)}>
      <p className="text-sm text-ink-2">{t(body)}</p>
      <p className="mt-2 text-xs text-ink-3">
        {t("tour.progress", { n: step + 1, total: STEPS.length })}
      </p>
      <div className="mt-4 flex flex-wrap justify-end gap-2">
        {step > 0 && (
          <Button variant="ghost" onClick={() => setStep(step - 1)}>
            {t("tour.previous")}
          </Button>
        )}
        {!last && <Button onClick={() => setStep(step + 1)}>{t("tour.next")}</Button>}
        {last && canBrowseTemplates && (
          <Button
            onClick={() => {
              close();
              void navigate("/create");
            }}
          >
            {t("tour.browseTemplates")}
          </Button>
        )}
        {last && (
          <Button variant={canBrowseTemplates ? "outline" : "default"} onClick={close}>
            {t("tour.finish")}
          </Button>
        )}
      </div>
    </Dialog>
  );
}
