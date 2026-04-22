import http from "k6/http";
import { check, sleep } from "k6";
import { randomItem } from "https://jslib.k6.io/k6-utils/1.4.0/index.js";

const BASE = __ENV.API_BASE || "http://localhost:8000";

const QUERIES = [
  "software companies",
  "tech companies in california",
  "healthcare",
  "fintech",
  "enterprise biotech",
  "ai",
  "cybersecurity",
  "ecommerce",
];

const FILTERS = [
  { industry: "software", country: "us" },
  { industry: "information technology and services", country: "in" },
  { industry: "financial services", country: "gb" },
  { industry: "healthcare", country: "de" },
  { industry: "automotive", country: "jp" },
];

export const options = {
  scenarios: {
    search_full_text: {
      executor: "constant-arrival-rate",
      rate: 60,
      timeUnit: "1s",
      duration: __ENV.DURATION || "2m",
      preAllocatedVUs: 60,
      maxVUs: 200,
      exec: "searchFullText",
      tags: { scenario: "search" },
    },
    filter_only: {
      executor: "constant-arrival-rate",
      rate: 60,
      timeUnit: "1s",
      duration: __ENV.DURATION || "2m",
      preAllocatedVUs: 60,
      maxVUs: 200,
      exec: "filterOnly",
      tags: { scenario: "filter" },
    },
  },
  thresholds: {
    "http_req_failed": ["rate<0.01"],
    "http_req_duration{scenario:search}": ["p(95)<300"],
    "http_req_duration{scenario:filter}": ["p(95)<200"],
  },
};

export function searchFullText() {
  const q = randomItem(QUERIES);
  const res = http.get(`${BASE}/search?q=${encodeURIComponent(q)}&page_size=20`);
  check(res, { "200 OK": (r) => r.status === 200 });
  sleep(0.1);
}

export function filterOnly() {
  const f = randomItem(FILTERS);
  const params = new URLSearchParams({ industry: f.industry, country: f.country, page_size: "20" });
  const res = http.get(`${BASE}/search?${params.toString()}`);
  check(res, { "200 OK": (r) => r.status === 200 });
  sleep(0.1);
}
