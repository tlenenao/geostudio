// SPDX-License-Identifier: Apache-2.0
import {
  Component,
  memo,
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  type ReactNode,
} from "react";
import type {
  DataSourceState,
  LakeFreshness,
  Page,
  RenderMode,
  Theme,
  WidgetItem,
} from "../api/types";
import { formatDateTime } from "../lib/format";
import type { Breakpoint } from "./grid";
import { getWidget } from "./registry";
import { useDataStates, useSetFilter } from "./DataContext";
import { useActionBus } from "./ActionBusContext";
import { useSetVariable, useVariables } from "./VariablesContext";
import { AnalyticsSelectionScope, useAnalyticsContext } from "./AnalyticsContext";
import { useAuth } from "../auth/useAuth";
import { evaluateExpression } from "./expr";
import { resolveWidgetProps, useWidgetManifest } from "./WidgetManifestsContext";
import { t } from "../i18n";
import "../i18n/domains/widgets";

class WidgetErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch(err: unknown) {
    console.error("WidgetHost: widget crashed", err);
  }
  render() {
    if (this.state.failed) {
      return (
        <div className="flex h-full items-center justify-center bg-danger-soft text-xs text-danger">
          {t("widgetHost.crashedFallback")}
        </div>
      );
    }
    return this.props.children;
  }
}

// AUD-061 : au-delà de ce retard de réplication, l'agrégat est signalé comme décalé.
export const LAKE_LAG_NOTICE_MS = 5 * 60_000;

export function lakeNotice(lake: LakeFreshness | undefined, now = Date.now()): string | null {
  if (!lake) return null;
  if (lake.pending) return t("widgetHost.lakePending");
  if (lake.asOf && now - new Date(lake.asOf).getTime() > LAKE_LAG_NOTICE_MS) {
    return t("widgetHost.lakeStale", { date: formatDateTime(lake.asOf) });
  }
  return null;
}

function WidgetBodyImpl({
  item,
  mode,
  pages = [],
  navigate,
  breakpoint,
  theme,
  data,
}: {
  item: WidgetItem;
  mode: RenderMode;
  pages?: Page[];
  navigate?: (pageId: string) => void;
  breakpoint?: Breakpoint;
  theme?: Theme;
  data: DataSourceState | undefined;
}) {
  const bus = useActionBus();
  const variables = useVariables();
  const setVariable = useSetVariable();
  const setFilter = useSetFilter();
  const { username } = useAuth();
  const analyticsCtx = useAnalyticsContext();
  const user = useMemo(() => ({ name: username ?? "" }), [username]);
  const manifest = useWidgetManifest(item.widget);
  const def = getWidget(item.widget);
  if (!def) {
    return (
      <div className="flex h-full items-center justify-center bg-sunken text-xs text-ink-2">
        {t("widgetHost.unknownWidget", { widget: item.widget })}
      </div>
    );
  }
  const visible =
    mode === "edit" ||
    !item.visibleWhen ||
    Boolean(
      evaluateExpression(item.visibleWhen, {
        vars: variables,
        record: data?.records[0]?.properties,
        user,
        ctx: analyticsCtx,
      }),
    );
  if (!visible) return null;
  const Widget = def.Component;
  // B07 : `selection.consumes: false` — le filtrage croisé n'atteint ni les props ni le widget.
  // Manifeste lu du réseau : une forme partielle retombe sur le comportement historique.
  const selection = manifest?.capabilities?.selection;
  const exprCtx = {
    vars: variables,
    record: data?.records[0]?.properties,
    user,
    ctx: selection && !selection.consumes ? { ...analyticsCtx, crossFilter: {} } : analyticsCtx,
  };
  const resolvedProps = resolveWidgetProps(item.props, exprCtx, manifest);
  const notice = lakeNotice(data?.lake);
  const widget = (
    <WidgetErrorBoundary>
      <Widget
        props={resolvedProps}
        ctx={{
          mode,
          data,
          bus: bus ?? undefined,
          widgetId: item.id,
          pages,
          navigate,
          variables,
          setVariable,
          setFilter,
          user,
          breakpoint,
          theme,
        }}
      />
    </WidgetErrorBoundary>
  );
  // Portée toujours présente (transparente à vrai/vrai) : le catalogue de manifestes arrive
  // après le premier rendu, une enveloppe conditionnelle remonterait alors chaque widget.
  const body = (
    <AnalyticsSelectionScope
      emits={selection?.emits ?? true}
      consumes={selection?.consumes ?? true}
    >
      {widget}
    </AnalyticsSelectionScope>
  );
  // Lignes du contexte précédent gardées pendant le rechargement : signalées, jamais présentées
  // comme courantes.
  // Enveloppe permanente : changer de type d'élément à cette position démonterait le widget
  // (carte, graphique, tri/saisie de table perdus) à chaque bascule `stale`.
  const stale = Boolean(data?.stale);
  // Même règle pour l'avis de retard du lac : structure permanente, seul le contenu est conditionnel.
  return (
    <div className="flex h-full flex-col">
      <div className="min-h-0 flex-1">
        <div
          aria-busy={stale || undefined}
          data-stale={stale || undefined}
          className={stale ? "relative h-full opacity-60 transition-opacity" : "relative h-full"}
        >
          {body}
          {stale && (
            <span role="status" className="sr-only">
              {t("widgetHost.refreshing")}
            </span>
          )}
        </div>
      </div>
      {notice && (
        <p role="status" data-lake-notice className="shrink-0 text-xs text-warn">
          {notice}
        </p>
      )}
    </div>
  );
}

// SHELL-06 : le corps n'est re-rendu que si SA source, son item ou un contexte qu'il lit change.
const WidgetBody = memo(WidgetBodyImpl);

export function WidgetHost(props: {
  item: WidgetItem;
  mode: RenderMode;
  pages?: Page[];
  navigate?: (pageId: string) => void;
  breakpoint?: Breakpoint;
  theme?: Theme;
}) {
  const states = useDataStates();
  const dsId = props.item.props.dataSourceId as string | undefined;
  // handleNavigate d'AppRenderer change d'identité à chaque rendu : référence stable ici.
  const navRef = useRef(props.navigate);
  useEffect(() => {
    navRef.current = props.navigate;
  });
  const stableNavigate = useCallback((pageId: string) => navRef.current?.(pageId), []);
  // B07 : le bus n'accepte de ce widget que les événements/actions de son manifeste. Effet de
  // layout : déclaré avant les `useBusAction` (effets passifs) du widget monté dans le même commit.
  const bus = useActionBus();
  const manifest = useWidgetManifest(props.item.widget);
  const widgetId = props.item.id;
  useLayoutEffect(() => {
    if (!bus || !manifest?.capabilities) return;
    const { events, actions } = manifest.capabilities;
    // Extensions au contrat v1 : payload typé non servi (ADR 0042 § 5) ; v2 le sert (P08).
    const v1 = manifest.runtime?.kind === "webComponent" && manifest.runtime.domContract !== 2;
    const strip = (l: typeof events) => (v1 ? l.map(({ name }) => ({ name })) : l);
    return bus.declare(widgetId, { events: strip(events), actions: strip(actions) });
  }, [bus, manifest, widgetId]);
  return (
    <WidgetBody
      {...props}
      navigate={props.navigate ? stableNavigate : undefined}
      data={dsId ? states[dsId] : undefined}
    />
  );
}
