# web-snippets

A small **REST-like API** (FastAPI) for personal *web snippets*: it fetches specific parts from third-party websites (e.g. a forecast chart) and exposes them as **HTML** for embedding in dashboards such as **Home Assistant**.

> Note: This is **not** a general-purpose project. It is intentionally **private/pragmatic**, comments and logic are written for my own use cases. License is **BSD-2-Clause** – feel free to fork and adapt. No guarantee, no support.


## TL;DR

* **Input:** URL/parameters of a target page
* **Output:** **HTML** (not JSON), directly embeddable in dashboards
* **Stack:** FastAPI, Selenium, httpx, BeautifulSoup4, lxml
* **Status:** “Works for me”. Endpoints may break if target sites change.


## Endpoints

Currently implemented endpoints:

`/api/v1/kachelmann/14daystrend/{city-id-slug}`: Weather forecast chart.


## Quickstart

### Local (uv)

```bash
uv run web-snippets
# runs on 0.0.0.0:8000 (FastAPI/Uvicorn default)
```

### Docker (manual)

```bash
docker buildx build -t web-snippets:local .
docker run --rm -p 8000:8000 web-snippets:local
```

### Docker Compose (optional)

```yaml
services:
  web-snippets:
    build: .
    ports:
      - "8000:8000"
    # add environment variables if needed
```

## API

> Responses are **HTML**, so they can be directly embedded in Home Assistant.

Responses:

  * `200 OK` – `text/html` with extracted snippet
  * `401 Unauthorized` – missing/wrong `access_token` (only if `API_TOKEN` is set)
  * `4xx/5xx` – if target site is unreachable, selector not found, timeout etc.

Example usage:

```bash
curl "http://localhost:8000/api/v1/kachelmann/14daystrend/2950159-berlin"
```

### Authentication

The service itself is **open by default** — there is no built-in
authentication unless you enable it. For deployments reachable from the
internet, protect it one way or another:

* **Reverse proxy in front (my setup):** bind the container to loopback only
  (e.g. `127.0.0.1:28000:8000`) and let nginx/Caddy/Traefik terminate TLS,
  forward only the API path, and validate a token. Example nginx snippet
  checking an `?access_token=...` query parameter:

  ```nginx
  map $arg_access_token $auth_ok {
      default 0;
      "<your-token>" 1;
  }
  ...
  location /api/v1/ {
      if ($auth_ok = 0) { return 404; }
      proxy_pass http://127.0.0.1:28000;
  }
  ```

* **Built-in token check (optional):** set the `API_TOKEN` environment
  variable, then all snippet endpoints require a matching
  `?access_token=<token>` query parameter:

  ```bash
  API_TOKEN=mysecret uv run web-snippets
  curl "http://localhost:8000/api/v1/kachelmann/14daystrend/2950159-berlin?access_token=mysecret"
  ```

`/healthz` is always accessible.

## Home Assistant Integration

Add it as a **Webpage card**:

```yaml
type: iframe
url: http://<your-host>:8000/api/v1/kachelmann/14daystrend/2950159-berlin
```

If your deployment requires a token (see *Authentication*), append
`?access_token=<token>` to the URL.

Notes:

* If you need **HTTPS** or remote access, handle CORS/frame headers via reverse proxy (Nginx Proxy Manager, Traefik, Caddy).
* Output is **read-only HTML**. No state, no login.
* Selectors are **fragile** – if the target site changes markup, the endpoint breaks. That’s intentional.
* Performance: Selenium may be heavy depending on target page.
* Legal/Ethics: Respect target sites’ terms of service. No mass scraping. Private dashboards only.
* Stability: Endpoints can change or be removed at any time.


## Roadmap / Ideas

* More endpoints (only what I personally need).
* Simple CORS/frame header toggles via env vars.

No promises – built only for my use.


## License

**BSD 2-Clause** – see `LICENSE`.
