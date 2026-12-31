# How it works

Daily Remote Jobs is a repository that rebuilds itself once a day. This page describes the engine in
`jobboard/` for people who want to change it or run their own list.

## The daily run

`.github/workflows/update.yml` runs `python -m jobboard update` on a schedule and commits whatever
changed. One run does five things in order.

1. **Load.** `store.py` reads `data/jobs.json` (the roles currently listed) and `data/state.json`
   (bookkeeping).
2. **Expire.** Roles posted more than `retention_days` ago are removed.
3. **Collect.** `collect.py` walks the categories in `config/topic.toml`. For each one it builds a
   search, asks the API for matching posting ids, and reads the records it has not seen before.
4. **Filter.** Every record goes through the quality rules below. Accepted records become roles.
5. **Render.** `render.py` rewrites the README blocks, the category pages, the CSV file, the stats
   file, and adds a page to the archive.

## Search, then fetch

The [Metix AI jobs API](https://platform.metix.ai/docs/api/jobs?utm_source=github&utm_medium=docs&utm_campaign=daily-remote-jobs) answers in two steps, and the
engine follows them.

| Step | Route | Returns | Cost |
| --- | --- | --- | --- |
| Search | `POST /v1/jobs/query` | Posting ids, a total, and a cursor | 1 API Credit per 25 ids |
| Fetch | `POST /entity/v1/jobs/detail-by-id` | Up to 100 records | 1 API Credit per 5 records |

Fetching is five times the price of searching, so the engine is built to avoid reading a record
twice. Every id it has looked at is remembered in `data/state.json` and skipped on later runs,
whether the record was accepted or not. Ids are stored as a one way hash, never in the clear.

The search for a category is a [Query Spec](https://platform.metix.ai/docs/api/query-spec?utm_source=github&utm_medium=docs&utm_campaign=daily-remote-jobs) tree
assembled from four parts:

```text
all:
  - the [[base]] conditions shared by every category
  - any of the category's title_any entries
  - posted_date >= now-<lookback_days>d
  - not company.name in <excluded and throttled companies>
```

`python -m jobboard plan` prints the tree for every category.

## Quality rules

Search results are ordered by relevance, and raw results are noisy: the same role posted in forty
cities, or one company filling a whole page. `collect.py` applies these rules to each record, in
this order.

| Rule | Setting | Effect |
| --- | --- | --- |
| Complete | none | A record needs a title, a company, a date and an http(s) link |
| In the window | `retention_days` | Posting date inside the retention window and not in the future |
| On topic | `quality.title_require` | The title must match this pattern |
| Not excluded | `quality.title_reject`, `title_reject` on a category | The title must not match these |
| Company allowed | `quality.exclude_companies` | Listed companies are never shown |
| One listing per role | none | Same company and same title is one role, other locations are noted on it |
| Per run limit | `quality.company_cap_per_run` | A company gets at most this many new roles per run |
| Overall limit | `quality.company_cap_total` | A company holds at most this many roles in the list |

A company that returns `quality.throttle_threshold` or more records in one run is **throttled**:
it is left out of the searches for `quality.throttle_days`. Nothing is hardcoded about any
employer, the list simply rotates so that bulk posters do not take over.

A role is filed under the first category whose search found it. That is why the order of
categories in the topic file matters.

## Files the engine writes

| Path | Content |
| --- | --- |
| `README.md` | Only the blocks between `BEGIN` and `END` markers are replaced |
| `jobs/<category>.md` | Every listed role in a category |
| `archive/<year>/<date>.md` | The roles added on that day |
| `data/jobs.json`, `data/jobs.csv` | The full list, see [data.md](data.md) |
| `data/stats.json` | Counts used by the README and the badges |
| `data/history.json` | One snapshot of those counts per day |
| `feed.xml` | Atom feed of the newest roles |
| `data/state.json` | Seen ids (hashed), throttled companies, search totals |

## Safety

Titles, company names, locations and links come from third party postings, so the engine treats
them as untrusted input.

- Text is escaped for Markdown and HTML before it is written to a page (`render.escape`).
- Links must be `http` or `https` and are percent encoded so they cannot break out of a Markdown
  link (`model.safe_url`).
- CSV cells that start with `=`, `+`, `-` or `@` are prefixed so a spreadsheet does not run them
  as formulas.
- The API key is read from the environment, sent only to the API host over HTTPS, and never
  logged.

## Module map

| Module | Responsibility |
| --- | --- |
| `config.py` | Parse and validate `config/topic.toml` |
| `client.py` | HTTP client with retries for the two API routes |
| `collect.py` | Build searches, read records, apply the quality rules |
| `model.py` | The `Job` record and the functions that clean posting data |
| `store.py` | Load, prune and save the data files |
| `render.py` | Markdown pages, CSV and stats |
| `cli.py` | The `update`, `render`, `validate`, `plan` and `status` commands |
