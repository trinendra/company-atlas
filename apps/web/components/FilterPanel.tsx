"use client";

import clsx from "clsx";
import type { Facets, SearchFilters } from "@/lib/types";

type Props = {
  filters: SearchFilters;
  facets: Facets | null;
  onChange: (next: Partial<SearchFilters>) => void;
  onClear: () => void;
};

const SIZE_OPTIONS = [
  { label: "Tiny (1-10)", value: "1-10" },
  { label: "Small (11-50)", value: "11-50" },
  { label: "Small-Mid (51-200)", value: "51-200" },
  { label: "Mid (201-500)", value: "201-500" },
  { label: "Mid-Large (501-1000)", value: "501-1000" },
  { label: "Large (1001-5000)", value: "1001-5000" },
  { label: "Very Large (5001-10000)", value: "5001-10000" },
  { label: "Enterprise (10001+)", value: "10001+" },
];

function toggle(arr: string[], v: string): string[] {
  return arr.includes(v) ? arr.filter((x) => x !== v) : [...arr, v];
}

export function FilterPanel({ filters, facets, onChange, onClear }: Props) {
  return (
    <aside className="w-full lg:w-[320px] shrink-0 border-r bg-white px-4 py-5 space-y-6">
      <div>
        <label className="block text-xs font-semibold text-slate-500 mb-1 uppercase">Free-text search</label>
        <input
          className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-900"
          placeholder="e.g. tech companies in california"
          value={filters.q}
          onChange={(e) => onChange({ q: e.target.value, page: 1 })}
        />
      </div>

      <fieldset>
        <legend className="text-xs font-semibold text-slate-500 uppercase">Industry</legend>
        <div className="mt-2 space-y-1 max-h-56 overflow-auto">
          {(facets?.industries ?? []).map((b) => (
            <label key={b.value} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={filters.industries.includes(b.value)}
                onChange={() => onChange({ industries: toggle(filters.industries, b.value), page: 1 })}
              />
              <span className="truncate" title={b.value}>{b.value}</span>
              <span className="ml-auto text-xs text-slate-400">{b.count.toLocaleString()}</span>
            </label>
          ))}
          {facets?.industries?.length === 0 && (
            <p className="text-xs text-slate-400">No facets yet — run a search.</p>
          )}
        </div>
      </fieldset>

      <fieldset>
        <legend className="text-xs font-semibold text-slate-500 uppercase">Company size</legend>
        <div className="mt-2 space-y-1">
          {SIZE_OPTIONS.map((o) => (
            <label key={o.value} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={filters.size_ranges.includes(o.value)}
                onChange={() => onChange({ size_ranges: toggle(filters.size_ranges, o.value), page: 1 })}
              />
              <span>{o.label}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset>
        <legend className="text-xs font-semibold text-slate-500 uppercase">Location</legend>
        <div className="mt-2 space-y-2">
          <div>
            <label className="text-xs text-slate-500">Country codes (comma-separated)</label>
            <input
              className="w-full rounded-md border border-slate-300 px-3 py-1 text-sm"
              placeholder="e.g. us, in, de"
              value={filters.countries.join(", ")}
              onChange={(e) =>
                onChange({
                  countries: e.target.value
                    .split(",")
                    .map((s) => s.trim().toLowerCase())
                    .filter(Boolean),
                  page: 1,
                })
              }
            />
          </div>
          <div>
            <label className="text-xs text-slate-500">City</label>
            <input
              className="w-full rounded-md border border-slate-300 px-3 py-1 text-sm"
              placeholder="e.g. new york"
              value={filters.city}
              onChange={(e) => onChange({ city: e.target.value, page: 1 })}
            />
          </div>
        </div>
        {(facets?.countries ?? []).length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1 text-xs">
            {facets!.countries.slice(0, 8).map((b) => (
              <button
                key={b.value}
                type="button"
                className={clsx(
                  "rounded-full px-2 py-0.5 border",
                  filters.countries.includes(b.value) ? "bg-slate-900 text-white" : "bg-slate-100",
                )}
                onClick={() => onChange({ countries: toggle(filters.countries, b.value), page: 1 })}
              >
                {b.value} · {b.count.toLocaleString()}
              </button>
            ))}
          </div>
        )}
      </fieldset>

      <fieldset>
        <legend className="text-xs font-semibold text-slate-500 uppercase">Founding year</legend>
        <div className="mt-2 flex gap-2">
          <input
            type="number"
            min={1500}
            max={2100}
            className="w-1/2 rounded-md border border-slate-300 px-2 py-1 text-sm"
            placeholder="From"
            value={filters.founded_from ?? ""}
            onChange={(e) =>
              onChange({ founded_from: e.target.value ? Number(e.target.value) : null, page: 1 })
            }
          />
          <input
            type="number"
            min={1500}
            max={2100}
            className="w-1/2 rounded-md border border-slate-300 px-2 py-1 text-sm"
            placeholder="To"
            value={filters.founded_to ?? ""}
            onChange={(e) =>
              onChange({ founded_to: e.target.value ? Number(e.target.value) : null, page: 1 })
            }
          />
        </div>
      </fieldset>

      <fieldset>
        <legend className="text-xs font-semibold text-slate-500 uppercase">Tags</legend>
        <input
          className="mt-2 w-full rounded-md border border-slate-300 px-3 py-1 text-sm"
          placeholder="tag1, tag2"
          value={filters.tags.join(", ")}
          onChange={(e) =>
            onChange({ tags: e.target.value.split(",").map((s) => s.trim().toLowerCase()).filter(Boolean), page: 1 })
          }
        />
      </fieldset>

      <div className="flex gap-2 pt-2">
        <button
          type="button"
          onClick={onClear}
          className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm hover:bg-slate-100"
        >
          Clear all
        </button>
      </div>
    </aside>
  );
}
