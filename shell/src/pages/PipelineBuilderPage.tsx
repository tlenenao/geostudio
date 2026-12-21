// SPDX-License-Identifier: Apache-2.0
import { HelpCircle } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { useNavigate } from "react-router-dom";
import { useUrlSyncedState } from "../lib/useUrlSyncedState";
import { useUrlTab } from "../lib/useUrlTab";
import {
  useCreatePipeline,
  useInstanceInfo,
  useItem,
  usePipelineConfig,
  usePipelineOps,
  useSavePipeline,
} from "../api/hooks";
import { useAuth } from "../auth/useAuth";
import { isConflictError } from "../api/ApiError";
import { SaveConflictNotice } from "../builder/SaveConflictNotice";
import { useItemClient } from "../api/ItemClientProvider";
import type {
  PipelineCanvasNote,
  PipelineEdge,
  PipelineNode,
  PipelinePayload,
  PipelineRefreshPolicy,
  PipelineRun,
} from "../api/types";
import { hasPermission } from "../auth/permissions";
import { decompilePipelineToWizardState } from "../builder/visualQuery/compilePipeline";
import { PipelineModeSwitch } from "./pipeline/PipelineModeSwitch";
import { Banner } from "../ui/kit/Banner";
import { Button } from "../ui/kit/Button";
import { IconButton } from "../ui/kit/IconButton";
import { Popover } from "../ui/kit/Popover";
import { ConfigHistoryPanel } from "../builder/ConfigHistoryPanel";
import { useUndoableDraft } from "../builder/useUndoableDraft";
import { PipelineCanvas } from "../builder/pipeline/PipelineCanvas";
import { PipelineNodeInspector } from "../builder/pipeline/PipelineNodeInspector";
import { PipelinePalette, PIPELINE_PALETTE_SEARCH_ID } from "../builder/pipeline/PipelinePalette";
import { apiErrorMessage } from "../api/apiErrorMessage";
import { PipelinePreviewPanel } from "../builder/pipeline/PipelinePreviewPanel";
import { PipelineRunPanel } from "../builder/pipeline/PipelineRunPanel";
import { LineagePanel } from "../builder/pipeline/LineagePanel";
import { PipelineScheduleEditor } from "../builder/pipeline/PipelineScheduleEditor";
import { PipelineWebhookTrigger } from "../builder/pipeline/PipelineWebhookTrigger";
import { genNodeId, genNoteId, insertNodeOnEdge } from "../builder/pipeline/graphOps";
import { isPipelineValid, validatePipelineGraphLocally } from "../builder/pipeline/validation";
import { TriptychLayout } from "../shell/chrome/TriptychLayout";
import { useDirtyGuard } from "../lib/useDirtyGuard";
import { t } from "../i18n";
import { LoadingState } from "../ui/kit/LoadingState";
import { QueryErrorState } from "../ui/kit/QueryErrorState";
import { PageTitle } from "../ui/kit/PageTitle";
import "../i18n/domains/automation";
import "../i18n/domains/misc";
import "../i18n/domains/widgets";

const EMPTY_PAYLOAD: PipelinePayload = { nodes: [], edges: [] };

// Revue finale Vague C (point 7, D55) : logique pure du raccourci
// Ctrl/Cmd+Z, extraite de l'écouteur `keydown` ci-dessous pour être testable
// directement — la couverture précédente ne pouvait plus jamais amener
// `canUndo` à vrai en lecture seule (tous les points de mutation sont
// désormais gardés), donc un test bout-en-bout qui retirait `if (readOnly)
// return` continuait de passer sans rien détecter. Ce test-ci appelle la
// fonction directement avec `readOnly: true` et un état où `canUndo` serait
// normalement vrai en écriture, sans passer par le DOM.
export function decideUndoRedoShortcut(
  e: Pick<KeyboardEvent, "key" | "metaKey" | "ctrlKey" | "shiftKey">,
  isTextField: boolean,
  readOnly: boolean,
): "undo" | "redo" | null {
  if (isTextField) return null;
  if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== "z") return null;
  if (readOnly) return null;
  return e.shiftKey ? "redo" : "undo";
}

