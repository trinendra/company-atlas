"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { FilterPanel } from "@/components/FilterPanel";
import { ResultsPanel } from "@/components/ResultsPanel";
import { addTag, searchCompanies } from "@/lib/api";
import { EMPTY_FILTERS, type SearchFilters, type SearchResponse } from "@/lib/types";

const USER_ID_KEY = "ca_user_id";

function useUserId(): string {
  const [uid, setUid] = useState("anon");
  useEffect(() => {
    if (typeof window === "undefined") return;
    let stored = localStorage.getItem(USER_ID_KEY);
    if (!stored) {
      stored = `u_${Math.random().toString(36).slice(2, 10)}`;
      localStorage.setItem(USER_ID_KEY, stored);
    }
    setUid(stored);
  }, []);
  return uid;
}

export default function Home() {
  const [filters, setFilters] = useState<SearchFilters>(EMPTY_FILTERS);
  const [response, setResponse] = useState<SearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const userId = useUserId();
  const aborter = useRef<AbortController | null>(null);

  const onChange = useCallback(
    (next: Partial<SearchFilters>) => setFilters((prev) => ({ ...prev, ...next })),
    [],
  );

  const onClear = useCallback(() => setFilters(EMPTY_FILTERS), []);

  const runSearch = useCallback(async () => {
    aborter.current?.abort();
    const controller = new AbortController();
    aborter.current = controller;
    setLoading(true);
    setError(null);
    try {
      const r = await searchCompanies(filters, userId, controller.signal);
      setResponse(r);
    } catch (err) {
      if ((err as { name?: string }).name === "AbortError") return;
      setError((err as Error).message);
    } finally {
      if (aborter.current === controller) setLoading(false);
    }
  }, [filters, userId]);

  useEffect(() => {
    const t = setTimeout(runSearch, 250);
    return () => clearTimeout(t);
  }, [runSearch]);

  const onTag = useCallback(
    async (companyId: string) => {
      const tag = window.prompt("Tag name?");
      if (!tag) return;
      try {
        await addTag(tag.trim().toLowerCase(), [companyId], userId);
        runSearch();
      } catch (err) {
        alert((err as Error).message);
      }
    },
    [runSearch, userId],
  );

  const facets = useMemo(() => response?.facets ?? null, [response]);

  return (
    <main className="min-h-screen">
      <header className="border-b bg-white px-5 py-3 flex items-baseline gap-4">
        <h1 className="text-lg font-bold">Company Atlas</h1>
        <p className="text-xs text-slate-500">Multi-country company search · hybrid BM25 + semantic</p>
        <span className="ml-auto text-xs text-slate-400">user: {userId}</span>
      </header>
      <div className="flex flex-col lg:flex-row">
        <FilterPanel filters={filters} facets={facets} onChange={onChange} onClear={onClear} />
        <ResultsPanel
          filters={filters}
          response={response}
          loading={loading}
          error={error}
          onChange={onChange}
          onTag={onTag}
        />
      </div>
    </main>
  );
}
