# Security policy

## Reporting a vulnerability

Please report security problems privately through
[GitHub security advisories](https://github.com/Digidai/daily-remote-jobs/security/advisories/new).
Do not open a public issue for them.

You can expect a first reply within five working days. If the report is confirmed, a fix is
released as soon as it is ready and you are credited in the advisory unless you prefer otherwise.

## What is in scope

- The engine in `jobboard/` and the workflows in `.github/workflows/`.
- Ways a job posting could inject content into the generated pages. Titles, company names and
  links come from third parties and are escaped before they are written. A bypass is a
  vulnerability.
- Anything that could expose the `METIX_KEY` secret through logs, commits or generated files.

## What is out of scope

- The content of individual job postings. Use the
  [listing report form](https://github.com/Digidai/daily-remote-jobs/issues/new?template=report-listing.yml)
  for a posting that looks fraudulent.
- The Metix AI API itself. Report problems with it to its operator.

## Supported versions

Only the `main` branch is supported.
