import { DataTable, type DataTableColumn } from "@/components/ui/data-table";
import { SeverityBadge } from "@/components/severity";
import { CategoryBadge, formatCoordinates } from "@/features/events";
import { formatShortDateTime } from "@/lib/format";
import { SEVERITY_RANK } from "@/lib/severity";
import type { ReactNode } from "react";
import type { EventPoint } from "./markers";

interface EventListViewProps {
  points: readonly EventPoint[];
  categoryName: (slug: string) => string;
  selectedId: string | null;
  onSelect: (id: string) => void;
  loading: boolean;
  error?: ReactNode;
  emptyState: ReactNode;
}

/** The globe's events as a table: the non-WebGL, keyboard and screen-reader view. */
export function EventListView({
  points,
  categoryName,
  selectedId,
  onSelect,
  loading,
  error,
  emptyState,
}: EventListViewProps) {
  const columns: DataTableColumn<EventPoint>[] = [
    {
      id: "time",
      header: "Occurred",
      cell: (p) => <span className="type-data">{formatShortDateTime(p.occurredAt)}</span>,
      sortValue: (p) => p.occurredAt,
      width: "8rem",
    },
    {
      id: "title",
      header: "Event",
      cell: (p) => <span className="line-clamp-2 break-words text-foreground">{p.title}</span>,
      sortValue: (p) => p.title.toLowerCase(),
      width: "45%",
    },
    {
      id: "category",
      header: "Category",
      cell: (p) => <CategoryBadge slug={p.category} name={categoryName(p.category)} />,
      sortValue: (p) => categoryName(p.category),
      hideBelow: "md",
    },
    {
      id: "severity",
      header: "Severity",
      cell: (p) => <SeverityBadge level={p.severity} compact />,
      sortValue: (p) => SEVERITY_RANK[p.severity],
    },
    {
      id: "place",
      header: "Location",
      cell: (p) => (
        <span className="flex flex-col">
          {p.placeName ? <span className="line-clamp-2">{p.placeName}</span> : null}
          <span className="type-data text-foreground-subtle max-2xl:hidden">
            {formatCoordinates(p.lat, p.lon)}
          </span>
        </span>
      ),
      hideBelow: "lg",
    },
  ];
  return (
    <DataTable
      caption="Events on the globe"
      columns={columns}
      rows={points}
      getRowId={(p) => p.id}
      loading={loading}
      error={error}
      emptyState={emptyState}
      defaultSort={{ columnId: "time", direction: "desc" }}
      onRowActivate={(p) => {
        onSelect(p.id);
      }}
      activeRowId={selectedId}
      className="rounded-none border-0"
    />
  );
}
