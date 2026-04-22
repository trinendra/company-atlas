import type { CompanyResult } from "@/lib/types";

export function CompanyCard({ c, onTag }: { c: CompanyResult; onTag: (id: string) => void }) {
  const loc = [c.locality.city, c.locality.region, c.locality.country_text].filter(Boolean).join(", ");
  return (
    <article className="rounded-lg border bg-white p-4 shadow-sm flex gap-4">
      <div className="flex-1 min-w-0">
        <div className="flex items-baseline gap-2">
          <h3 className="text-base font-semibold truncate capitalize">{c.name}</h3>
          {c.domain && (
            <a href={`https://${c.domain}`} target="_blank" rel="noreferrer" className="text-xs text-slate-500 hover:underline">
              {c.domain}
            </a>
          )}
        </div>
        <dl className="mt-1 grid grid-cols-1 md:grid-cols-2 text-sm gap-x-6 gap-y-0.5 text-slate-600">
          <div><span className="text-slate-400">Industry:</span> <span className="capitalize">{c.industry ?? "—"}</span></div>
          <div><span className="text-slate-400">Location:</span> <span className="capitalize">{loc || "—"}</span></div>
          <div>
            <span className="text-slate-400">Founded:</span> {c.year_founded ?? "—"}
            <span className="mx-2 text-slate-300">|</span>
            <span className="text-slate-400">Size:</span> {c.size_range ?? "—"}
          </div>
          <div><span className="text-slate-400">Employees:</span> {c.current_employee_estimate?.toLocaleString() ?? "—"}</div>
        </dl>
        {c.tags.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1">
            {c.tags.map((t) => (
              <span key={t} className="rounded-full bg-slate-200 text-slate-700 text-xs px-2 py-0.5">#{t}</span>
            ))}
          </div>
        )}
      </div>
      <div className="shrink-0 text-right space-y-2">
        <div className="text-xs text-slate-400">score</div>
        <div className="text-xs font-mono">{c.score.toFixed(4)}</div>
        <button
          type="button"
          className="rounded-md border px-2 py-1 text-xs hover:bg-slate-100"
          onClick={() => onTag(c.id)}
        >
          + tag
        </button>
      </div>
    </article>
  );
}
