// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import {
  useCreateSecret,
  useDeleteSecret,
  useListSecrets,
  useUpdateSecret,
} from "../../api/domains/secrets.hooks";
import type { SecretPayload, SecretSummary } from "../../api/types";
import { t } from "../../i18n";
import { ConfirmDialog } from "../../ui/kit/ConfirmDialog";
import { usePanelTrigger } from "../../ui/kit/usePanelTrigger";
import "../../i18n/domains/secrets";
import { NativeSelect } from "../../ui/kit/NativeSelect";
import { SecretCreateForm } from "./SecretCreateForm";

// Filtre d'affichage : ne montre jamais le payload déchiffré (le cœur ne le
// retourne de toute façon jamais, ConnectorSecretOut = {id,name,kind,
// createdAt,updatedAt}) — même discipline documentée par
// core/app/secrets/routes.py. GAP-43.
export function SecretParamSelect({
  value,
  onChange,
  ariaLabel,
  kindFilter,
  disabled,
}: {
  value: string;
  onChange: (name: string) => void;
  ariaLabel: string;
  kindFilter?: SecretPayload["kind"];
  // Revue finale Vague C (point 2, D55) : PipelineNodeInspector propage
  // `readOnly` jusqu'ici. Désactive aussi la création/suppression de secret
  // depuis cet inspecteur (pas seulement la sélection de valeur) — une
  // mutation globale de secret déclenchée depuis un pipeline en lecture
  // seule serait tout aussi surprenante que muter le nœud lui-même.
  disabled?: boolean;
}) {
  const secretsQuery = useListSecrets();
  const createSecret = useCreateSecret();
  const updateSecret = useUpdateSecret();
  const deleteSecret = useDeleteSecret();
  const [creating, setCreating] = useState(false);
  // REV-297 : secret en cours de remplacement (PUT) — son formulaire remplace celui de création.
  const [editing, setEditing] = useState<SecretSummary | null>(null);
  const editPanel = usePanelTrigger(editing !== null);
  const createPanel = usePanelTrigger(creating);
  const [pendingDeleteId, setPendingDeleteId] = useState<string | null>(null);
  const options = (secretsQuery.data ?? []).filter((s) => !kindFilter || s.kind === kindFilter);

  return (
    <div className="flex flex-col gap-1">
      <NativeSelect
        aria-label={ariaLabel}
        className="w-auto"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        disabled={disabled}
      >
        <option value="">{t("secretParamSelect.choose")}</option>
        {options.map((s) => (
          <option key={s.id} value={s.name}>
            {s.name}
          </option>
        ))}
      </NativeSelect>
      {!disabled && (
        <>
          <ul className="flex flex-col gap-1">
            {options.map((s) => (
              <li key={s.id} className="flex items-center justify-between gap-2 text-xs text-ink-2">
                <span>{s.name}</span>
                <span className="flex gap-2">
                  <button
                    type="button"
                    className="text-accent hover:underline"
                    {...(editing?.id === s.id ? editPanel.triggerProps : {})}
                    onClick={() => {
                      setCreating(false);
                      setEditing(s);
                    }}
                  >
                    {t("secretParamSelect.editButton", { name: s.name })}
                  </button>
                  <button
                    type="button"
                    className="text-danger hover:underline"
                    onClick={() => setPendingDeleteId(s.id)}
                  >
                    {t("secretParamSelect.deleteButton", { name: s.name })}
                  </button>
                </span>
              </li>
            ))}
          </ul>
          <button
            type="button"
            className="w-fit text-xs text-accent hover:underline"
            {...createPanel.triggerProps}
            onClick={() => {
              setEditing(null);
              setCreating(true);
            }}
          >
            {t("secretParamSelect.createSecretButton")}
          </button>
        </>
      )}
      {creating && (
        <div {...createPanel.panelProps}>
          <SecretCreateForm
            kindFilter={kindFilter}
            onCreated={(name) => {
              onChange(name);
              setCreating(false);
            }}
            onCancel={() => setCreating(false)}
            createSecret={(input) => createSecret.mutateAsync(input)}
          />
        </div>
      )}
      {editing && (
        <div {...editPanel.panelProps}>
          <SecretCreateForm
            key={editing.id}
            editing={editing}
            kindFilter={editing.kind as SecretPayload["kind"]}
            onCreated={() => setEditing(null)}
            onCancel={() => setEditing(null)}
            createSecret={(input) =>
              updateSecret.mutateAsync({ id: editing.id, payload: input.payload })
            }
          />
        </div>
      )}
      <ConfirmDialog
        open={pendingDeleteId !== null}
        title={t("secretParamSelect.deleteConfirmTitle")}
        message={t("secretParamSelect.deleteConfirmMessage")}
        confirmLabel={t("secretParamSelect.deleteConfirmButton")}
        pending={deleteSecret.isPending}
        onCancel={() => setPendingDeleteId(null)}
        onConfirm={() => {
          if (!pendingDeleteId) return;
          deleteSecret.mutate(pendingDeleteId, {
            onSuccess: () => setPendingDeleteId(null),
          });
        }}
      />
    </div>
  );
}
