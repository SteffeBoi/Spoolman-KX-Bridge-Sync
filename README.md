# Spoolman KX Bridge Sync

A small Docker service that polls Spoolman and updates the active spool slots
in KX Bridge. It does not integrate with OrcaSlicer.

## How it works

- The service reads spools from the Spoolman REST API.
- It matches each configured Spoolman location exactly.
- Synchronization is one-way: Spoolman is the source of truth. Changes made
  directly in KX Bridge are not written back to Spoolman; the service detects
  assignment differences and restores the Spoolman mapping.
- Slot order in `SLOT_LOCATIONS` determines the KX Bridge slot number, starting
  at `0`. The default maps `AnycubicKobraX S1` to slot `0` through
  `AnycubicKobraX S4` to slot `3`.
- The service reads KX Bridge's current slot mapping from its status endpoint
  and posts the matching spool IDs when they differ from Spoolman. KX Bridge
  can use those IDs to retrieve spool details, including color, from Spoolman.
- Empty locations are omitted from `slot_spools`.
- If multiple spools have the same configured location, that poll is rejected
  instead of selecting an arbitrary spool.
- The status endpoint is checked every poll. The active-spool endpoint is
  called at startup, when KX Bridge's slot mapping differs, or when the color
  of an assigned filament changes. Color remains sourced from Spoolman; the
  service resends the slot IDs so KX Bridge can refresh its spool details.
- Successful polls with no changes are intentionally not logged. Errors and
  actual synchronizations are logged.

## Configuration

Copy `.env.example` to `.env` and set:

| Variable | Description |
| --- | --- |
| `SPOOLMAN_URL` | Spoolman base URL, without `/api/v1`, for example `http://spoolman:8000`. |
| `SPOOLMAN_API_KEY` | Optional Spoolman API key, sent as `X-API-KEY`. |
| `KX_BRIDGE_URL` | KX Bridge base URL, for example `http://kx:5000`. The service appends `/kx/spoolman/status` and `/kx/spoolman/active-spool`. |
| `KX_BRIDGE_TOKEN` | Optional bearer token for KX Bridge. |
| `POLL_INTERVAL_SECONDS` | Poll interval in seconds; defaults to `30`. |
| `SLOT_LOCATIONS` | Comma-separated locations ordered by KX Bridge slot number. |

Both services must be reachable from the Docker container. If Spoolman is in
another Docker network or on another host, use a URL reachable from that network.
The KX Bridge version must provide `GET /kx/spoolman/status` with a
`slot_spools` mapping as described in its API.
If you already have a `.env` file, change `KX_BRIDGE_URL` from the full
`.../kx/spoolman/active-spool` endpoint to the base URL, such as
`http://kx:5000`.

## Run

```sh
docker compose up -d --build
docker compose logs -f
```

Use `--build` on the first start and after changing `main.py` or `Dockerfile`,
so Docker rebuilds the service image. For routine starts/restarts, or after
changing `.env` or `compose.yaml`, use `docker compose up -d` without
`--build`; Compose reuses the existing image and applies configuration changes.

The service logs connection and synchronization errors and retries on the next
poll. Credentials should be kept in the local `.env` file and not committed.

## Test

```sh
python -m unittest
```
