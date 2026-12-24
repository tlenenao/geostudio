// SPDX-License-Identifier: Apache-2.0
// Mécanique de conversation générique du copilote (GAP-17) — extrait de
// CopilotPanel.tsx (SP-20), neutre vis-à-vis du type de contexte
// (AppConfig, SQL brut, état de requête visuelle...). Chaque appelant
// fournit son propre contextPayload/clientTools/onClientOps.
import { useContext, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { QueryClientContext } from "@tanstack/react-query";
import { ApiError } from "../../api/ApiError";
import { useMe } from "../../api/hooks";
import { useItemClient } from "../../api/ItemClientProvider";
import type {
  AppConfig,
  CopilotClientOp,
  CopilotMessage,
  CopilotSurface,
  CopilotToolSchema,
} from "../../api/types";
import { t, type MessageKey } from "../../i18n";
import { Button } from "../../ui/kit/Button";
import { useMcpToken } from "./useMcpToken";
import "../../i18n/domains/automation";
import { qk } from "../../api/queryKeys";
import { Textarea } from "../../ui/kit/Textarea";
import { AppRenderer } from "../AppRenderer";
import { EphemeralSurfaceContext } from "../extensions/ephemeralSurface";
import { useRegisterExtensions } from "../extensions/useRegisterExtensions";
import "../../i18n/domains/misc";
import {
  ephemeralUiDocument,
  ephemeralUiMounts,
  ephemeralUiSaveAs,
  type EphemeralMount,
  type EphemeralSave,
} from "./ephemeralUi";

// Bornes du cœur (core/app/copilot/routes.py : MAX_MESSAGE_CHARS,
// MAX_HISTORY_MESSAGES, MAX_HISTORY_MESSAGE_CHARS) — au-delà, 422 (P07.04).
export const MAX_MESSAGE_CHARS = 4_000;
export const MAX_HISTORY_MESSAGES = 40;
const MAX_HISTORY_MESSAGE_CHARS = 8_000;

/** ADR 0043 § 2 : opération réservée émise par le cœur seul (document `compose_ui` validé).
 * Jamais remise à `onClientOps` : ce n'est pas une édition de la surface. */
export const RENDER_EPHEMERAL_UI_OP = "renderEphemeralUi";
/** ADR 0043 § 4 : réponse du cœur à un montage d'extension confirmé (jeton vérifié). */
export const MOUNT_EXTENSION_OP = "mountExtension";

type Ephemeral = {
  doc: AppConfig;
  replyIndex: number;
  uiSha256: string;
  mounts: EphemeralMount[];
  confirmed: ReadonlySet<string>;
  saveAs: EphemeralSave | null;
};

/** Carte éphémère : extensions du tenant enregistrées (lecteur compris), puis rendu `preview`
 * sous la surface éphémère (sandbox imposée, montage soumis à `gate`). */
function EphemeralCard({ doc, gate }: { doc: AppConfig; gate: (type: string) => ReactNode }) {
  const ready = useRegisterExtensions();
  if (!ready) return null;
  return (
    <EphemeralSurfaceContext.Provider value={{ gate }}>
      <AppRenderer config={doc} mode="preview" />
    </EphemeralSurfaceContext.Provider>
  );
}

/** Écriture proposée : le jeton lie la confirmation à ces arguments exacts (AUD-102). */
export type PendingWrite = {
  name: string;
  arguments: Record<string, unknown>;
  confirmToken: string;
};

/** Résumé lisible des arguments proposés (titre, type, collection, taille de config). */
export function summarizeWrite(write: PendingWrite): { label: string; value: string }[] {
  const a = write.arguments;
  const rows: { label: string; value: string }[] = [];
  if (typeof a.kind === "string")
    rows.push({ label: t("copilot.confirmWriteKind"), value: a.kind });
  if (typeof a.title === "string")
    rows.push({ label: t("copilot.confirmWriteTitle"), value: a.title });
  if (typeof a.collectionId === "string")
    rows.push({ label: t("copilot.confirmWriteCollection"), value: a.collectionId });
  if (typeof a.template === "string")
    rows.push({ label: t("copilot.confirmWriteTemplate"), value: a.template });
  if (a.config !== undefined)
    rows.push({
      label: t("copilot.confirmWriteConfig"),
      value: t("copilot.confirmWriteConfigSize", { count: JSON.stringify(a.config).length }),
    });
  return rows;
}

/** Fenêtre glissante de l'historique envoyé au cœur. */
export function boundHistory(history: CopilotMessage[]): CopilotMessage[] {
  return history
    .slice(-MAX_HISTORY_MESSAGES)
    .map((m) => ({ ...m, content: m.content.slice(0, MAX_HISTORY_MESSAGE_CHARS) }));
}

// Libellé lisible de l'étape annoncée (aussi lue par les lecteurs d'écran), jamais le nom
// technique de l'outil MCP. Outils de lecture de core/app/copilot/tools_allowlist.py ; les
// outils d'écriture ne sont jamais annoncés en étape (confirmation par clic).
const TOOL_LABEL_KEYS: Record<string, MessageKey> = {
  search_catalog: "copilot.toolSearchCatalog",
  list_items: "copilot.toolListItems",
  explain_dataset: "copilot.toolExplainDataset",
  run_analytics_query: "copilot.toolRunAnalyticsQuery",
  generate_sql_query: "copilot.toolGenerateSqlQuery",
  generate_visual_query: "copilot.toolGenerateVisualQuery",
  generate_cel_expression: "copilot.toolGenerateCelExpression",
};

function toolLabelKey(tool: string): MessageKey {
  return Object.hasOwn(TOOL_LABEL_KEYS, tool) ? TOOL_LABEL_KEYS[tool] : "copilot.toolGeneric";
}

// Effets du manifeste v2 (ADR 0042 § 2) ; un effet inconnu reste affiché tel quel, jamais tu.
const EFFECT_LABEL_KEYS: Record<string, MessageKey> = {
  writeFeatures: "copilot.effectWriteFeatures",
  runJob: "copilot.effectRunJob",
  createItem: "copilot.effectCreateItem",
  openUrl: "copilot.effectOpenUrl",
};

const effectLabel = (e: string) =>
  Object.hasOwn(EFFECT_LABEL_KEYS, e) ? t(EFFECT_LABEL_KEYS[e]) : e;

// SEC-22 : hôte auquel partent les messages. Monté seulement sous un QueryClientProvider
// (useQuery lèverait sans lui, cf. REV-287(a)).
function ProviderNotice() {
  const host = useMe().data?.copilotProviderHost;
  return host ? <p className="text-xs text-ink-2">{t("copilot.dataNotice", { host })}</p> : null;
}

export function CopilotChat({
  itemId,
  surface,
  contextPayload,
  clientTools,
  opLabels,
  onClientOps,
  onExchange,
  onInsertEphemeral,
  disabled = false,
}: {
  disabled?: boolean;
  itemId?: string;
  surface: CopilotSurface;
  contextPayload: Record<string, unknown>;
  clientTools: CopilotToolSchema[];
  opLabels: Record<string, string>;
  // Retour optionnel (M1, revue finale de branche GAP-17) : un tableau
  // aligné sur `ops`, `true` quand l'op a réellement été appliquée, une
  // CHAÎNE quand elle ne l'a été qu'en partie (REV-184(1) : libellé affiché
  // tel quel). Un appelant qui ne renvoie rien (CopilotPanel, qui édite via
  // setDraft et n'a rien à abandonner) garde le comportement historique —
  // tout est annoncé comme appliqué.
  onClientOps: (ops: CopilotClientOp[]) => (boolean | string)[] | void;
  // Callback optionnel (D56, historique persistant) : un appelant qui ne
  // le passe pas garde son comportement actuel inchangé.
  onExchange?: (entry: { message: string; opsCount: number; status: "ok" | "error" }) => void;
  // ADR 0043 § 5 : fourni par le builder, « Insérer dans l'app » (setDraft annulable) remplace
  // « Enregistrer comme application » (create_item confirmé). `false` = insertion refusée.
  onInsertEphemeral?: (doc: AppConfig) => boolean;
}) {
  const client = useItemClient();
  const getMcpToken = useMcpToken();
  // REV-287(a) : contexte lu sans exiger de provider (plusieurs montages de
  // test n'en ont pas) — useQueryClient() lèverait.
  const queryClient = useContext(QueryClientContext);
  const contextPayloadRef = useRef(contextPayload);
  useEffect(() => {
    contextPayloadRef.current = contextPayload;
  }, [contextPayload]);
  const [history, setHistory] = useState<CopilotMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // GEO-19 : dernier outil annoncé par le flux ; le tour en cours est annulé au démontage.
  const [step, setStep] = useState<string | null>(null);
  // REV-543 : texte de la réponse reçu mot à mot ; remis à zéro à chaque outil (le texte qui
  // précède un appel d'outil n'est pas la réponse finale), remplacé par la réponse complète.
  const [draft, setDraft] = useState("");
  const abortRef = useRef<AbortController | null>(null);
  useEffect(() => () => abortRef.current?.abort(), []);
  const [lastOpsSummary, setLastOpsSummary] = useState<string[]>([]);
  // j11-012 : écriture proposée par le copilote, en attente d'un clic humain.
  const [pendingWrite, setPendingWrite] = useState<PendingWrite | null>(null);
  // ADR 0043 § 3/§ 8 : dernière surface éphémère, en mémoire seulement (ni cœur ni historique
  // local) ; perdue au démontage du panneau. `replyIndex` : message de l'assistant qui la nomme.
  const [ephemeral, setEphemeral] = useState<Ephemeral | null>(null);
  const replyIdPrefix = useId();

  /** § 4 : le clic renvoie le jeton signé au cœur, qui le vérifie et l'audite ; l'extension n'est
   * montée que sur sa réponse `mountExtension` pour ce même document. */
  async function confirmMount(mount: EphemeralMount, uiSha256: string) {
    setError(null);
    try {
      const result = await client.copilotTurn(itemId, {
        message: t("copilot.confirmWriteMessage"),
        history: [],
        mcpToken: await getMcpToken(),
        currentConfig: contextPayloadRef.current,
        clientTools: [],
        surface,
        confirmWrite: {
          name: MOUNT_EXTENSION_OP,
          arguments: { extensionId: mount.extensionId, uiSha256 },
          confirmToken: mount.mountToken,
        },
      });
      const ok = result.clientOps.some(
        (o) =>
          o.op === MOUNT_EXTENSION_OP &&
          o.args.extensionId === mount.extensionId &&
          o.args.uiSha256 === uiSha256,
      );
      if (!ok) throw new Error("mount not confirmed");
      setEphemeral((e) =>
        e && e.uiSha256 === uiSha256
          ? { ...e, confirmed: new Set([...e.confirmed, mount.extensionId]) }
          : e,
      );
    } catch {
      setError(t("copilot.requestFailed"));
    }
  }

  function gate(type: string): ReactNode {
    const mount = ephemeral?.mounts.find((m) => m.extensionId === type);
    if (!ephemeral || !mount || ephemeral.confirmed.has(type)) return null;
    const { uiSha256 } = ephemeral;
    const promptId = `${replyIdPrefix}-mount-${type}`;
    return (
      <div className="flex flex-col gap-1 p-2 text-xs">
        <p id={promptId}>{t("copilot.mountExtensionPrompt", { name: type })}</p>
        {mount.connectHosts.length > 0 && (
          <p className="break-all text-ink-2">
            {t("copilot.mountExtensionHosts", { hosts: mount.connectHosts.join(", ") })}
          </p>
        )}
        {mount.effects.length > 0 && (
          <p className="text-ink-2">
            {t("copilot.mountExtensionEffects", {
              effects: mount.effects.map(effectLabel).join(", "),
            })}
          </p>
        )}
        <Button
          size="sm"
          aria-describedby={promptId}
          onClick={() => void confirmMount(mount, uiSha256)}
        >
          {t("copilot.mountExtensionButton")}
        </Button>
      </div>
    );
  }

  async function confirmWrite(write: PendingWrite) {
    setPendingWrite(null);
    setSending(true);
    setError(null);
    try {
      const result = await client.copilotTurn(itemId, {
        message: t("copilot.confirmWriteMessage"),
        history: [],
        mcpToken: await getMcpToken(),
        currentConfig: contextPayloadRef.current,
        clientTools: [],
        surface,
        confirmWrite: write,
      });
      setHistory((h) => [...h, { role: "assistant", content: result.reply }]);
      // UX-07 : le résultat confirmé porte `openCreatedItem` — à appliquer.
      if (result.clientOps.length > 0) {
        const applied = onClientOps(result.clientOps);
        setLastOpsSummary(
          result.clientOps.map((o, i) => {
            const outcome = Array.isArray(applied) ? applied[i] : true;
            if (typeof outcome === "string") return outcome;
            if (outcome !== true) return t("copilot.opDropped", { op: o.op });
            return opLabels[o.op] ?? t("copilot.opUnknownIgnored", { op: o.op });
          }),
        );
      }
      // Les écritures confirmables (create_item, create_form_app) CRÉENT un
      // item : la liste du catalogue est périmée.
      void queryClient?.invalidateQueries({ queryKey: qk.items() });
    } catch {
      setError(t("copilot.requestFailed"));
    } finally {
      setSending(false);
    }
  }

  async function send() {
    const message = input.trim();
    if (!message || sending) return;
    setInput("");
    setSending(true);
    setError(null);
    const priorHistory = history;
    const nextHistory: CopilotMessage[] = [...priorHistory, { role: "user", content: message }];
    setHistory(nextHistory);
    const ac = new AbortController();
    abortRef.current = ac;
    try {
      const mcpToken = await getMcpToken();
      const result = await client.copilotTurn(
        itemId,
        {
          message,
          history: boundHistory(priorHistory),
          mcpToken,
          currentConfig: contextPayloadRef.current,
          clientTools,
          surface,
        },
        (tool) => {
          if (ac.signal.aborted) return;
          setStep(tool);
          setDraft("");
        },
        ac.signal,
        (fragment) => {
          if (!ac.signal.aborted) setDraft((d) => d + fragment);
        },
      );
      if (ac.signal.aborted) return;
      setHistory([...nextHistory, { role: "assistant", content: result.reply }]);
      const uiOp = result.clientOps.find((o) => o.op === RENDER_EPHEMERAL_UI_OP);
      const uiDoc = uiOp ? ephemeralUiDocument(uiOp.args) : null;
      setEphemeral(
        uiOp && uiDoc
          ? {
              doc: uiDoc,
              replyIndex: nextHistory.length,
              uiSha256: String(uiOp.args.uiSha256 ?? ""),
              mounts: ephemeralUiMounts(uiOp.args) ?? [],
              confirmed: new Set(),
              saveAs: ephemeralUiSaveAs(uiOp.args),
            }
          : null,
      );
      const uiDropped =
        uiOp && !uiDoc ? [t("copilot.opDropped", { op: RENDER_EPHEMERAL_UI_OP })] : [];
      const writeOp = result.clientOps.find((o) => o.op === "confirmWrite");
      if (writeOp) setPendingWrite(writeOp.args as PendingWrite);
      result.clientOps = result.clientOps.filter(
        (o) => o.op !== "confirmWrite" && o.op !== RENDER_EPHEMERAL_UI_OP,
      );
      if (result.clientOps.length > 0) {
        // Appliquer D'ABORD, étiqueter ENSUITE (M1) : l'ordre inverse
        // annonçait « Brouillon SQL inséré. » pour une op que l'applier
        // venait d'abandonner silencieusement (SQL vide, filtres tous
        // invalides, métrique non conforme au schéma).
        const applied = onClientOps(result.clientOps);
        setLastOpsSummary([
          ...uiDropped,
          ...result.clientOps.map((o, i) => {
            const outcome = Array.isArray(applied) ? applied[i] : true;
            if (typeof outcome === "string") return outcome;
            if (outcome !== true) return t("copilot.opDropped", { op: o.op });
            return opLabels[o.op] ?? t("copilot.opUnknownIgnored", { op: o.op });
          }),
        ]);
      } else {
        setLastOpsSummary(uiDropped);
      }
      onExchange?.({ message, opsCount: result.clientOps.length, status: "ok" });
    } catch (e) {
      if (ac.signal.aborted) return;
      setError(
        e instanceof ApiError && e.status === 422 && /trop volumineuse/.test(e.detail ?? "")
          ? t("copilot.contextTooLarge")
          : t("copilot.requestFailed"),
      );
      onExchange?.({ message, opsCount: 0, status: "error" });
    } finally {
      setStep(null);
      setDraft("");
      setSending(false);
    }
  }

  return (
    <div className="flex flex-col gap-2 text-sm">
      {queryClient && <ProviderNotice />}
      <div className="flex max-h-64 flex-col gap-2 overflow-auto">
        {history.map((m, i) => (
          <p
            key={i}
            id={`${replyIdPrefix}-${i}`}
            className={m.role === "user" ? "font-medium" : "text-ink-2"}
          >
            {m.content}
          </p>
        ))}
        {/* Sans aria-live : une annonce par jeton noierait le lecteur d'écran. */}
        {sending && draft && <p className="text-ink-2">{draft}</p>}
      </div>
      {ephemeral && queryClient && (
        // Carte bornée, nommée par la réponse qui l'introduit ; atteignable au clavier (§ 9).
        // `preview` : ni éditable ni enregistrée (§ 3).
        <section
          aria-labelledby={`${replyIdPrefix}-${ephemeral.replyIndex}`}
          // Région défilante : focalisable pour défiler au clavier (axe scrollable-region-focusable).
          // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
          tabIndex={0}
          className="max-h-96 overflow-auto rounded-md border border-rule"
        >
          <EphemeralCard doc={ephemeral.doc} gate={gate} />
        </section>
      )}
      {ephemeral && queryClient && onInsertEphemeral && (
        // TODO(i18n, zone C) : clé dédiée « Insérer dans l'app » ; libellé provisoire.
        <Button
          size="sm"
          variant="outline"
          disabled={disabled}
          onClick={() =>
            setLastOpsSummary([
              onInsertEphemeral(ephemeral.doc)
                ? t("copilot.opWidgetAdded")
                : t("copilot.opDropped", { op: RENDER_EPHEMERAL_UI_OP }),
            ])
          }
        >
          {t("dataPage.import")}
        </Button>
      )}
      {ephemeral && queryClient && !onInsertEphemeral && ephemeral.saveAs && (
        // Confirmation humaine du chemin confirmWrite existant, jeton signé par le cœur (§ 5).
        // TODO(i18n, zone C) : clé dédiée « Enregistrer comme application » ; libellé provisoire.
        <Button
          size="sm"
          variant="outline"
          disabled={sending}
          onClick={() => setPendingWrite(ephemeral.saveAs)}
        >
          {t("common.save")}
        </Button>
      )}
      <div className="flex flex-col gap-1">
        <Textarea
          aria-label={t("copilot.messageAria")}
          className="min-h-16 p-2"
          value={input}
          disabled={disabled}
          maxLength={MAX_MESSAGE_CHARS}
          onChange={(e) => setInput(e.target.value)}
        />
      </div>
      <Button size="sm" disabled={disabled || sending || !input.trim()} onClick={() => void send()}>
        {t("copilot.send")}
      </Button>
      <p aria-live="polite" className="text-xs text-ink-2">
        {sending && step ? t("copilot.stepRunning", { tool: t(toolLabelKey(step)) }) : null}
      </p>
      {disabled && <p className="text-xs text-ink-2">{t("copilot.readOnly")}</p>}
      {pendingWrite && (
        <div role="alert" className="flex flex-col gap-1 rounded-md border border-rule p-2 text-xs">
          <p>{t("copilot.confirmWritePrompt", { name: pendingWrite.name })}</p>
          <dl className="grid grid-cols-[auto_1fr] gap-x-2">
            {summarizeWrite(pendingWrite).map((row) => (
              <div key={row.label} className="contents">
                <dt className="text-ink-2">{row.label}</dt>
                <dd className="break-all">{row.value}</dd>
              </div>
            ))}
          </dl>
          <div className="flex gap-2">
            <Button size="sm" onClick={() => void confirmWrite(pendingWrite)}>
              {t("copilot.confirmWriteYes")}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setPendingWrite(null)}>
              {t("copilot.confirmWriteNo")}
            </Button>
          </div>
        </div>
      )}
      {lastOpsSummary.length > 0 && (
        <ul className="text-xs text-ink-2">
          {lastOpsSummary.map((s, i) => (
            <li key={i}>{s}</li>
          ))}
        </ul>
      )}
      {error && (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
