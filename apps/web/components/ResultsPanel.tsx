"use client";

import type { SearchFilters, SearchResponse } from "@/lib/types";
import { CompanyCard } from "./CompanyCard";

type Props = {
  filters: SearchFilters;
  response: SearchResponse | null;
  loading: boolean;
  error: string | null;
  onChange: (next: Partial<SearchFilters>) => void;
  onTag: (id: string) => void;
};

export function ResultsPanel({ filters, response, loading, error, onChange, onTag }: Props) {
  const total = response?.total ?? 0;
  const pageCount = response ? Math.max(1, Math.ceil(total / filters.page_size)) : 1;
  const go = (p: number) => onChange({ page: Math.min(Math.max(1, p), pageCount) });

  return (
    <section className="flex-1 p-5 space-y-4">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div>
          <h2 className="text-xl font-semibold">Search Results</h2>
          <p className="text-sm text-slate-500">
            {loading
              ? "Searching…"
              : response
                ? `${total.toLocaleString()} found · took ${response.took_ms}ms · indices ${response.indices_queried.join(", ")}`
                : "Type a query or apply filters to search."}
            {response?.structured?.expanded_terms?.length ? (
              <span className="ml-2 text-xs text-slate-400">
                expanded: {response.structured.expanded_terms.slice(0, 5).join(", ")}
              </span>
            ) : null}
          </p>
        </div>

        <div className="flex items-center gap-2 text-sm">
          <label className="text-slate-500">Sort by</label>
          <select
            className="rounded-md border border-slate-300 px-2 py-1"
            value={filters.sort_by}
            onChange={(e) => onChange({ sort_by: e.target.value as SearchFilters["sort_by"], page: 1 })}
          >
            <option value="relevance">Relevance</option>
            <option value="name">Name</option>
            <option value="size">Size</option>
            <option value="founded">Founded</option>
          </select>
          <select
            className="rounded-md border border-slate-300 px-2 py-1"
            value={filters.sort_order}
            onChange={(e) => onChange({ sort_order: e.target.value as SearchFilters["sort_order"], page: 1 })}
          >
            <option value="desc">Desc</option>
            <option value="asc">Asc</option>
          </select>
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-red-300 bg-red-50 text-red-700 p-3 text-sm">{error}</div>
      )}

      <div className="space-y-3">
        {response?.results.map((c) => (
          <CompanyCard key={c.id} c={c} onTag={onTag} />
        ))}
        {!loading && response && response.results.length === 0 && (
          <p className="text-sm text-slate-400 italic">No results. Try broadening your filters.</p>
        )}
      </div>

      {response && total > filters.page_size && (
        <nav className="flex items-center justify-between text-sm pt-3">
          <button
            type="button"
            disabled={filters.page <= 1}
            onClick={() => go(filters.page - 1)}
            className="rounded-md border px-3 py-1 disabled:opacity-40"
          >
            Previous
          </button>
          <span>
            Page {filters.page} of {pageCount}
          </span>
          <button
            type="button"
            disabled={filters.page >= pageCount}
            onClick={() => go(filters.page + 1)}
            className="rounded-md border px-3 py-1 disabled:opacity-40"
          >
            Next
          </button>
        </nav>
      )}
    </section>
  );
}
