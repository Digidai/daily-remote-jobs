# Data files

The list is published as files in [`data/`](../data) so that you can use it without parsing
Markdown. They are regenerated once a day.

Raw URLs follow this pattern:

```text
https://raw.githubusercontent.com/Digidai/daily-remote-jobs/main/data/jobs.json
```

## `data/jobs.json`

```json
{
  "schema_version": 1,
  "topic": "Daily Remote Jobs",
  "updated": "2026-12-31",
  "source": "Metix AI (https://platform.metix.ai)",
  "count": 1,
  "jobs": [
    {
      "key": "3f1c9a2b7d4e5f60",
      "title": "Senior Platform Engineer",
      "company": "Northwind Analytics",
      "location": "Austin, Texas, United States",
      "category": "software-engineering",
      "posted": "2026-12-29",
      "added": "2026-12-31",
      "url": "https://example.com/careers/platform-engineer",
      "country": "United States",
      "employment_type": "Full-time",
      "seniority": "Mid-Senior level",
      "salary": "$170k-$205k/yr",
      "more_locations": ["Denver, Colorado, United States"]
    }
  ]
}
```

| Field | Type | Meaning |
| --- | --- | --- |
| `key` | string | Stable identifier for the posting within this repository |
| `title` | string | The role as advertised |
| `company` | string | The hiring company |
| `location` | string | City, region and country as one line. Empty when the posting gives none |
| `more_locations` | string[] | Other places the same role was posted |
| `country` | string | Country as an English name. Empty when unknown |
| `employment_type` | string | `Full-time`, `Part-time`, `Contract`, `Temporary`, `Internship`, `Volunteer` or `Other` |
| `seniority` | string | `Internship`, `Entry level`, `Associate`, `Mid-Senior level`, `Director`, `Executive` or `Not Applicable` |
| `salary` | string | Pay as the posting states it, for example `$120k-$150k/yr`. Empty for most roles |
| `category` | string | Category slug, matching a page in [`jobs/`](../jobs) |
| `posted` | date | Estimated posting day, `YYYY-MM-DD` |
| `added` | date | Day the role entered this list, `YYYY-MM-DD` |
| `url` | string | The original posting, or the employer's application page when one is known |

Roles are ordered by `added`, then `posted`, newest first.

## `data/jobs.csv`

The same roles and fields as a CSV file with a header row. `more_locations` is joined with `; `.
Cells that begin with `=`, `+`, `-` or `@` are prefixed with an apostrophe so spreadsheet
applications treat them as text.

## `data/stats.json`

| Field | Meaning |
| --- | --- |
| `updated` | Day of the last run |
| `latest_batch` | Most recent day on which roles were added |
| `open_roles` | Roles currently listed |
| `added_in_latest_batch` | Roles added on `latest_batch` |
| `companies`, `countries` | Distinct companies and countries in the list |
| `lookback_days` | Search window, in days, that `market_postings` refers to |
| `retention_days` | Days a role stays listed after it was posted |
| `categories[]` | Per category: `slug`, `name`, `open_roles`, `added_in_latest_batch`, `market_postings` |

`market_postings` is the number of postings the source matched for the category in the search
window. It is an integer, or the string `"100000+"` when the source stops counting.

## `data/state.json`

Bookkeeping for the engine. It is public so the daily run can read it back, but it is not a
stable interface and its layout may change without notice.

## Examples

Count roles per country:

```bash
curl -s https://raw.githubusercontent.com/Digidai/daily-remote-jobs/main/data/jobs.json \
  | jq -r '.jobs[].country' | sort | uniq -c | sort -rn | head
```

Load the list in Python:

```python
import json
import urllib.request

URL = "https://raw.githubusercontent.com/Digidai/daily-remote-jobs/main/data/jobs.json"
with urllib.request.urlopen(URL) as response:
    jobs = json.load(response)["jobs"]

with_pay = [job for job in jobs if job["salary"]]
print(f"{len(with_pay)} of {len(jobs)} roles state their pay")
```

## Terms

Use the data for anything you like, and link back to this repository if you publish something
built on it. Job postings remain the property of the employers and platforms that published them.
The files hold only the facts needed to find a posting. Please be considerate: fetch the files at
most a few times a day.
