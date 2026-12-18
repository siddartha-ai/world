import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";
import { useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { sortRows, type SortDirection, type SortValue } from "@/lib/sort";
import { cn } from "@/lib/utils";
import { Skeleton } from "./skeleton";
import { EmptyState } from "./states";

export type { SortDirection, SortValue };
export interface SortState {
  columnId: string;
  direction: SortDirection;
}

export interface DataTableColumn<Row> {
  /** Stable key, also used in SortState. */
  id: string;
  /** Header text. Always required so the column has an accessible name. */
  header: string;
  /** Hide the header text visually (icon or action columns); it stays readable. */
  headerHidden?: boolean;
  cell: (row: Row) => ReactNode;
  /** Makes the column sortable. Return null/undefined for missing values (sorted last). */
  sortValue?: (row: Row) => SortValue;
  /** Right-aligns and uses tabular monospace figures. */
  numeric?: boolean;
  align?: "start" | "center" | "end";
  /** CSS width, e.g. "8rem" or "20%". */
  width?: string;
  /** Hide the column below a breakpoint on narrow screens. */
  hideBelow?: "sm" | "md" | "lg";
}

export interface DataTableProps<Row> {
  /** Names the table for assistive technology. Shown only if captionVisible. */
  caption: string;
  captionVisible?: boolean;
  columns: readonly DataTableColumn<Row>[];
  rows: readonly Row[];
  getRowId: (row: Row) => string;
  /** Shows skeleton rows and marks the table busy. Rows are ignored while loading. */
  loading?: boolean;
  /** An ErrorState (or other node) shown instead of rows. */
  error?: ReactNode;
  /** Shown when there are no rows. Defaults to a plain "No records" EmptyState. */
  emptyState?: ReactNode;
  /** Controlled sort. Pair with onSortChange. */
  sort?: SortState | null;
  defaultSort?: SortState | null;
  onSortChange?: (sort: SortState | null) => void;
  /** The caller has already sorted `rows` (server-side sorting). */
  manualSort?: boolean;
  /**
   * Makes rows keyboard and pointer activatable: Arrow Up/Down, Home and End
   * move between rows, Enter or Space activates.
   */
  onRowActivate?: (row: Row) => void;
  /** The row currently shown elsewhere (a detail drawer, a selected globe point). */
  activeRowId?: string | null;
  density?: "compact" | "comfortable";
  skeletonRows?: number;
  className?: string;
}

const hideBelowClass = {
  sm: "hidden sm:table-cell",
  md: "hidden md:table-cell",
  lg: "hidden lg:table-cell",
} as const;

const alignClass = {
  start: "text-left",
  center: "text-center",
  end: "text-right",
} as const;

function nextSort(current: SortState | null, columnId: string): SortState | null {
  if (current?.columnId !== columnId) return { columnId, direction: "asc" };
  return current.direction === "asc" ? { columnId, direction: "desc" } : null;
}

/**
 * A dense, accessible table for real records. Sticky header, sortable
 * columns, optional keyboard row activation, responsive column hiding and
 * horizontal scrolling. It renders loading, empty and error states itself
 * so callers never fall back to placeholder rows.
 */
export function DataTable<Row>({
  caption,
  captionVisible = false,
  columns,
  rows,
  getRowId,
  loading = false,
  error,
  emptyState,
  sort: controlledSort,
  defaultSort = null,
  onSortChange,
  manualSort = false,
  onRowActivate,
  activeRowId = null,
  density = "compact",
  skeletonRows = 6,
  className,
}: DataTableProps<Row>) {
  const [uncontrolledSort, setUncontrolledSort] = useState<SortState | null>(defaultSort);
  const sort = controlledSort === undefined ? uncontrolledSort : controlledSort;
  const [focusedRowId, setFocusedRowId] = useState<string | null>(null);
  const bodyRef = useRef<HTMLTableSectionElement>(null);

  const sortedRows = useMemo(() => {
    if (manualSort || !sort) return rows;
    const column = columns.find((candidate) => candidate.id === sort.columnId);
    if (!column?.sortValue) return rows;
    return sortRows(rows, column.sortValue, sort.direction);
  }, [rows, columns, sort, manualSort]);

  const interactive = onRowActivate !== undefined;
  const rowIds = sortedRows.map(getRowId);
  const tabStopId =
    [focusedRowId, activeRowId].find((id) => id !== null && rowIds.includes(id)) ?? rowIds[0];

  function changeSort(columnId: string) {
    const next = nextSort(sort, columnId);
    if (controlledSort === undefined) setUncontrolledSort(next);
    onSortChange?.(next);
  }

  function focusRowAt(index: number) {
    const rowElements = bodyRef.current?.querySelectorAll<HTMLTableRowElement>("tr[data-row-id]");
    if (!rowElements || rowElements.length === 0) return;
    const clamped = Math.max(0, Math.min(index, rowElements.length - 1));
    rowElements[clamped]?.focus();
  }

  function handleRowKeyDown(event: KeyboardEvent<HTMLTableRowElement>, row: Row, index: number) {
    if (event.target !== event.currentTarget) return; // keys inside a cell's own controls
    switch (event.key) {
      case "ArrowDown":
        event.preventDefault();
        focusRowAt(index + 1);
        break;
      case "ArrowUp":
        event.preventDefault();
        focusRowAt(index - 1);
        break;
      case "Home":
        event.preventDefault();
        focusRowAt(0);
        break;
      case "End":
        event.preventDefault();
        focusRowAt(rowIds.length - 1);
        break;
      case "Enter":
      case " ":
        event.preventDefault();
        onRowActivate?.(row);
        break;
      default:
        break;
    }
  }

  const cellPadding = density === "compact" ? "h-8 px-3 py-1" : "h-10 px-3 py-2";
  const showBodyState = loading || error !== undefined || sortedRows.length === 0;

  function columnClasses(column: DataTableColumn<Row>) {
    return cn(
      alignClass[column.align ?? (column.numeric ? "end" : "start")],
      column.hideBelow ? hideBelowClass[column.hideBelow] : undefined,
    );
  }

  return (
    <div
      className={cn(
        "relative min-w-0 overflow-auto rounded-md border border-border-subtle bg-surface-1",
        className,
      )}
    >
      <table aria-busy={loading || undefined} className="w-full border-collapse text-sm">
        <caption
          className={cn(
            captionVisible
              ? "border-b border-border-subtle px-3 py-2 text-left type-title text-foreground"
              : "sr-only",
          )}
        >
          {caption}
        </caption>
        <thead className="sticky top-0 z-10 bg-surface-2">
          <tr>
            {columns.map((column) => {
              const sorted = sort?.columnId === column.id ? sort.direction : undefined;
              const SortIcon =
                sorted === "asc" ? ArrowUp : sorted === "desc" ? ArrowDown : ChevronsUpDown;
              return (
                <th
                  key={column.id}
                  scope="col"
                  style={column.width ? { width: column.width } : undefined}
                  aria-sort={
                    column.sortValue
                      ? sorted === "asc"
                        ? "ascending"
                        : sorted === "desc"
                          ? "descending"
                          : "none"
                      : undefined
                  }
                  className={cn(
                    "h-8 border-b border-border px-3 type-label whitespace-nowrap text-foreground-subtle",
                    columnClasses(column),
                  )}
                >
                  {column.sortValue ? (
                    <button
                      type="button"
                      onClick={() => {
                        changeSort(column.id);
                      }}
                      className={cn(
                        "-mx-1 inline-flex items-center gap-1 rounded-xs px-1 uppercase hover:text-foreground focus-visible:focus-ring",
                        sorted && "text-foreground",
                        (column.align ?? (column.numeric ? "end" : "start")) === "end" &&
                          "flex-row-reverse",
                      )}
                    >
                      <span className={cn(column.headerHidden && "sr-only")}>{column.header}</span>
                      <SortIcon
                        aria-hidden="true"
                        className={cn("size-3", !sorted && "opacity-50")}
                      />
                    </button>
                  ) : (
                    <span className={cn(column.headerHidden && "sr-only")}>{column.header}</span>
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody ref={bodyRef}>
          {loading ? (
            Array.from({ length: skeletonRows }, (_, rowIndex) => (
              <tr key={`skeleton-${String(rowIndex)}`} className="border-b border-border-subtle">
                {columns.map((column) => (
                  <td key={column.id} className={cn(cellPadding, columnClasses(column))}>
                    <Skeleton className={cn("h-3", column.numeric ? "ml-auto w-12" : "w-4/5")} />
                  </td>
                ))}
              </tr>
            ))
          ) : showBodyState ? (
            <tr>
              <td colSpan={columns.length} className="p-0">
                {error ?? emptyState ?? <EmptyState title="No records" density="compact" />}
              </td>
            </tr>
          ) : (
            sortedRows.map((row, index) => {
              const id = getRowId(row);
              const active = activeRowId === id;
              return (
                <tr
                  key={id}
                  data-row-id={id}
                  tabIndex={interactive ? (id === tabStopId ? 0 : -1) : undefined}
                  aria-current={active || undefined}
                  onClick={
                    interactive
                      ? () => {
                          onRowActivate(row);
                        }
                      : undefined
                  }
                  onFocus={
                    interactive
                      ? (event) => {
                          if (event.target === event.currentTarget) setFocusedRowId(id);
                        }
                      : undefined
                  }
                  onKeyDown={
                    interactive
                      ? (event) => {
                          handleRowKeyDown(event, row, index);
                        }
                      : undefined
                  }
                  className={cn(
                    "border-b border-border-subtle last:border-b-0",
                    interactive &&
                      "cursor-pointer hover:bg-surface-2 focus-visible:bg-surface-2 focus-visible:outline-2 focus-visible:-outline-offset-2",
                    active &&
                      "bg-accent-subtle/60 shadow-[inset_2px_0_0_var(--accent)] hover:bg-accent-subtle/60",
                  )}
                >
                  {columns.map((column) => (
                    <td
                      key={column.id}
                      className={cn(
                        cellPadding,
                        "align-middle text-foreground",
                        column.numeric && "type-data",
                        columnClasses(column),
                      )}
                    >
                      {column.cell(row)}
                    </td>
                  ))}
                </tr>
              );
            })
          )}
        </tbody>
      </table>
      {loading ? (
        <span role="status" className="sr-only">
          Loading {caption}
        </span>
      ) : null}
    </div>
  );
}
