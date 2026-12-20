import json
import logging
import os
import time
from dataclasses import dataclass
from typing import List, Optional
from urllib.parse import urlencode
from urllib.request import Request, urlopen


LOGGER = logging.getLogger("spoolman-kx-bridge-sync")
PAGE_SIZE = 100
KX_BRIDGE_ACTIVE_SPOOLS_PATH = "/kx/spoolman/active-spool"
KX_BRIDGE_STATUS_PATH = "/kx/spoolman/status"


@dataclass(frozen=True)
class Config:
    spoolman_url: str
    kx_bridge_url: str
    slot_locations: List[str]
    poll_interval_seconds: int
    spoolman_api_key: Optional[str]
    kx_bridge_token: Optional[str]

    @classmethod
    def from_environment(cls):
        slot_locations = [
            location.strip()
            for location in os.getenv(
                "SLOT_LOCATIONS",
                "AnycubicKobraX S1,AnycubicKobraX S2,"
                "AnycubicKobraX S3,AnycubicKobraX S4",
            ).split(",")
            if location.strip()
        ]
        if not slot_locations:
            raise ValueError("SLOT_LOCATIONS must contain at least one location")
        if len(set(slot_locations)) != len(slot_locations):
            raise ValueError("SLOT_LOCATIONS must not contain duplicate locations")

        try:
            poll_interval_seconds = int(os.getenv("POLL_INTERVAL_SECONDS", "30"))
        except ValueError as exc:
            raise ValueError("POLL_INTERVAL_SECONDS must be an integer") from exc
        if poll_interval_seconds <= 0:
            raise ValueError("POLL_INTERVAL_SECONDS must be greater than zero")

        spoolman_url = os.getenv("SPOOLMAN_URL", "").strip().rstrip("/")
        kx_bridge_url = os.getenv("KX_BRIDGE_URL", "").strip().rstrip("/")
        if not spoolman_url:
            raise ValueError("SPOOLMAN_URL is required")
        if not kx_bridge_url:
            raise ValueError("KX_BRIDGE_URL is required")

        return cls(
            spoolman_url=spoolman_url,
            kx_bridge_url=kx_bridge_url,
            slot_locations=slot_locations,
            poll_interval_seconds=poll_interval_seconds,
            spoolman_api_key=os.getenv("SPOOLMAN_API_KEY") or None,
            kx_bridge_token=os.getenv("KX_BRIDGE_TOKEN") or None,
        )


def _request_json(url, method="GET", body=None, headers=None):
    request_headers = {"Accept": "application/json"}
    if headers:
        request_headers.update(headers)
    encoded_body = None
    if body is not None:
        request_headers["Content-Type"] = "application/json"
        encoded_body = json.dumps(body).encode("utf-8")
    request = Request(url, data=encoded_body, headers=request_headers, method=method)
    with urlopen(request, timeout=15) as response:
        if response.status < 200 or response.status >= 300:
            raise RuntimeError("Unexpected HTTP status {}".format(response.status))
        response_body = response.read()
        if not response_body:
            return None
        return json.loads(response_body.decode("utf-8"))


def fetch_spools(config):
    spools = []
    offset = 0
    headers = {}
    if config.spoolman_api_key:
        headers["X-API-KEY"] = config.spoolman_api_key

    while True:
        query = urlencode({"limit": PAGE_SIZE, "offset": offset})
        page = _request_json(
            "{}/api/v1/spool?{}".format(config.spoolman_url, query),
            headers=headers,
        )
        if not isinstance(page, list):
            raise ValueError("Spoolman returned an unexpected spool list response")
        spools.extend(page)
        if len(page) < PAGE_SIZE:
            return spools
        offset += len(page)


def build_slot_spools(spools, slot_locations):
    spools_by_location = {}
    for spool in spools:
        location = spool.get("location")
        if location in slot_locations:
            spools_by_location.setdefault(location, []).append(spool)

    slot_spools = {}
    for slot, location in enumerate(slot_locations):
        matching_spools = spools_by_location.get(location, [])
        if len(matching_spools) > 1:
            raise ValueError(
                "Location {!r} contains multiple spools; refusing to choose one".format(
                    location
                )
            )
        if not matching_spools:
            continue
        spool_id = matching_spools[0].get("id")
        if isinstance(spool_id, bool) or not isinstance(spool_id, int):
            raise ValueError("Spool at location {!r} has an invalid ID".format(location))
        slot_spools[str(slot)] = spool_id
    return {"slot_spools": slot_spools}


def build_slot_color_signature(spools, slot_locations):
    spools_by_location = {}
    for spool in spools:
        location = spool.get("location")
        if location in slot_locations:
            spools_by_location.setdefault(location, []).append(spool)

    colors = {}
    for slot, location in enumerate(slot_locations):
        matching_spools = spools_by_location.get(location, [])
        if not matching_spools:
            continue
        filament = matching_spools[0].get("filament")
        color = filament.get("color_hex") if isinstance(filament, dict) else None
        colors[str(slot)] = color
    return colors


def _kx_bridge_headers(config):
    headers = {}
    if config.kx_bridge_token:
        headers["Authorization"] = "Bearer {}".format(config.kx_bridge_token)
    return headers


def post_active_spools(config, payload):
    _request_json(
        "{}{}".format(config.kx_bridge_url, KX_BRIDGE_ACTIVE_SPOOLS_PATH),
        method="POST",
        body=payload,
        headers=_kx_bridge_headers(config),
    )


def fetch_active_slot_spools(config):
    response = _request_json(
        "{}{}".format(config.kx_bridge_url, KX_BRIDGE_STATUS_PATH),
        headers=_kx_bridge_headers(config),
    )
    if not isinstance(response, dict):
        raise ValueError("KX Bridge returned an unexpected status response")
    slot_spools = response.get("slot_spools")
    if not isinstance(slot_spools, dict):
        raise ValueError("KX Bridge status response has no slot_spools mapping")
    for slot, spool_id in slot_spools.items():
        if not isinstance(slot, str):
            raise ValueError("KX Bridge returned an invalid slot number")
        if isinstance(spool_id, bool) or not isinstance(spool_id, int):
            raise ValueError("KX Bridge returned an invalid spool ID")
    return slot_spools


def sync_once(config):
    spools = fetch_spools(config)
    payload = build_slot_spools(spools, config.slot_locations)
    colors = build_slot_color_signature(spools, config.slot_locations)
    return payload, colors


def run():
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    config = Config.from_environment()
    last_successful_state = None
    LOGGER.info(
        "Starting sync for %d slots; polling every %d seconds",
        len(config.slot_locations),
        config.poll_interval_seconds,
    )

    while True:
        try:
            payload, colors = sync_once(config)
            state = (payload, colors)
            current_slot_spools = fetch_active_slot_spools(config)
            if (
                state != last_successful_state
                or current_slot_spools != payload["slot_spools"]
            ):
                post_active_spools(config, payload)
                last_successful_state = state
                LOGGER.info("Synchronized active spools: %s", payload["slot_spools"])
        except (OSError, ValueError, RuntimeError) as exc:
            LOGGER.error("Synchronization failed: %s", exc)
        time.sleep(config.poll_interval_seconds)


if __name__ == "__main__":
    run()
