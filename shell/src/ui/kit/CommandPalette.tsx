// SPDX-License-Identifier: Apache-2.0
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Dialog } from "./Dialog";
import { Input } from "./Input";
import { domainLabelKey, navigableDomains, type Profile } from "../../auth/capabilities";
import { DOMAIN_PATHS } from "../../shell/chrome/domainRoutes";
import { SETTINGS_LINKS } from "../../shell/chrome/SettingsNav";
import { holdsAnyPrivilege } from "../../auth/holdsAnyPrivilege";
import { useItems, useMe } from "../../api/hooks";
import { useOpenItem } from "../../shell/useOpenItem";
import { readRecentItems } from "../../shell/recentItems";
import { t } from "../../i18n";

type CommandItem = { id: string; label: string; run: () => void };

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
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listId = useId();

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIndex(0);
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
    const privileges = meQuery.data?.privileges ?? [];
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
  }, [profile, meQuery.data, navigate]);

  // AUD-119 : recherche d'items du catalogue (serveur, `can()` appliqué), débattue.
  const [debounced, setDebounced] = useState("");
  useEffect(() => {
    const id = setTimeout(() => setDebounced(query.trim()), 250);
    return () => clearTimeout(id);
  }, [query]);
  const itemsQuery = useItems(
    { q: debounced, pageSize: 5 },
    { enabled: open && debounced.length >= 2 },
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
  const filtered = useMemo(() => {
    const local = items.filter((i) => i.label.toLowerCase().includes(query.toLowerCase()));
    const found: CommandItem[] =
      debounced.length >= 2 && debounced === query.trim()
        ? (itemsQuery.data?.items ?? []).map((it) => ({
            id: `item:${it.pk}`,
            label: it.title,
            run: () => onOpenItem(it.pk, it.resourceType, it),
          }))
        : [];
    return query.trim() === "" ? [...recents, ...local] : [...local, ...found];
  }, [items, recents, query, debounced, itemsQuery.data, onOpenItem]);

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
      <ul
        id={listId}
        role="listbox"
        aria-label={t("commandPalette.title")}
        className="mt-2 flex max-h-80 flex-col gap-0.5 overflow-y-auto"
      >
        {filtered.map((item, index) => (
          <li key={item.id}>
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
        ))}
      </ul>
      {filtered.length === 0 && (
        <p role="status" className="mt-2 px-2 py-1.5 text-sm text-ink-2">
          {t("commandPalette.empty")}
        </p>
      )}
    </Dialog>
  );
}