// pk === null : brouillon local (/pipelines/new, design SP-15b §2.2) —
// rien n'est persisté avant le premier "Enregistrer" (choix de session : le
// validateur serveur exige déjà ≥1 reader/≥1 writer, donc il n'existe pas de
// payload trivial à créer immédiatement comme pour app/dashboard/map/site).
export function PipelineBuilderPage({
  pk,
  initialTitle,
}: {
  pk: string | null;
  initialTitle?: string;
}) {
  const navigate = useNavigate();
  const { username } = useAuth();
  const client = useItemClient();
  const tabProps = useUrlTab("canvas");
  const opsQuery = usePipelineOps();
  const instanceQuery = useInstanceInfo();
  const etlEnabled = instanceQuery.data?.etlEnabled === true;
  const configQuery = usePipelineConfig(pk ?? "", { enabled: pk !== null });
  const itemQuery = useItem(pk ?? "", { enabled: pk !== null });
  // UX-22 : le mode visuel n'est proposé que si le wizard sait relire ce pipeline.
  const visualAvailable = useMemo(
    () =>
      pk === null ||
      (configQuery.data ? decompilePipelineToWizardState(configQuery.data) !== null : false),
    [pk, configQuery.data],
  );
  const createPipeline = useCreatePipeline();
  const savePipeline = useSavePipeline(pk ?? "");
  // SP-42/F-shell-pages-04 : cf. commentaire jumeau sur DatasetEditPage.tsx —
  // même doctrine, même résidu documenté. `pk === null` = brouillon jamais
  // encore créé, rien à verrouiller (la garde de création est un sujet
  // distinct, F-shell-pages-01/F-securite-autorisation-01).
  //
  // SP-42, revue finale (point 2, Critical) : quand `pk !== null`,
  // `itemQuery.data` est `undefined` pendant tout le chargement ET en cas
  // d'erreur — hasPermission renvoie alors `false`, verrouillant Enregistrer
  // pour la mauvaise raison. Le garde de rendu plus bas inclut désormais
  // itemQuery.isLoading/isError (même patron que DatasetEditPage.tsx:52-58).
  const readOnly = pk !== null && !hasPermission(itemQuery.data, "write");

  const { draft, setDraft, seedDraft, resetDraft, undo, redo, canUndo, canRedo } =
    useUndoableDraft<PipelinePayload>();
  // SP-B9c : sélection synchronisée à l'URL (`?node=`) pour survivre à un
  // rechargement — même signature que useState<string|null>, tous les
  // sites d'appel (onSelectNode={setSelectedNodeId}) passent déjà des
  // valeurs directes. La validation d'une valeur lue depuis l'URL (id de
  // nœud inconnu/périmé) n'est pas dans le hook générique lui-même — cf.
  // `selectedNode` plus bas, qui ne retient la sélection que si elle
  // désigne un nœud existant dans `draft.nodes` (sinon `null`), et tout ce
  // qui en dépend (inspecteur, aperçu, mise en évidence sur le canevas) est
  // déjà gardé derrière ce résultat — même patron que l'`activePage` de
  // AppBuilderPage.tsx (Tâche 17, findings C2/M2), tient identiquement pour
  // une valeur d'URL périmée/invalide.
  const [selectedNodeId, setSelectedNodeId] = useUrlSyncedState<string>("node", null);
  const [latestRun, setLatestRun] = useState<PipelineRun | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [targetError, setTargetError] = useState<string | null>(null);
  const baseVersionRef = useRef<number | undefined>(undefined);
  const versionSeededRef = useRef(false);
  const [conflict, setConflict] = useState(false);
  // SP-B6d : investigation — `isDraftStale` (ci-dessous, plus loin dans ce
  // composant) calcule déjà "le brouillon diffère-t-il du dernier état
  // sauvegardé", mais par comparaison de RÉFÉRENCE avec `configQuery.data`,
  // jamais réinitialisée après une sauvegarde réussie (aucun code ne
  // reseed/re-pointe `draft` sur le nouvel objet renvoyé par le refetch —
  // `seedDraft` a son propre garde interne qui le rend no-op une fois
  // `draftRef.current` non nul). Reprendre `isDraftStale` telle quelle pour
  // la garde de navigation aurait donc rouvert la boîte de confirmation à
  // chaque navigation APRÈS une sauvegarde pourtant réussie — exactement le
  // comportement que Task 27/MapEditorPage teste explicitement comme
  // interdit. Second écart : `isDraftStale` vaut toujours `false` quand
  // `pk === null` (configQuery est `enabled: false`, `configQuery.data` reste
  // `undefined`), donc un tout nouveau pipeline avec des nœuds ajoutés mais
  // jamais sauvegardé ne serait jamais signalé "sale" — trou de garde pour
  // le cas `/pipelines/new`. Les deux écarts feraient regresser un
  // consommateur réel (le run-progress) si on les corrigeait dans
  // `isDraftStale` elle-même (dont c'est un rôle différent : "le run affiché
  // correspond-il au brouillon actuel", pas "y a-t-il quelque chose à
  // perdre en quittant"). Décision : mécanisme dédié, séparé, même patron
  // que MapEditorPage/DatasetEditPage/AppBuilderPage — remis à `false`
  // explicitement dans `onSave` ci-dessous, jamais dérivé d'une comparaison
  // de référence avec `configQuery.data`. `isDraftStale` reste intouchée.
  const [hasUnsavedChanges, setHasUnsavedChanges] = useState(false);
  const hasSeededRef = useRef(false);
  // Un brouillon issu d'un rechargement/rollback (412, historique) est l'état
  // du cœur, pas une modification : l'effet ci-dessous ne doit pas le marquer sale.
  const skipDirtyRef = useRef(false);
  useEffect(() => {
    if (draft === null) return;
    if (!hasSeededRef.current) {
      hasSeededRef.current = true;
      return;
    }
    if (skipDirtyRef.current) {
      skipDirtyRef.current = false;
      return;
    }
    setHasUnsavedChanges(true);
  }, [draft]);
  const { ConfirmLeaveDialog } = useDirtyGuard(hasUnsavedChanges);

  useEffect(() => {
    if (pk === null) {
      seedDraft(EMPTY_PAYLOAD);
      return;
    }
    if (configQuery.data) {
      seedDraft(configQuery.data);
      // Version du chargement initial seulement : un refetch (autre onglet) est
      // précisément le conflit que le cœur doit détecter (cf. AppBuilderPage).
      if (!versionSeededRef.current) {
        versionSeededRef.current = true;
        baseVersionRef.current = configQuery.data.baseVersion;
      }
    }
  }, [pk, configQuery.data, seedDraft]);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      const target = document.activeElement;
      const isTextField =
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        (target instanceof HTMLElement && target.isContentEditable);
      // D55 : Ctrl+Z restait actif en lecture seule — `readOnly` est déjà
      // calculé plus haut (ligne ~82) à partir de `permissions.write`.
      // Décision déléguée à `decideUndoRedoShortcut` (module scope, testée
      // directement) plutôt qu'inline, pour que la garde `readOnly` reste
      // couverte même une fois que plus aucun chemin ne peut amener
      // `canUndo` à vrai en lecture seule via l'UI.
      const action = decideUndoRedoShortcut(e, isTextField, readOnly);
      if (action === null) return;
      e.preventDefault();
      if (action === "redo") redo();
      else undo();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [undo, redo, readOnly]);

  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (e.key !== "/") return;
      const target = document.activeElement;
      const isTextField =
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        (target instanceof HTMLElement && target.isContentEditable);
      if (isTextField) return;
      e.preventDefault();
      document.getElementById(PIPELINE_PALETTE_SEARCH_ID)?.focus();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  if (pk !== null && (configQuery.isLoading || itemQuery.isLoading)) return <LoadingState />;
  // SP-42 F-shell-pages-05 : sans cette garde, un pipeline existant dont le
  // chargement échoue (403 suite à une révocation de partage, item supprimé
  // mais lien conservé, panne réseau transitoire) s'affichait comme un
  // brouillon vide avec Enregistrer actif — un ré-enregistrement écrasait
  // silencieusement la configuration réelle. Même patron que
  // MapEditorPage.tsx pour son propre query.isError.
  //
  // SP-42, revue finale (point 2, Critical) : itemQuery.isError/!itemQuery.data
  // ajoutés pour la même raison que configQuery.isError — sans eux,
  // `readOnly` se calculait sur `itemQuery.data === undefined` (=> verrouillé
  // à tort) sans jamais bloquer le rendu complet.
  if (pk !== null && (configQuery.isError || itemQuery.isError || !itemQuery.data))
    return (
      <QueryErrorState
        queries={[configQuery, itemQuery]}
        notFoundMessage={t("pipelineBuilder.notFound")}
      />
    );
  // D09, revue finale (Important) : instanceQuery (/v1/instance) et opsQuery
  // (/v1/pipelines/ops) sont deux requêtes indépendantes sans garantie
  // d'ordre. Le garde ci-dessous ne doit AFFIRMER quoi que ce soit sur
  // etlEnabled qu'une fois instanceQuery résolu — mais il ne suffit pas non
  // plus de laisser passer le rendu tant qu'il charge : si opsQuery résout
  // avant instanceQuery, rien ne bloquait alors le builder interactif de
  // s'afficher sur une instance où ETL est en réalité désactivé, avant de
  // basculer vers le message de désactivation une fois instanceQuery résolu
  // à son tour. Attendre explicitement instanceQuery avant même de regarder
  // opsQuery ferme cette fenêtre.
  if (instanceQuery.isLoading) return <LoadingState />;
  // D09 : CORE_ETL_ENABLED=false → les routes pipeline ne sont pas montées
  // côté cœur (core/app/pipelines/routes.py), opsQuery termine en erreur
  // (404) et !opsQuery.data reste vrai pour toujours sans cette garde —
  // spinner infini.
  if (!etlEnabled) {
    return (
      <p role="status" className="text-sm text-ink-2">
        {t("pipelineBuilder.etlDisabled")}
      </p>
    );
  }
  if (opsQuery.isLoading || !opsQuery.data) return <LoadingState />;
  if (draft === null) return <LoadingState />;

  const catalog = opsQuery.data;
  // Narrowing from the `draft === null` guard above does not survive into the
  // nested `function` declarations below (onInsertOnEdge/onDropOnCanvas/
  // onAddViaPalette/onSave) — TypeScript resets control-flow narrowing at a
  // function boundary. Capturing it in a freshly-declared, non-nullable
  // const sidesteps that instead of asserting `draft!` at each read site.
  const currentDraft: PipelinePayload = draft;
  // Staleness de l'aperçu (PipelinePreviewPanel) uniquement. La progression
  // N/M nœuds de PipelineRunPanel se masque sur `hasUnsavedChanges`, pas ici :
  // cette comparaison de référence ne redevient jamais fausse après une
  // sauvegarde (revue finale Vague B, I4).
  const isDraftStale = configQuery.data !== undefined && configQuery.data !== draft;
  const validation = validatePipelineGraphLocally(draft.nodes, draft.edges, catalog);
  const valid = isPipelineValid(validation);
  // AUD-087 : le nœud fautif du dernier run en échec porte son erreur sur le canevas.
  // Calcul simple (pas de useMemo : on est après le retour anticipé `draft === null`).
  const failedNodeId = latestRun?.status === "failed" ? latestRun.failedNodeId : null;
  const nodeErrors = failedNodeId
    ? {
        ...validation.nodeErrors,
        [failedNodeId]: [...(validation.nodeErrors[failedNodeId] ?? []), latestRun?.error ?? ""],
      }
    : validation.nodeErrors;
  const selectedNode = draft.nodes.find((n) => n.id === selectedNodeId) ?? null;

  function setNodes(nodes: PipelineNode[]) {
    setDraft((d) => (d ? { ...d, nodes } : d));
  }
  function setEdges(edges: PipelineEdge[]) {
    setDraft((d) => (d ? { ...d, edges } : d));
  }
  function setRefreshPolicy(refreshPolicy: PipelineRefreshPolicy | null) {
    // Revue finale Vague C (point 2, D55) : PipelineScheduleEditor reçoit
    // aussi `readOnly` (ci-dessous) pour désactiver ses propres contrôles,
    // même patron de double garde que updateSelectedNodeParams ci-dessus.
    if (readOnly) return;
    setDraft((d) => (d ? { ...d, refreshPolicy } : d));
  }
  function setNotes(notes: PipelineCanvasNote[]) {
    setDraft((d) => (d ? { ...d, notes } : d));
  }
  function onAddNote() {
    // Revue finale Vague C (point 2, D55) : garde manquant — le bouton
    // "Ajouter une zone" restait actif en lecture seule (cf. `disabled`
    // posé plus bas sur le bouton lui-même, seconde ligne de défense, même
    // patron que deleteNode/completeConnection dans PipelineCanvas.tsx).
    if (readOnly) return;
    setNotes([
      ...(currentDraft.notes ?? []),
      {
        id: genNoteId(),
        label: t("pipelineBuilder.newNoteLabel"),
        x: 40,
        y: 40,
        width: 200,
        height: 120,
      },
    ]);
  }
  function updateSelectedNodeParams(params: Record<string, unknown>) {
    // Revue finale Vague C (point 2, D55) : sans ce garde, les paramètres
    // du nœud sélectionné restaient éditables (persistés dans le brouillon
    // local) même en lecture seule — PipelineNodeInspector reçoit aussi
    // `readOnly` (ci-dessous) pour désactiver ses propres contrôles, mais
    // ce garde reste la vraie frontière : sans lui, un onChange forcé
    // (ex. testing-library, extension tierce) muterait quand même le
    // brouillon.
    if (readOnly) return;
    if (!selectedNode) return;
    setDraft((d) =>
      d
        ? { ...d, nodes: d.nodes.map((n) => (n.id === selectedNode.id ? { ...n, params } : n)) }
        : d,
    );
  }
  // AUD-088 F2 : la collection cible d'un writer.collection se crée depuis l'éditeur, au
  // schéma du flux qui l'alimente.
  async function onCreateTargetCollection() {
    if (readOnly || !selectedNode || !client.createPipelineTargetCollection) return;
    setTargetError(null);
    try {
      const { collectionId } = await client.createPipelineTargetCollection({
        title: `${initialTitle ?? t("pipelineBuilder.defaultTitle")} — sortie`,
        pipeline: currentDraft,
        writerNodeId: selectedNode.id,
      });
      updateSelectedNodeParams({ ...selectedNode.params, collectionId });
    } catch (e) {
      setTargetError(apiErrorMessage(e, t("pipelineBuilder.createTargetCollectionFailed")));
    }
  }
  function onInsertOnEdge(edgeId: string, op: string) {
    // Revue finale Vague C (point 2, D55) : `PipelineCanvas.tsx` (`InsertOnEdgeButton`)
    // désactive déjà l'affordance "+" sur une arête en lecture seule
    // (`disabled={readOnly}` + le menu n'ouvre pas), mais ce garde reste
    // le point de passage réel : sans lui, un appel direct à ce handler
    // (ex. testing-library, extension tierce contournant l'UI) muterait
    // quand même le brouillon.
    if (readOnly) return;
    const kind = catalog[op]?.kind ?? "transform";
    const result = insertNodeOnEdge(currentDraft.nodes, currentDraft.edges, edgeId, {
      id: genNodeId(),
      kind,
      op,
      x: 0,
      y: 0,
      params: {},
      title: op,
    });
    setDraft((d) => (d ? { ...d, ...result } : d));
  }
  function onDropOnCanvas(op: string, position: { x: number; y: number }) {
    // Revue finale Vague C (point 2, D55) : couvre à la fois le drop natif
    // (onDrop de la racine, plus bas) et le clic palette (onAddViaPalette,
    // qui délègue ici) — les deux chemins d'ajout de nœud étaient jusqu'ici
    // hors périmètre du garde `readOnly` (documenté comme tel par le test
    // D55 pré-existant, désormais mis à jour en conséquence).
    if (readOnly) return;
    const kind = catalog[op]?.kind ?? "transform";
    setNodes([
      ...currentDraft.nodes,
      { id: genNodeId(), kind, op, x: position.x, y: position.y, params: {}, title: op },
    ]);
  }
  // REV-060 : repli clic sur PipelinePalette — mêmes coordonnées relatives
  // au canevas (pas de mesure de sa position réelle ici, comme le drop
  // existant qui utilise directement clientX/clientY), en décalant chaque
  // ajout successif pour ne pas empiler les nœuds exactement l'un sur
  // l'autre.
  function onAddViaPalette(op: string) {
    onDropOnCanvas(op, { x: 40, y: 40 + currentDraft.nodes.length * 90 });
  }

  async function onSave() {
    setSaveError(null);
    try {
      if (pk === null) {
        const item = await createPipeline.mutateAsync({
          title: initialTitle ?? "",
          owner: username ?? "",
          pipeline: currentDraft,
        });
        // SP-B6d : la redirection vers /pipelines/{pk}/edit qui suit est une
        // navigation interne réelle (pathname différent), que useDirtyGuard
        // bloquerait comme n'importe quelle autre si hasUnsavedChanges
        // restait vrai au moment de l'appel à navigate(). Un simple
        // `setHasUnsavedChanges(false)` suivi synchrone de `navigate(...)`
        // ne suffit PAS (vérifié empiriquement, pas seulement supposé) : le
        // blocker de react-router-dom est ré-enregistré via un effet passif
        // (`useEffect`, jamais `useLayoutEffect` — cf. useBlocker dans
        // react-router), qui n'a pas encore tourné au moment où `navigate()`
        // s'exécute dans la continuation synchrone du même callback async.
        // `flushSync` force le rendu ET les effets en attente à se
        // terminer avant que `navigate()` ne soit appelé, pour que le
        // blocker réellement enregistré côté routeur reflète déjà
        // `hasUnsavedChanges === false`.
        flushSync(() => setHasUnsavedChanges(false));
        void navigate(`/pipelines/${item.pk}/edit`, { replace: true });
        return;
      }
      const version = await savePipeline.mutateAsync({
        ...currentDraft,
        baseVersion: baseVersionRef.current,
      });
      baseVersionRef.current = version;
      setConflict(false);
      setHasUnsavedChanges(false);
    } catch (e) {
      if (isConflictError(e)) {
        setConflict(true);
        return;
      }
      setSaveError(e instanceof Error ? e.message : t("actions.saveFailed"));
    }
  }

  async function reloadLatest() {
    if (pk === null) return;
    const latest = await client.getPipelineConfig(pk);
    skipDirtyRef.current = true;
    resetDraft(latest);
    setHasUnsavedChanges(false);
    baseVersionRef.current = latest.baseVersion;
    setConflict(false);
  }

  return (
    <div className="-m-6 flex flex-1 flex-col overflow-hidden">
      <TriptychLayout
        {...tabProps}
        browse={{
          id: "steps",
          label: t("pipelineBuilder.stepsLabel"),
          content: <PipelinePalette onAdd={onAddViaPalette} />,
        }}
        work={{
          id: "canvas",
          label: t("appBuilder.canvasLabel"),
          content: (
            <div className="flex h-full flex-col overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule p-2">
                <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                  <PageTitle>{initialTitle ?? t("pipelineBuilder.defaultTitle")}</PageTitle>
                  <PipelineModeSwitch
                    pk={pk ?? undefined}
                    mode="graph"
                    visualAvailable={visualAvailable}
                  />
                  <Popover
                    aria-label={t("pipelineBuilder.helpAria")}
                    trigger={
                      <IconButton
                        icon={<HelpCircle size={14} />}
                        aria-label={t("pipelineBuilder.helpAria")}
                        size="sm"
                      />
                    }
                  >
                    {t("pipelineBuilder.helpBody")}
                  </Popover>
                </div>
                <div className="flex items-center gap-1">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={!canUndo || readOnly}
                    onClick={undo}
                  >
                    {t("pipelineBuilder.undo")}
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={!canRedo || readOnly}
                    onClick={redo}
                  >
                    {t("pipelineBuilder.redo")}
                  </Button>
                  <Button size="sm" variant="outline" onClick={onAddNote} disabled={readOnly}>
                    {t("pipelineBuilder.addNoteButton")}
                  </Button>
                </div>
              </div>
              {validation.graphErrors.length > 0 && (
                <div className="p-2">
                  <Banner variant="danger">
                    <ul className="list-disc pl-4">
                      {validation.graphErrors.map((err) => (
                        <li key={err}>{err}</li>
                      ))}
                    </ul>
                  </Banner>
                </div>
              )}
              <div className="flex-1 overflow-auto p-2">
                <PipelineCanvas
                  nodes={draft.nodes}
                  edges={draft.edges}
                  selectedNodeId={selectedNodeId}
                  onSelectNode={setSelectedNodeId}
                  onNodesChange={setNodes}
                  onEdgesChange={setEdges}
                  onInsertOnEdge={onInsertOnEdge}
                  onDropOp={onDropOnCanvas}
                  opsCatalog={catalog}
                  nodeStats={latestRun?.nodeStats}
                  runStatus={latestRun?.status}
                  nodeErrors={nodeErrors}
                  notes={draft.notes ?? []}
                  onNotesChange={setNotes}
                  readOnly={readOnly}
                />
              </div>
            </div>
          ),
        }}
        inspect={{
          id: "props",
          label: t("appBuilder.propertiesLabel"),
          content: (
            <div className="flex flex-col gap-1 p-2">
              {selectedNode && catalog[selectedNode.op] && (
                <>
                  <p className="mb-1 text-xs font-medium text-ink-2">
                    {t("pipelineBuilder.selectedNodeLabel")}
                  </p>
                  <PipelineNodeInspector
                    key={selectedNode.id}
                    node={selectedNode}
                    opEntry={catalog[selectedNode.op]}
                    errors={validation.nodeErrors[selectedNode.id] ?? []}
                    onChange={updateSelectedNodeParams}
                    readOnly={readOnly}
                  />
                  {selectedNode.op === "writer.collection" &&
                    !readOnly &&
                    !selectedNode.params.collectionId &&
                    client.createPipelineTargetCollection && (
                      <>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => void onCreateTargetCollection()}
                        >
                          {t("pipelineBuilder.createTargetCollection")}
                        </Button>
                        {targetError && (
                          <p role="alert" className="text-xs text-danger">
                            {targetError}
                          </p>
                        )}
                      </>
                    )}
                  {!readOnly && (
                    <PipelinePreviewPanel
                      pipelineId={pk}
                      nodeId={selectedNode.id}
                      draft={draft}
                      isDraftStale={isDraftStale}
                    />
                  )}
                </>
              )}
              {pk !== null && (
                <>
                  <p className="mb-1 mt-3 text-xs font-medium text-ink-2">
                    {t("pipelineBuilder.executionLabel")}
                  </p>
                  <PipelineRunPanel
                    pipelineId={pk}
                    parameters={draft.parameters}
                    onLatestRunChange={setLatestRun}
                    // hasUnsavedChanges, pas isDraftStale : cette dernière
                    // compare par référence à configQuery.data et ne redevient
                    // jamais fausse après une sauvegarde (le refetch renvoie un
                    // nouvel objet) — revue finale Vague B, I4.
                    totalNodes={hasUnsavedChanges ? undefined : draft.nodes.length}
                    hasUnsavedChanges={hasUnsavedChanges}
                  />
                </>
              )}
              {pk !== null && (
                <>
                  <p className="mb-1 mt-3 text-xs font-medium text-ink-2">
                    {t("pipelineBuilder.scheduleLabel")}
                  </p>
                  <PipelineScheduleEditor
                    value={draft.refreshPolicy ?? null}
                    onChange={setRefreshPolicy}
                    readOnly={readOnly}
                    itemId={pk}
                  />
                  <PipelineWebhookTrigger pipelineId={pk} />
                </>
              )}
              {pk !== null && (
                <div className="mt-3">
                  <ConfigHistoryPanel
                    pk={pk}
                    currentVersion={null}
                    onRestored={async () => {
                      const restored = await client.getPipelineConfig(pk);
                      skipDirtyRef.current = true;
                      resetDraft(restored);
                      setHasUnsavedChanges(false);
                      baseVersionRef.current = restored.baseVersion;
                    }}
                  />
                </div>
              )}
              {pk !== null && (
                <div className="mt-3">
                  <LineagePanel itemId={pk} />
                </div>
              )}
              <div className="mt-3 flex flex-col gap-2 border-t border-rule pt-3">
                <Button
                  size="sm"
                  className="w-fit"
                  onClick={() => void onSave()}
                  disabled={
                    !valid || createPipeline.isPending || savePipeline.isPending || readOnly
                  }
                >
                  {t("common.save")}
                </Button>
                {readOnly && <p className="text-xs text-ink-2">{t("locked.needWrite")}</p>}
                {!valid && !readOnly && (
                  <p className="text-xs text-ink-2">{t("pipelineBuilder.saveDisabledReason")}</p>
                )}
                {saveError && (
                  <p role="alert" className="text-xs text-danger">
                    {saveError}
                  </p>
                )}
                {conflict && <SaveConflictNotice onReload={() => void reloadLatest()} />}
              </div>
            </div>
          ),
        }}
      />
      <ConfirmLeaveDialog />
    </div>
  );
}
