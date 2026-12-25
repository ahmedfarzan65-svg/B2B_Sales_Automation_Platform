import { ScrollEdges } from "./ScrollEdges";
/** Server-driven grid: sorting, search, filters, paging, column visibility, selection, virtual rows. */
import {
  flexRender, getCoreRowModel, useReactTable,
  type ColumnDef, type RowData, type RowSelectionState, type VisibilityState,
} from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, ChevronsUpDown, Columns3, Search } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";

import type { PageMeta } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatNumber, humanize } from "@/lib/format";
import { Button } from "./Button";
import { Checkbox, controlStyles } from "./Field";
import { Menu, MenuCheckItem, MenuLabel } from "./Menu";
import { EmptyState, ErrorState, Skeleton } from "./States";
import type { TableControls } from "./useTableState";

declare module "@tanstack/react-table" {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  interface ColumnMeta<TData extends RowData, TValue> {
    /** Server ordering field; makes the header sortable. */
    sortKey?: string;
    /** Name shown in the column menu when the header is not text. */
    label?: string;
    align?: "right";
    className?: string;
  }
}

export interface TableFilter {
  key: string;
  label: string;
  options: ReadonlyArray<{ value: string; label: string }>;
}

export interface DataTableProps<T> {
  label: string;
  columns: ColumnDef<T, unknown>[];
  rows: T[] | undefined;
  meta?: PageMeta;
  state: TableControls;
  getRowId: (row: T) => string;
  loading?: boolean;
  fetching?: boolean;
  error?: unknown;
  onRetry?: () => void;
  /** Omit to hide the search box. */
  searchPlaceholder?: string;
  filters?: TableFilter[];
  empty: { title: string; description?: ReactNode; action?: ReactNode };
  onRowClick?: (row: T) => void;
  /** Turns on checkboxes. Rendered when at least one row is selected. */
  bulkActions?: (ids: string[], clear: () => void) => ReactNode;
  toolbar?: ReactNode;
  /** Persists column visibility. */
  storageKey?: string;
}

const ROW = 44;
// Row actions stay in view while the other columns scroll. Not on phones, where they would cover the table.
const PINNED = "sm:sticky sm:right-0";
const VIRTUAL_FROM = 60;

