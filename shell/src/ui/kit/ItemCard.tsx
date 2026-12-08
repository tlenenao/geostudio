// SPDX-License-Identifier: Apache-2.0
import type { Item, ResourceType } from "../../api/types";
import { RESOURCE_TYPE_LABELS } from "../../api/resourceTypes";
import { Badge } from "./Badge";
import { Button } from "./Button";
import { Panel } from "./Panel";
import { t } from "../../i18n";
import "../../i18n/domains/misc";

export function ItemCard({
  item,
  onOpen,
  onIntent,
  actions,
}: {
  item: Item;
  onOpen: (pk: string, type: ResourceType, item?: Item) => void;
  onIntent?: (pk: string, type: ResourceType, item?: Item) => void;
  actions?: React.ReactNode;
}) {
  return (
    <Panel className="flex flex-col gap-2">
      <div className="flex items-start justify-between">
        <span className="w-fit rounded bg-sunken px-2 py-0.5 text-xs uppercase text-ink-2">
          {RESOURCE_TYPE_LABELS[item.resourceType]}
        </span>
        {actions}
      </div>
      {item.thumbnailUrl && (
        <img
          src={item.thumbnailUrl}
          alt={item.title}
          loading="lazy"
          decoding="async"
          width={320}
          height={96}
          className="h-24 w-full rounded object-cover"
        />
      )}
      <h3 className="text-base font-semibold text-ink">{item.title}</h3>
      {item.contentStatus === "authoritative" && (
        <Badge variant="ok" className="w-fit">
          {t("catalog.statusAuthoritative")}
        </Badge>
      )}
      {item.contentStatus === "deprecated" && (
        <Badge variant="warn" className="w-fit">
          {t("catalog.statusDeprecated")}
        </Badge>
      )}
      <p className="line-clamp-2 text-sm text-ink-2">{item.abstract}</p>
      <Button
        size="sm"
        className="mt-2 w-fit"
        aria-label={t("itemCard.openFor", { title: item.title })}
        onPointerEnter={() => onIntent?.(item.pk, item.resourceType, item)}
        onFocus={() => onIntent?.(item.pk, item.resourceType, item)}
        onClick={() => onOpen(item.pk, item.resourceType, item)}
      >
        {t("itemCard.open")}
      </Button>
    </Panel>
  );
}
