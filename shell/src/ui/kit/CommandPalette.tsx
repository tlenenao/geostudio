// SPDX-License-Identifier: Apache-2.0
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Dialog } from "./Dialog";
import { Input } from "./Input";
import { Button } from "./Button";
import { domainLabelKey, navigableDomains, type Profile } from "../../auth/capabilities";
import { DOMAIN_PATHS } from "../../shell/chrome/domainRoutes";
import { SETTINGS_LINKS } from "../../shell/chrome/SettingsNav";
import { holdsAnyPrivilege } from "../../auth/holdsAnyPrivilege";
import { useCollectionsAdmin, useItems, useMe, useUsers } from "../../api/hooks";
import { useOpenItem } from "../../shell/useOpenItem";
import { readRecentItems } from "../../shell/recentItems";
import { GUIDE_FILES, guideTitleKey, guideUrl } from "../../shell/docsIndex";
import { t, type MessageKey } from "../../i18n";

type CommandItem = { id: string; label: string; run: () => void };

// F02 : recherche globale unifiée — chaque type de résultat est une section,
// filtrable. Pas d'endpoint dédié : chaque source garde son contrôle d'accès
// serveur (items : can() ; collections : visibilité ; utilisateurs :
// admin.users.manage, interrogé seulement si détenu).
type Kind = "all" | "items" | "collections" | "users" | "docs";
const KIND_LABELS: Record<Kind, MessageKey> = {
  all: "commandPalette.kindAll",
  items: "commandPalette.kindItems",
  collections: "commandPalette.kindCollections",
  users: "commandPalette.kindUsers",
  docs: "commandPalette.kindDocs",
};
const SERVER_LIMIT = 5;

// Duplique volontairement la garde grossière de NewItemButton.tsx (privilège
// de création, pas la capacité etlEnabled du pipeline — le clic réel sur le
// bouton du DOM refait la vérification complète et n'ouvre le tiroir que si
// elle passe) : éviter un couplage direct à l'état interne de ce composant,
// hors périmètre de cette tâche.
const CREATE_PRIVILEGES = [
  "apps.manage",
  "maps.manage",
  "data.manage",
  "automation.manage",
] as const;

