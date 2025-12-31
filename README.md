# mycrawler

Guided-profile web crawler that captures API responses, builds a catalog, and generates reports.

## Quick start

```bash
poetry install
poetry run crawler profile create --homepage https://target.example --out /out/profile.json
poetry run crawler crawl --profile /out/profile.json --user USER --password PASS --out /out
poetry run crawler catalog --out /out
poetry run crawler report --out /out
```

## Guided profile creation

The profile creation flow opens a headful browser and expects three clicks in order:
1) Username input
2) Password input
3) Submit button

It generates `profile.json` with stable selectors and defaults for crawling, capture, and redaction. Credentials are never stored.

## Crawling and capture

The crawl command replays login using the profile, performs a breadth-first crawl, and captures JSON-like API responses. Raw payloads and capture metadata are written under `/out/raw`.

## Catalog and report

- `crawler catalog --out /out` generates endpoint and model inventories in `/out/catalog`.
- `crawler report --out /out` writes `/out/reports/summary.md` with stable ordering.

## Fetch by primary key (optional)

```bash
poetry run crawler fetch-by-pk --profile /out/profile.json --user USER --password PASS --out /out
```

This reads key candidates, refetches endpoints with `{id}` or `{uuid}` placeholders, and merges results into the catalog.

## Container usage

Build the image with your container runtime:

```bash
runtime build -t mycrawler .
```

Run with a volume mount for outputs:

```bash
runtime run --rm -v "$(pwd)/out:/out" mycrawler \
  profile create --homepage https://target.example --out /out/profile.json
```

Replace `runtime` with your container CLI. Use the same volume for subsequent crawl/catalog/report commands.

## Output structure

- `/out/profile.json`: Guided profile.
- `/out/raw/index.jsonl`: Capture index.
- `/out/raw/payloads/`: Captured payloads.
- `/out/catalog/`: Endpoint/model/key catalogs.
- `/out/reports/summary.md`: Summary report.
- `/out/diagnostics/`: Failure bundles (if any).
