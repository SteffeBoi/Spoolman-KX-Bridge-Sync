# Spoolman KX Bridge Sync

A small Docker service that polls Spoolman and updates the active spool slots
in KX Bridge. It does not integrate with OrcaSlicer.

## How it works

- The service reads spools from the Spoolman REST API.
- It matches each configured Spoolman location exactly.
- Slot order in `SLOT_LOCATIONS` determines the KX Bridge slot number, starting
  at `0`. The default maps `AnycubicKobraX S1` to slot `0` through
  `AnycubicKobraX S4` to slot `3`.
- The service posts the matching spool IDs to the configured KX Bridge endpoint.
  KX Bridge can use those IDs to retrieve spool details, including color, from
  Spoolman.
- Empty locations are omitted from `slot_spools`.
- If multiple spools have the same configured location, that poll is rejected
  instead of selecting an arbitrary spool.
- The endpoint is called at startup and again only when the slot mapping changes.

## Configuration

Copy `.env.example` to `.env` and set:

| Variable | Description |
| --- | --- |
| `SPOOLMAN_URL` | Spoolman base URL, without `/api/v1`, for example `http://spoolman:8000`. |
| `SPOOLMAN_API_KEY` | Optional Spoolman API key, sent as `X-API-KEY`. |
| `KX_BRIDGE_URL` | Full active-spool endpoint URL. |
| `KX_BRIDGE_TOKEN` | Optional bearer token for KX Bridge. |
| `POLL_INTERVAL_SECONDS` | Poll interval in seconds; defaults to `30`. |
| `SLOT_LOCATIONS` | Comma-separated locations ordered by KX Bridge slot number. |

Both services must be reachable from the Docker container. If Spoolman is in
another Docker network or on another host, use a URL reachable from that network.

## Run

```sh
docker compose up -d --build
docker compose logs -f
```

The service logs connection and synchronization errors and retries on the next
poll. Credentials should be kept in the local `.env` file and not committed.

## Test

```sh
python -m unittest
```
