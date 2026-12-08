// SPDX-License-Identifier: Apache-2.0
// DEPS (D13b) : après l'enregistrement d'un partage, propose les partages des dépendances que la
// nouvelle audience ne lit pas. Partage strict : rien n'est accordé sans clic. Seuls les correctifs
// `grant` autorisés sont proposés ici ; un retrait de référence reste sur la page d'item. Seuls les
// partages de GROUPE sont pré-cochés : tout élargissement (tenant, anonyme, `broader`) doit être
// coché délibérément (décision 2026-12-08, spec § 10 Q15, à valider par Tanguy).
import { useEffect, useMemo, useRef, useState } from "react";
import { useApplyDependencyFixes, useDependencies } from "../../api/domains/dependencies.hooks";
import { Button } from "../../ui/kit/Button";
import { Checkbox } from "../../ui/kit/Checkbox";
import { LoadingState } from "../../ui/kit/LoadingState";
import { t } from "../../i18n";
import type { DependencyIssue } from "../../api/types";
import { fixLabel, titleIndex } from "./issueText";
import "../../i18n/domains/automation";

/** Pré-coché : partage en lecture à un groupe nommé, sans effet `broader`. */
const checkedByDefault = (i: DependencyIssue) => i.audience?.type === "group" && !i.fix?.broader;

export function ShareSuggestions({ itemId, onDone }: { itemId: string; onDone: () => void }) {
  const q = useDependencies(itemId);
  const apply = useApplyDependencyFixes(itemId);
  // Ne lire le rapport qu'après le refetch provoqué par l'invalidation de useSetSharing : un
  // rapport en cache décrirait l'audience d'avant l'enregistrement.
  const ready = q.isSuccess && !q.isFetching;
  const offers = useMemo(
    () =>
      ready && q.data ? q.data.issues.filter((i) => i.fix?.kind === "grant" && i.fix.allowed) : [],
    [ready, q.data],
  );
  // Cases dont l'utilisateur a inversé l'état par défaut (checkedByDefault).
  const [toggled, setToggled] = useState<Set<string>>(new Set());
  const isChecked = (i: DependencyIssue) => checkedByDefault(i) !== toggled.has(i.id);
  // onDone n'est pas forcément stable : ne l'appeler qu'une fois.
  const done = useRef(false);
  const finish = () => {
    if (done.current) return;
    done.current = true;
    onDone();
  };
  useEffect(() => {
    if (q.isError || (ready && offers.length === 0)) finish();
  });
  if (!ready || offers.length === 0) return <LoadingState label={t("deps.loading")} />;
  const titles = titleIndex(q.data);
  const chosen = offers.filter(isChecked);

  async function submit() {
    try {
      await apply.mutateAsync(chosen.map((i) => i.fix!.id));
      finish();
    } catch {
      /* surfaced via apply.isError */
    }
  }

  return (
    <section aria-labelledby="deps-suggest-title" className="flex flex-col gap-3">
      <h3 id="deps-suggest-title" className="text-sm font-semibold text-ink">
        {t("deps.suggestTitle")}
      </h3>
      <p className="text-xs text-ink-2">{t("deps.suggestIntro")}</p>
      <ul className="flex flex-col gap-2">
        {offers.map((i) => (
          <li key={i.id} className="flex items-start gap-2 text-sm">
            <Checkbox
              id={`sugg-${i.id}`}
              checked={isChecked(i)}
              onCheckedChange={() =>
                setToggled((prev) => {
                  const next = new Set(prev);
                  if (next.has(i.id)) next.delete(i.id);
                  else next.add(i.id);
                  return next;
                })
              }
            />
            <label htmlFor={`sugg-${i.id}`}>
              {fixLabel(i, titles)}
              {i.fix?.broader && (
                <strong className="block text-warn">{t("deps.broaderWarning")}</strong>
              )}
            </label>
          </li>
        ))}
      </ul>
      {apply.isError && (
        <p role="alert" className="text-sm text-danger">
          {t("deps.applyFailed")}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="outline" size="sm" onClick={finish}>
          {t("deps.suggestSkip")}
        </Button>
        <Button
          type="button"
          size="sm"
          disabled={chosen.length === 0 || apply.isPending}
          onClick={() => void submit()}
        >
          {t("deps.suggestApply", { n: chosen.length })}
        </Button>
      </div>
    </section>
  );
}
