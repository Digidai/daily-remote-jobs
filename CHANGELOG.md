# Changelog

Notable changes to the engine and the project. Daily data updates are not listed here: see the
[commit history](https://github.com/Digidai/daily-remote-jobs/commits/main) and the [archive](archive)
for those.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-31

### Added

- First release of Daily Remote Jobs.
- Daily collection through the Metix AI jobs API, one search per category.
- Quality filters: topic check on the title, one listing per role, per company limits, and
  automatic throttling of companies that flood a search.
- Generated README, category pages, JSON and CSV data files, and a dated archive.
- `validate`, `plan`, `status`, `render` and `update` commands.
- Tests, linting and a CI workflow.
