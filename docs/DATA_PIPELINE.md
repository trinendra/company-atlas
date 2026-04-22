# Data Pipeline

## Source

- [Free 7 Million Company Dataset](https://www.kaggle.com/datasets/peopledatalabssf/free-7-million-company-dataset)
- File: `companies_sorted.csv` (~1 GB, 7,173,439 rows)
- Columns: `,name,domain,year founded,industry,size range,locality,country,linkedin url,current employee estimate,total employee estimate`

Download the CSV and place it at the repo root (or anywhere; pass `CSV=/path/to/file make ingest-full`).

## Normalization rules (applied by `apps/ingest`)

| Raw column | Normalized field | Transform |
|------------|------------------|-----------|
| `name` | `name` | trim, lower preserved in `name.raw` |
| `domain` | `domain` | strip `www.`, lowercase |
| `year founded` | `year_founded` | float "1911.0" -> int 1911; empty -> null |
| `industry` | `industry` | trim, lowercase; empty -> "unknown" |
| `size range` | `size_range` | keyword ("10001+", "1001-5000", ...) |
| `locality` | `locality.city`, `locality.region`, `locality.country_text` | split by comma (up to 3 parts) |
| `country` | `country` | ISO-2 code via `apps/ingest/.../country_codes.py`; "united states" -> "us" |
| `linkedin url` | `linkedin_url` | trim |
| `current employee estimate` | `current_employee_estimate` | int |
| `total employee estimate` | `total_employee_estimate` | int |

## Routing

The ingest CLI routes each row by normalized country:

- Top 10 (`us`, `in`, `gb`, `de`, `fr`, `br`, `ar`, `jp`, `cn`, `ca`) -> `companies_{cc}` alias.
- Everything else -> `companies_row`.

## Running

```bash
make up                # boot ES + deps
make es-bootstrap      # apply templates / ILM / aliases
make ingest-sample     # ~100k rows, ~1 min
make ingest-full       # all 7M, ~30-60 min single-node dev
```

Resumability: progress is written to `data/checkpoints/ingest.json` every chunk. Re-running continues from the last good chunk. `_id` is deterministic (the original CSV row index), so re-ingesting is idempotent.

## Embeddings

By default we do **not** precompute embeddings. The search path computes the **query** vector per-request (cached) and fuses with kNN in Elasticsearch when each document has an `embedding` field. The ingest pipeline does not set `embedding`; run a backfill to fill it from the embedder (text = name + industry + domain per document).

Requires the stack to be up (`make up`) so **Elasticsearch** and the **embedder** are reachable. The ingest service uses the Docker Compose `tools` profile (`make` already passes `--profile tools` for ingest and backfill).

```bash
# optional: EMBEDDER_URL=http://embedder:8100 (default) BACKFILL_INDEX=companies_all
make backfill-embeddings LIMIT=100000
```

`make backfill-embeddings` passes **`--build`** so the **ingest** image is rebuilt before the run (avoids “No such command `backfill-embeddings`” when the container was built from older code). To rebuild without backfilling:  
`docker compose -f infra/docker/docker-compose.yml --env-file .env --profile tools build ingest`

If the **embedder** returns **HTTP 500**, it is often **out-of-memory** in the model `encode` step. The stack now uses a smaller default **`EMBEDDER_BATCH_SIZE` (8)** in Compose, and backfill **splits** each scroll batch into multiple `/embed` calls (default **8 texts per request**). Tighten further with e.g. `--embed-chunk 4` on the CLI, and restart the **embedder** after changing its env: `docker compose ... up -d --build embedder`.