export function DataTable<T>({ label, columns, rows, meta, state, getRowId, loading, fetching, error, onRetry,
  searchPlaceholder, filters = [], empty, onRowClick, bulkActions, toolbar, storageKey }: DataTableProps<T>) {
  const [visibility, setVisibility] = useState<VisibilityState>(() => readVisibility(storageKey));
  const [selection, setSelection] = useState<RowSelectionState>({});
  const scroller = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (storageKey) localStorage.setItem(`cols:${storageKey}`, JSON.stringify(visibility));
  }, [visibility, storageKey]);

  // Selection never silently carries over to rows the user can no longer see.
  const view = JSON.stringify(state.params);
  useEffect(() => setSelection({}), [view]);

  const table = useReactTable({
    data: rows ?? [],
    columns,
    getRowId,
    getCoreRowModel: getCoreRowModel(),
    manualPagination: true,
    manualSorting: true,
    enableRowSelection: Boolean(bulkActions),
    state: { columnVisibility: visibility, rowSelection: selection },
    onColumnVisibilityChange: setVisibility,
    onRowSelectionChange: setSelection,
  });

  const tableRows = table.getRowModel().rows;
  const virtual = tableRows.length > VIRTUAL_FROM;
  const virtualizer = useVirtualizer({
    count: tableRows.length,
    getScrollElement: () => scroller.current,
    estimateSize: () => ROW,
    overscan: 12,
    enabled: virtual,
  });
  const items = virtual ? virtualizer.getVirtualItems() : [];
  const shown = virtual ? items.map((i) => tableRows[i.index]!) : tableRows;
  const before = items[0]?.start ?? 0;
  const after = virtual ? virtualizer.getTotalSize() - (items.at(-1)?.end ?? 0) : 0;

  const selected = Object.keys(selection).filter((k) => selection[k]);
  const leaf = table.getVisibleLeafColumns();
  const span = leaf.length + (bulkActions ? 1 : 0);
  const narrowed = Boolean(state.q) || Object.keys(state.filters).length > 0;
  const hideable = table.getAllLeafColumns().filter((c) => c.getCanHide());

  return (
    <div className="min-w-0 rounded-panel border border-line bg-surface">
      <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
        {searchPlaceholder !== undefined && (
          <SearchBox value={state.q} placeholder={searchPlaceholder} onChange={(q) => state.set({ q })} />
        )}
        {filters.map((f) => (
          <select key={f.key} aria-label={f.label} value={state.filters[f.key] ?? ""}
            onChange={(e) => state.set({ filters: { ...state.filters, [f.key]: e.target.value } })}
            className={cn(controlStyles, "h-9 w-auto max-w-full")}>
            <option value="">{f.label}: any</option>
            {f.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        ))}
        <div className="ml-auto flex min-w-0 max-w-full flex-wrap items-center gap-2">
          {toolbar}
          {hideable.length > 0 && (
            <Menu trigger={<Button size="md"><Columns3 />Columns</Button>}>
              <MenuLabel>Show columns</MenuLabel>
              {hideable.map((c) => (
                <MenuCheckItem key={c.id} checked={c.getIsVisible()} onCheckedChange={(v) => c.toggleVisibility(Boolean(v))}>
                  {c.columnDef.meta?.label ?? (typeof c.columnDef.header === "string" ? c.columnDef.header : humanize(c.id))}
                </MenuCheckItem>
              ))}
            </Menu>
          )}
        </div>
      </div>

      {bulkActions && selected.length > 0 && (
        <div className="flex flex-wrap items-center gap-3 border-b border-line bg-accent-soft px-3 py-2">
          <span className="font-medium">{formatNumber(selected.length)} selected</span>
          {bulkActions(selected, () => setSelection({}))}
          <Button variant="link" size="sm" onClick={() => setSelection({})}>Clear selection</Button>
        </div>
      )}

      {error ? (
        <ErrorState error={error} onRetry={onRetry} />
      ) : (
        <ScrollEdges target={scroller} pinnedRight={leaf.some((c) => c.id === "actions")}>
        <div ref={scroller} className={cn("max-h-[65vh] overflow-auto", fetching && !loading && "opacity-70")}
          // Keyboard users must be able to scroll a wide or long table.
          // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
          tabIndex={0} role="region" aria-label={`${label} table`}>
          <table className="w-full border-collapse text-left" aria-busy={loading || fetching || undefined}>
            <caption className="sr-only">{label}</caption>
            <thead className="sticky top-0 z-10 bg-paper">
              <tr className="border-b border-line">
                {bulkActions && (
                  <th scope="col" className="w-10 px-3">
                    <Checkbox aria-label="Select all rows on this page"
                      checked={table.getIsAllRowsSelected() ? true : table.getIsSomeRowsSelected() ? "indeterminate" : false}
                      onCheckedChange={(v) => table.toggleAllRowsSelected(v === true)} />
                  </th>
                )}
                {table.getHeaderGroups()[0]?.headers.map((h) => {
                  const m = h.column.columnDef.meta;
                  const content = flexRender(h.column.columnDef.header, h.getContext());
                  const asc = state.ordering === m?.sortKey;
                  const desc = state.ordering === `-${m?.sortKey}`;
                  const Icon = asc ? ArrowUp : desc ? ArrowDown : ChevronsUpDown;
                  return (
                    <th key={h.id} scope="col" aria-sort={m?.sortKey ? (asc ? "ascending" : desc ? "descending" : "none") : undefined}
                      className={cn("h-9 whitespace-nowrap px-3 text-[13px] font-medium text-muted", m?.align === "right" && "text-right", m?.className, h.column.id === "actions" && PINNED, h.column.id === "actions" && "sm:bg-paper")}>
                      {m?.sortKey ? (
                        <button type="button" className="inline-flex items-center gap-1 hover:text-ink"
                          onClick={() => state.set({ ordering: asc ? `-${m.sortKey}` : m.sortKey })}>
                          {content}<Icon className="size-3.5" aria-hidden />
                        </button>
                      ) : content}
                    </th>
                  );
                })}
              </tr>
            </thead>
            {/* Not for virtual rows: they mount while scrolling, and scrolling should not animate. */}
            <tbody className={virtual || loading ? undefined : "rows-in"}>
              {loading ? (
                Array.from({ length: 8 }, (_, i) => (
                  <tr key={i} className="border-b border-line">
                    <td colSpan={span} className="h-11 px-3"><Skeleton className={i % 3 ? "w-3/4" : "w-full"} /></td>
                  </tr>
                ))
              ) : (
                <>
                  {before > 0 && <tr aria-hidden><td colSpan={span} style={{ height: before }} /></tr>}
                  {shown.map((row) => (
                    <tr key={row.id} onClick={onRowClick ? () => onRowClick(row.original) : undefined}
                      onKeyDown={onRowClick ? (e) => {
                        if (e.key === "Enter" && e.target === e.currentTarget) onRowClick(row.original);
                      } : undefined}
                      tabIndex={onRowClick ? 0 : undefined}
                      aria-selected={bulkActions ? row.getIsSelected() : undefined}
                      className={cn("border-b border-line last:border-b-0", onRowClick && "cursor-pointer hover:bg-paper focus-visible:-outline-offset-2", row.getIsSelected() && "bg-accent-soft")}>
                      {bulkActions && (
                        <td className="px-3" onClick={(e) => e.stopPropagation()}>
                          <Checkbox aria-label="Select row" checked={row.getIsSelected()}
                            onCheckedChange={(v) => row.toggleSelected(v === true)} />
                        </td>
                      )}
                      {row.getVisibleCells().map((cell) => (
                        <td key={cell.id}
                          // Anything the cell has to shorten stays readable on hover.
                          onMouseEnter={(e) => {
                            const td = e.currentTarget;
                            if (td.scrollWidth > td.clientWidth) td.title = td.textContent ?? "";
                          }}
                          className={cn("h-11 max-w-60 truncate px-3", cell.column.columnDef.meta?.align === "right" && "text-right", cell.column.columnDef.meta?.className,
                            cell.column.id === "actions" && cn(PINNED, "sm:bg-surface"))}>
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </td>
                      ))}
                    </tr>
                  ))}
                  {after > 0 && <tr aria-hidden><td colSpan={span} style={{ height: after }} /></tr>}
                </>
              )}
            </tbody>
          </table>
        </div>
        </ScrollEdges>
      )}

      {!error && !loading && tableRows.length === 0 && (
        narrowed ? (
          <EmptyState title="No matches" description="Nothing fits this search and these filters."
            action={<Button onClick={() => state.set({ q: "", filters: {} })}>Clear search and filters</Button>} />
        ) : <EmptyState {...empty} />
      )}

      {!error && meta && meta.total > 0 && (
        <nav aria-label={`${label} pages`} className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-3 py-2 text-[13px]">
          <p className="tabular text-muted" aria-live="polite">
            {formatNumber((meta.page - 1) * meta.page_size + 1)}–{formatNumber(Math.min(meta.page * meta.page_size, meta.total))} of {formatNumber(meta.total)}
          </p>
          <div className="flex items-center gap-2">
            <select aria-label="Rows per page" className={cn(controlStyles, "h-8 w-auto")} value={state.pageSize}
              onChange={(e) => state.set({ pageSize: Number(e.target.value) })}>
              {[25, 50, 100, 200].map((n) => <option key={n} value={n}>{n} rows</option>)}
            </select>
            <Button size="sm" aria-label="Previous page" disabled={meta.page <= 1} onClick={() => state.set({ page: meta.page - 1 })}>
              <ChevronLeft />
            </Button>
            <Button size="sm" aria-label="Next page" disabled={meta.page >= meta.pages} onClick={() => state.set({ page: meta.page + 1 })}>
              <ChevronRight />
            </Button>
          </div>
        </nav>
      )}
    </div>
  );
}

function readVisibility(key?: string): VisibilityState {
  if (!key) return {};
  try {
    return JSON.parse(localStorage.getItem(`cols:${key}`) ?? "{}") as VisibilityState;
  } catch {
    return {};
  }
}

function SearchBox({ value, placeholder, onChange }: {
  value: string;
  placeholder: string;
  onChange: (q: string) => void;
}) {
  const [text, setText] = useState(value);
  const [synced, setSynced] = useState(value);
  // Follow outside changes (clear button, back navigation) without an extra effect.
  if (value !== synced) {
    setSynced(value);
    setText(value);
  }
  const latest = useRef(onChange);
  useEffect(() => {
    latest.current = onChange;
  });
  useEffect(() => {
    if (text === value) return;
    const t = setTimeout(() => latest.current(text), 300);
    return () => clearTimeout(t);
  }, [text, value]);
  return (
    <div className="relative w-full sm:w-64">
      <Search className="pointer-events-none absolute left-2.5 top-2.5 size-4 text-muted" aria-hidden />
      <input type="search" aria-label={placeholder} placeholder={placeholder} value={text}
        onChange={(e) => setText(e.target.value)} className={cn(controlStyles, "h-9 pl-8")} />
    </div>
  );
}
