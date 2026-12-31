# Configuration

Everything that makes this a list of remote jobs is in [`config/topic.toml`](../config/topic.toml).
The engine itself is the same in every sister project.

## The API key

The engine reads job data from the [Metix AI](https://platform.metix.ai/?utm_source=github&utm_medium=docs&utm_campaign=daily-remote-jobs) API.

1. Create a key on the [API Keys page](https://platform.metix.ai/api-keys?utm_source=github&utm_medium=docs&utm_campaign=daily-remote-jobs).
2. In your copy of the repository, open **Settings**, then **Secrets and variables**, then **Actions**, and add a
   repository secret named `METIX_KEY`.

For local runs, set it in your shell: `export METIX_KEY=...`. Never commit a key. If one leaks,
revoke it on the API Keys page and create a new one.

`python -m jobboard status` confirms that a key works and shows the remaining API Credits. That
call is free.

## `[topic]`

| Key | Meaning |
| --- | --- |
| `name` | Title used on generated pages |
| `repo` | `owner/name` of the repository, used in the client's User-Agent |
| `noun` | What a listed item is called in prose, for example `remote jobs` |
| `tagline` | One sentence description |
| `readme_rows_per_category` | Rows shown per category in the README. Default 8 |

## `[window]`

| Key | Default | Meaning |
| --- | --- | --- |
| `lookback_days` | 2 | Each run searches postings from the last N days |
| `retention_days` | 14 | A role leaves the list N days after it was posted |

## `[budget]`

These settings decide how much a run can cost.

| Key | Default | Meaning |
| --- | --- | --- |
| `page_size` | 40 | Ids requested per search page |
| `max_pages` | 2 | Pages requested per category, at most |
| `details_per_category` | 20 | Records read per category, at most |
| `target_per_category` | 12 | Stop paging a category once this many roles were added |
| `max_details_per_run` | 200 | Records read in one run, at most |

Searching costs 1 API Credit per 25 ids and reading costs 1 per 5 records, so the worst case for
one run is:

```text
ceil(categories * page_size * max_pages / 25) + ceil(min(max_details_per_run, categories * details_per_category) / 5)
```

`python -m jobboard validate` prints that number for the current file. Real runs cost less,
because postings seen on an earlier day are not read again. A single category can override
`page_size` and `target` with keys of the same name.

To run a smaller list on a small plan, lower `details_per_category` and `max_details_per_run`
first. They account for most of the cost.

## `[quality]`

| Key | Default | Meaning |
| --- | --- | --- |
| `title_require` | none | Regular expression a title must match to be listed |
| `title_reject` | none | Regular expression that removes a title |
| `location_reject` | none | A location matching this is treated as unknown |
| `exclude_companies` | `[]` | Companies that are never listed or searched |
| `company_cap_per_run` | 2 | New roles per company in one run |
| `company_cap_total` | 8 | Roles per company in the whole list |
| `throttle_threshold` | 5 | Records from one company in a run before it is throttled |
| `throttle_days` | 7 | Days a throttled company is left out of searches |
| `max_locations` | 6 | Locations remembered for a role posted in many places |

Regular expressions use Python syntax. In TOML, write them in single quotes so that backslashes
stay as they are: `title_require = '(?i)\bremote\b'`.

## `[[base]]`

Conditions added to every category search, written as
[Query Spec](https://platform.metix.ai/docs/api/query-spec?utm_source=github&utm_medium=docs&utm_campaign=daily-remote-jobs) leaves:

```toml
[[base]]
field = "location.country"
eq = "Germany"
```

Composers work too:

```toml
[[base]]
any = [
  { field = "title", match = "intern" },
  { field = "title", match = "internship" },
]
```

## `[[category]]`

| Key | Meaning |
| --- | --- |
| `name` | Heading shown on pages |
| `slug` | File name under `jobs/`. Lowercase words joined by hyphens |
| `title_any` | A role is found when its title contains every word of at least one entry |
| `where` | Extra Query Spec conditions for this category only |
| `title_reject` | Regular expression that removes a title from this category |
| `page_size`, `target` | Override the budget for this category |

Categories are searched in file order and a role is filed under the first one that finds it. Put
narrow categories first and a catch-all last. A category with neither `title_any` nor `where`
relies on `[[base]]` alone and acts as that catch-all.

A search may hold at most 64 conditions, nested no deeper than 6 levels. Each `title_any` entry
and each base condition counts as one. `validate` refuses a file that goes over.

## Schedule and commit identity

The schedule is the `cron` line in `.github/workflows/update.yml`, in UTC. GitHub can start a
scheduled run several minutes late.

Daily commits are made as `github-actions[bot]` unless you set the repository **variables**
`COMMIT_NAME` and `COMMIT_EMAIL` (Settings, Secrets and variables, Actions, Variables tab).

## Command reference

| Command | What it does | Needs a key |
| --- | --- | --- |
| `python -m jobboard validate` | Check the topic file and print the worst case cost | No |
| `python -m jobboard plan` | Print the search for every category | No |
| `python -m jobboard status` | Check the key and show remaining API Credits | Yes |
| `python -m jobboard update` | Fetch new roles and rewrite the pages | Yes |
| `python -m jobboard update --dry-run` | Fetch and report, write nothing | Yes |
| `python -m jobboard render` | Rewrite the pages from `data/jobs.json` | No |

`update` accepts `--lookback-days`, `--page-size`, `--max-pages`, `--details-per-category`,
`--target-per-category` and `--max-details-per-run` to override the topic file for one run, and
`--min-credits` to stop before spending anything when the balance is low.
