# Contributing to Daily Remote Jobs

Thanks for wanting to help. This project is small on purpose, and most useful changes are small
too: a keyword that catches roles the list was missing, a filter that removes noise, a fix to the
engine.

## What to change, and what to leave alone

The job tables are **generated**. A daily workflow rewrites them, so a manual edit disappears
within a day.

| Path | Edit by hand? |
| --- | --- |
| `config/topic.toml` | Yes. Categories, keywords and filters live here. |
| `jobboard/`, `tests/` | Yes. This is the engine. |
| `docs/`, the prose in `README.md` | Yes. |
| The blocks between `<!-- BEGIN:... -->` and `<!-- END:... -->` in `README.md` | No. |
| `jobs/`, `data/`, `archive/`, `feed.xml` | No. |

If a listing is wrong, [report it](https://github.com/Digidai/daily-remote-jobs/issues/new?template=report-listing.yml)
or change the filter that let it in.

## Set up

You need Python 3.11 or newer. The engine has no third party dependencies.

```bash
git clone https://github.com/Digidai/daily-remote-jobs.git
cd daily-remote-jobs
python -m unittest discover -s tests -t .
python -m jobboard validate
```

The linter is [Ruff](https://docs.astral.sh/ruff/):

```bash
pip install ruff
ruff check .
ruff format jobboard tests
```

None of the above needs an API key. The tests use an in-memory stand-in for the API.

## Changing categories and keywords

Open [`config/topic.toml`](config/topic.toml). Each `[[category]]` has a `title_any` list: a role
is found when its title contains every word of at least one entry. Categories are searched from
top to bottom and a role lands in the first one that finds it, so put narrow categories before
broad ones.

```bash
python -m jobboard validate   # is the file valid, and what is the worst case cost?
python -m jobboard plan       # the exact search each category sends
```

If you have your own key you can see the effect without writing anything:

```bash
METIX_KEY=... python -m jobboard update --dry-run
```

A dry run still spends API Credits, so keep `--max-details-per-run` low while you experiment.
[docs/configuration.md](docs/configuration.md) explains every setting.

In the pull request, list a few titles your change now catches and a few it now leaves out. That
is the fastest way for a reviewer to agree with you.

## Changing the engine

- Keep it dependency free. The standard library is enough for what this project does.
- Add or update a test for every behaviour change. `tests/helpers.py` has a fake API you can feed
  with records.
- Text from job postings is untrusted. Anything that reaches a generated page must go through
  `escape()` for text or `safe_url()` for links.
- Never log, print or write the API key.
- The same engine runs the [sister projects](README.md#sister-projects). A fix here is welcome
  there too, and the maintainer will carry it across.

## Pull requests

1. Fork the repository and create a branch from `main`.
2. Make the change, with tests where it applies.
3. Run the tests and the linter.
4. Open the pull request and fill in the template.

CI runs the same checks on every pull request. Small, focused pull requests are reviewed fastest.

## Commit messages

Write a short summary in the imperative mood, such as `Add a legal category` or
`Fix salary formatting for monthly pay`. Add a body when the reason is not obvious.

## Conduct

By taking part you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