export function CommandPalette({
  open,
  onOpenChange,
  profile,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  profile: Profile;
}) {
  const navigate = useNavigate();
  const { onOpenItem } = useOpenItem();
  const meQuery = useMe();
  const privileges = useMemo(() => meQuery.data?.privileges ?? [], [meQuery.data]);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const [kind, setKind] = useState<Kind>("all");
  const inputRef = useRef<HTMLInputElement>(null);
  const listId = useId();

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIndex(0);
      setKind("all");
      // jsx-a11y/no-autofocus interdit l'attribut autoFocus (piège pour un
      // utilisateur clavier arrivant sur une page qui en abuse) — ici la
      // palette est un Dialog modal ouvert explicitement par l'utilisateur
      // (Ctrl/Cmd+K ou clic), le focus programmatique est le comportement
      // attendu d'une command palette, pas une surprise.
      inputRef.current?.focus();
    }
  }, [open]);

  const items = useMemo<CommandItem[]>(() => {
    const out: CommandItem[] = [];
    for (const { domain, state } of navigableDomains(profile)) {
      // j06-011 : un domaine verrouillé (grisé dans la barre) ne s'ouvre pas non plus ici.
      if (state === "locked") continue;
      out.push({
        id: `domain:${domain.id}`,
        label: t(domainLabelKey(domain, profile)),
        run: () => void navigate(DOMAIN_PATHS[domain.id]),
      });
    }
    if (CREATE_PRIVILEGES.some((p) => privileges.includes(p))) {
      out.push({
        id: "action:new-item",
        label: t("commandPalette.newItemAction"),
        run: () => document.getElementById("new-item-trigger")?.click(),
      });
    }
    for (const link of SETTINGS_LINKS) {
      if (link.privilege !== undefined && !holdsAnyPrivilege(privileges, link.privilege)) continue;
      out.push({
        id: `settings:${link.to}`,
        label: t(link.labelKey),
        run: () => void navigate(link.to),
      });
    }
    return out;
  }, [profile, privileges, navigate]);

  // AUD-119 : recherche d'items du catalogue (serveur, `can()` appliqué), débattue.
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const id = setTimeout(() => setDebounced(query.trim()), 250);
    return () => clearTimeout(id);
  }, [query]);
  const canSeeUsers = privileges.includes("admin.users.manage");
  const kinds: Kind[] = [
    "all",
    "items",
    "collections",
    ...(canSeeUsers ? ["users" as const] : []),
    "docs",
  ];
  const searching = open && debounced.length >= 2;
  const wants = (k: Kind) => kind === "all" || kind === k;
  const itemsQuery = useItems(
    { q: debounced, pageSize: SERVER_LIMIT },
    { enabled: searching && wants("items") },
  );
  const collectionsQuery = useCollectionsAdmin({
    q: debounced,
    limit: SERVER_LIMIT,
    enabled: searching && wants("collections"),
  });
  const usersQuery = useUsers(
    { page: 1, pageSize: SERVER_LIMIT, q: debounced },
    { enabled: searching && canSeeUsers && wants("users") },
  );
  // AUD-119 : à saisie vide, les derniers items ouverts (relus à chaque ouverture).
  const recents = useMemo<CommandItem[]>(
    () =>
      open
        ? readRecentItems().map((r) => ({
            id: `recent:${r.pk}`,
            label: r.title,
            run: () => onOpenItem(r.pk, r.type),
          }))
        : [],
    [open, onOpenItem],
  );
  const sections = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const fresh = debounced.length >= 2 && debounced === query.trim();
    const local = items.filter((i) => i.label.toLowerCase().includes(needle));
    const docs: CommandItem[] = GUIDE_FILES.map((file) => ({
      id: `doc:${file}`,
      label: t(guideTitleKey(file) as MessageKey),
      run: () => void window.open(guideUrl(file), "_blank", "noopener,noreferrer"),
    })).filter((d) => d.label.toLowerCase().includes(needle));
    const found: CommandItem[] = fresh
      ? (itemsQuery.data?.items ?? []).map((it) => ({
          id: `item:${it.pk}`,
          label: it.title,
          run: () => onOpenItem(it.pk, it.resourceType, it),
        }))
      : [];
    const collections: CommandItem[] = fresh
      ? (collectionsQuery.data ?? []).map((c) => ({
          id: `collection:${c.id}`,
          label: c.title,
          run: () => void navigate(`/public/datasets/${encodeURIComponent(c.id)}`),
        }))
      : [];
    const users: CommandItem[] = fresh
      ? (usersQuery.data?.users ?? []).map((u) => ({
          id: `user:${u.id}`,
          label: u.username,
          run: () => void navigate(`/admin/users?q=${encodeURIComponent(u.username)}`),
        }))
      : [];
    const empty = needle === "";
    const all: { kind: Kind; label: MessageKey; entries: CommandItem[] }[] = [
      { kind: "all", label: "commandPalette.groupActions", entries: local },
      { kind: "items", label: KIND_LABELS.items, entries: empty ? recents : found },
      { kind: "collections", label: KIND_LABELS.collections, entries: collections },
      { kind: "users", label: KIND_LABELS.users, entries: users },
      // À saisie vide, la documentation ne s'affiche que filtrée explicitement.
      { kind: "docs", label: KIND_LABELS.docs, entries: empty && kind === "all" ? [] : docs },
    ];
    return all.filter((sec) => (kind === "all" || sec.kind === kind) && sec.entries.length > 0);
  }, [
    items,
    recents,
    query,
    debounced,
    kind,
    itemsQuery.data,
    collectionsQuery.data,
    usersQuery.data,
    onOpenItem,
    navigate,
  ]);
  const filtered = sections.flatMap((sec) => sec.entries);

  function commit(item: CommandItem) {
    item.run();
    onOpenChange(false);
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={t("commandPalette.title")}>
      <Input
        ref={inputRef}
        role="combobox"
        aria-label={t("commandPalette.searchAria")}
        aria-expanded={open}
        aria-controls={listId}
        aria-activedescendant={filtered[activeIndex] ? `${listId}-${activeIndex}` : undefined}
        autoComplete="off"
        value={query}
        onChange={(e) => {
          setQuery(e.target.value);
          setActiveIndex(0);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActiveIndex((i) => Math.min(i + 1, filtered.length - 1));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActiveIndex((i) => Math.max(i - 1, 0));
          } else if (e.key === "Enter") {
            e.preventDefault();
            if (filtered[activeIndex]) commit(filtered[activeIndex]);
          } else if (e.key === "Escape") {
            onOpenChange(false);
          }
        }}
      />
      <div
        role="group"
        aria-label={t("commandPalette.filterLabel")}
        className="mt-2 flex flex-wrap gap-1"
      >
        {kinds.map((k) => (
          <Button
            key={k}
            type="button"
            size="sm"
            variant={kind === k ? "default" : "outline"}
            aria-pressed={kind === k}
            onClick={() => {
              setKind(k);
              setActiveIndex(0);
              inputRef.current?.focus();
            }}
          >
            {t(KIND_LABELS[k])}
          </Button>
        ))}
      </div>
      <ul
        id={listId}
        role="listbox"
        aria-label={t("commandPalette.title")}
        className="mt-2 flex max-h-[min(20rem,40dvh)] flex-col gap-0.5 overflow-y-auto"
      >
        {sections.map((sec) => {
          const offset = filtered.indexOf(sec.entries[0]);
          return (
            <li key={sec.kind} role="group" aria-label={t(sec.label)}>
              <p aria-hidden className="px-2 pt-1 text-xs font-medium text-ink-2">
                {t(sec.label)}
              </p>
              <ul role="none">
                {sec.entries.map((item, i) => {
                  const index = offset + i;
                  return (
                    <li key={item.id} role="none">
                      <button
                        type="button"
                        id={`${listId}-${index}`}
                        role="option"
                        aria-selected={index === activeIndex}
                        onClick={() => commit(item)}
                        className={
                          index === activeIndex
                            ? "w-full rounded-md bg-sunken px-2 py-1.5 text-left text-sm text-ink"
                            : "w-full rounded-md px-2 py-1.5 text-left text-sm text-ink hover:bg-sunken"
                        }
                      >
                        {item.label}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </li>
          );
        })}
      </ul>
      {filtered.length === 0 && (
        <p role="status" className="mt-2 px-2 py-1.5 text-sm text-ink-2">
          {t("commandPalette.empty")}
        </p>
      )}
    </Dialog>
  );
}
