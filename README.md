# Spoolman KX Bridge Sync

A Docker service that synchronizes Spoolman spool assignments, AMS material and colour information, and filament print profiles with KX Bridge.

The service uses Spoolman as the source of truth for spool assignments and filament-profile selections. KX Bridge makes the selected filament profiles available to OrcaSlicer.

### Original Project and Attribution

This repository is a fork of [Spoolman-KX-Bridge-Sync](https://github.com/SteffeBoi/Spoolman-KX-Bridge-Sync), originally created by [SteffeBoi](https://github.com/SteffeBoi).

This fork builds upon the original project, extending its functionality with automatic filament-profile synchronization between Spoolman and KX Bridge, along with additional configuration, documentation, and improvements.

Credit and thanks to the original author for creating the foundation for this project.

## Features

- Synchronizes Spoolman spool locations with KX Bridge slots.
- Updates AMS material and colour information using Spoolman filament data.
- Supports automatic filament-profile selection using Spoolman custom fields.
- Matches filament profiles by profile ID, profile name, or both.
- Falls back to the KX Bridge `Default` profile when no unambiguous match is found.
- Detects and repairs manual changes to slot assignments and profiles.
- Supports multiple configured AMS slots.
- Rejects duplicate spool assignments to a configured location rather than choosing arbitrarily.

## How it works

### Spool and AMS synchronization

- The service reads spools from the Spoolman REST API.
- It matches configured Spoolman locations exactly.
- Synchronization is one-way: Spoolman is the source of truth. Changes made directly in KX Bridge are not written back to Spoolman.
- Slot order in `SLOT_LOCATIONS` determines the KX Bridge slot number, starting at `0`.
- The service reads KX Bridge's current slot mapping and updates it when it differs from Spoolman.
- Empty locations are omitted from `slot_spools`.
- If multiple spools have the same configured location, that poll is rejected instead of selecting an arbitrary spool.
- The service checks KX Bridge's status endpoint and `/api/state` every poll.
- When an assigned spool's Spoolman material or colour differs from the loaded AMS slot, the service updates it through `/api/ams/set_slot`.
- Spoolman material is sent as the slot type, and its hexadecimal colour is converted to RGB.
- If Spoolman has no material or colour, that AMS field is left unchanged.

### Filament-profile synchronization

The service can also select a KX Bridge filament profile for each occupied slot.

It reads two optional custom fields from Spoolman:

- `filament_id` — the ID of the desired KX Bridge filament profile.
- `print_profile` — the exact profile name, optionally including the vendor as `Vendor: Profile Name`.

These fields can be stored on either the individual spool or its underlying filament definition. A spool-level value takes precedence.

Each synchronization cycle:

1. Reads the available filament profiles from KX Bridge.
2. Reads the current profile assigned to each KX Bridge slot.
3. Determines the requested profile from the Spoolman custom fields.
4. Matches the requested profile against the available KX Bridge profiles.
5. Updates the slot only when its current profile differs from the desired profile.

If a profile ID is unique, it is sufficient to identify the profile. If an ID is shared by multiple profiles, the profile name can disambiguate it. If an ID does not match, the service can still attempt an exact name match.

If neither field produces one unambiguous match, the service assigns the KX Bridge `Default` profile.

Empty Spoolman locations are omitted, so an empty slot's existing profile is not reset.

KX Bridge exposes the selected profile to OrcaSlicer. This service does not communicate directly with OrcaSlicer.

See [Filament Profile Matching](docs/filament-profile-matching.md) for the full explanation and examples.

## Configuration

Copy `.env.example` to `.env` and configure the values:

| Variable | Description |
| --- | --- |
| `SPOOLMAN_URL` | Spoolman base URL, without `/api/v1`, for example `http://spoolman:8000`. |
| `SPOOLMAN_API_KEY` | Optional Spoolman API key, sent as `X-API-KEY`. |
| `KX_BRIDGE_URL` | KX Bridge base URL, for example `http://kx-bridge:7125`. |
| `KX_BRIDGE_TOKEN` | Optional bearer token for KX Bridge. |
| `POLL_INTERVAL_SECONDS` | Poll interval in seconds; defaults to `30`. |
| `SLOT_LOCATIONS` | Comma-separated Spoolman locations ordered by KX Bridge slot number. |

Both services must be reachable from the Docker container.

The KX Bridge version must support the endpoints used by this service:

**Spool and AMS synchronization**

- `GET /kx/spoolman/status`
- `GET /kx/spoolman/active-spool`
- `GET /api/state`
- `POST /api/ams/set_slot`

**Filament-profile synchronization**

- `GET /kx/filament/profiles`
- `GET /kx/filament/slots`
- `POST /kx/filament/slots/{slot}/profile`

The service expects the profile endpoints to return their data in a `result` field.

If you already have a `.env` file, make sure `KX_BRIDGE_URL` contains the base URL rather than the full `/kx/spoolman/active-spool` endpoint.

## Docker networks

Both Spoolman and KX Bridge must be reachable by the synchronization container.

If the services are on separate Docker networks, connect the synchronization container to both networks or configure URLs that are reachable from its network.

The included Compose configuration uses external Docker networks. Adjust the network names if your installation uses different names.

## Run

Build and start the service:

```sh
docker compose up -d --build
```

View the logs:

```sh
docker compose logs -f
```

Use `--build` on the first start and after changing `main.py`, `profile_sync.py`, or the Dockerfile.

For routine restarts, or after changing `.env` or `compose.yaml`, use:

```sh
docker compose up -d
```

Successful polls with no changes are intentionally not logged. Errors and actual synchronizations are logged.

## Test

Run the unit tests:

```sh
python -m unittest
```

## Development

This project was developed and tested against a working Spoolman and KX Bridge installation. Contributions, testing, and feedback are welcome.

### AI-assisted development

This project was developed with assistance from AI tools. The project owner provided the requirements, reviewed the generated code, tested its functionality, and made implementation decisions.
