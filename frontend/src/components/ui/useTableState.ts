import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router";

export interface TableState {
  page: number;
  pageSize: number;
  q: string;
  /** DRF style: "name" or "-created_at". */
  ordering: string;
  filters: Record<string, string>;
}

export interface TableControls extends TableState {
  /** Ready to pass to api.list. */
  params: Record<string, string | number>;
  set: (patch: Partial<TableState>) => void;
}

/** Pagination, search, sorting and filters kept in the URL so views can be shared and restored. */
export function useTableState({ filterKeys = [], defaultOrdering = "", pageSize = 50 }: {
  filterKeys?: readonly string[];
  defaultOrdering?: string;
  pageSize?: number;
} = {}): TableControls {
  const [search, setSearch] = useSearchParams();
  const keys = filterKeys.join(",");
  const state = useMemo<TableState>(() => {
    const filters: Record<string, string> = {};
    for (const k of keys.split(",").filter(Boolean)) {
      const v = search.get(k);
      if (v) filters[k] = v;
    }
    return {
      page: Math.max(1, Number(search.get("page")) || 1),
      pageSize: Number(search.get("page_size")) || pageSize,
      q: search.get("q") ?? "",
      ordering: search.get("ordering") ?? defaultOrdering,
      filters,
    };
  }, [search, keys, pageSize, defaultOrdering]);

  const set = useCallback((patch: Partial<TableState>) => {
    setSearch((prev) => {
      const next = new URLSearchParams(prev);
      const put = (k: string, v: string | undefined) => (v ? next.set(k, v) : next.delete(k));
      if (patch.q !== undefined) put("q", patch.q);
      if (patch.ordering !== undefined) put("ordering", patch.ordering);
      if (patch.pageSize !== undefined) put("page_size", String(patch.pageSize));
      if (patch.filters) for (const k of keys.split(",").filter(Boolean)) put(k, patch.filters[k]);
      // Any change to what is listed goes back to the first page.
      put("page", patch.page && patch.page > 1 ? String(patch.page) : undefined);
      return next;
    }, { replace: true });
  }, [setSearch, keys]);

  const params = useMemo(() => ({
    page: state.page,
    page_size: state.pageSize,
    ...(state.q ? { q: state.q } : {}),
    ...(state.ordering ? { ordering: state.ordering } : {}),
    ...state.filters,
  }), [state]);

  return { ...state, params, set };
}
