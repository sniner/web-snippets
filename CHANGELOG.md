# Changelog

All notable changes to this project will be documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com).

## [0.3.0] - 2026-07-09

### Breaking changes

- **`/api/v1/proxy`** has been removed. It was an unauthenticated open proxy (SSRF risk)
  and is no longer needed: snippet asset URLs are now rewritten to absolute URLs and
  loaded directly by the client's browser. If you relied on the proxy endpoint, load
  the assets from their origin instead

### Added

- **`API_TOKEN`** environment variable: optional built-in token check. When set, all
  snippet endpoints require a matching `?access_token=<token>` query parameter; when
  unset, the endpoints stay open as before (a warning is logged at startup)

### Changed

- **httpx** is no longer a runtime dependency

### Fixed

- **Kachelmann 14-day trend**: the weather symbols (rain drops etc.) in the per-day
  boxes below the chart are now displayed. They were lost because the site's CDN
  blocks the asset proxy; assets are now referenced by absolute URLs instead

## [0.2.0] - 2025-09-04

### Added

- **Caching**: lazy-load (stale-while-revalidate) and refresh-ahead caches; the
  Kachelmann snippet is served from cache and refreshed proactively

## [0.1.0] - 2025-09-03

Initial release: FastAPI service that extracts HTML snippets from third-party
websites for embedding in dashboards, first endpoint
`/api/v1/kachelmann/14daystrend/{location}`.
