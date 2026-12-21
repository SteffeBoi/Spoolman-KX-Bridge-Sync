import unittest
from unittest.mock import patch

from main import (
    Config,
    build_slot_spools,
    color_hex_to_rgb,
    fetch_ams_slots,
    fetch_active_slot_spools,
    fetch_spools,
    post_active_spools,
    run,
    set_active_slot_filament,
    sync_once,
)


LOCATIONS = [
    "AnycubicKobraX S1",
    "AnycubicKobraX S2",
    "AnycubicKobraX S3",
    "AnycubicKobraX S4",
]


class BuildSlotSpoolsTests(unittest.TestCase):
    def test_maps_spools_to_slots_and_clears_empty_locations(self):
        spools = [
            {"id": 23, "location": "AnycubicKobraX S1"},
            {"id": 5, "location": "AnycubicKobraX S2"},
            {"id": 13, "location": "AnycubicKobraX S3"},
            {"id": 10, "location": "AnycubicKobraX S4"},
            {"id": 99, "location": "Storage"},
        ]

        self.assertEqual(
            build_slot_spools(spools, LOCATIONS),
            {"slot_spools": {"0": 23, "1": 5, "2": 13, "3": 10}},
        )
        self.assertEqual(
            build_slot_spools(spools[:1], LOCATIONS),
            {"slot_spools": {"0": 23}},
        )
        self.assertEqual(
            build_slot_spools([], LOCATIONS),
            {"slot_spools": {}},
        )

    def test_refuses_ambiguous_location(self):
        spools = [
            {"id": 23, "location": "AnycubicKobraX S1"},
            {"id": 24, "location": "AnycubicKobraX S1"},
        ]

        with self.assertRaisesRegex(ValueError, "multiple spools"):
            build_slot_spools(spools, LOCATIONS)

    def test_refuses_non_integer_spool_id(self):
        with self.assertRaisesRegex(ValueError, "invalid ID"):
            build_slot_spools(
                [{"id": "23", "location": "AnycubicKobraX S1"}],
                LOCATIONS,
            )

    def test_converts_spoolman_hex_color_to_rgb(self):
        self.assertEqual(color_hex_to_rgb("#12a0FF", LOCATIONS[0]), [18, 160, 255])
        self.assertIsNone(color_hex_to_rgb(None, LOCATIONS[0]))

    def test_refuses_invalid_spoolman_color(self):
        with self.assertRaisesRegex(ValueError, "six-digit hex color"):
            color_hex_to_rgb("#1234", LOCATIONS[0])


class SpoolmanApiTests(unittest.TestCase):
    def setUp(self):
        self.config = Config(
            spoolman_url="http://spoolman:8000",
            kx_bridge_url="https://bridge.example",
            slot_locations=LOCATIONS,
            poll_interval_seconds=30,
            spoolman_api_key="spoolman-secret",
            kx_bridge_token="bridge-secret",
        )

    @patch("main._request_json", return_value=[{"id": 23, "location": LOCATIONS[0]}])
    def test_fetches_spools_with_api_key_and_paging_parameters(self, request_json):
        self.assertEqual(fetch_spools(self.config), [{"id": 23, "location": LOCATIONS[0]}])
        request_json.assert_called_once_with(
            "http://spoolman:8000/api/v1/spool?limit=100&offset=0",
            headers={"X-API-KEY": "spoolman-secret"},
        )

    @patch("main._request_json")
    def test_posts_slot_mapping_to_kx_bridge(self, request_json):
        payload = {"slot_spools": {"0": 23}}

        post_active_spools(self.config, payload)

        request_json.assert_called_once_with(
            "https://bridge.example/kx/spoolman/active-spool",
            method="POST",
            body=payload,
            headers={"Authorization": "Bearer bridge-secret"},
        )

    @patch("main._request_json", return_value={"slot_spools": {"0": 23}})
    def test_reads_current_slot_mapping_from_status_endpoint(self, request_json):
        self.assertEqual(fetch_active_slot_spools(self.config), {"0": 23})
        request_json.assert_called_once_with(
            "https://bridge.example/kx/spoolman/status",
            headers={"Authorization": "Bearer bridge-secret"},
        )

    @patch(
        "main._request_json",
        return_value={
            "ams_slots": [
                {"global_index": 0, "type": "PLA", "color": [255, 0, 0]}
            ]
        },
    )
    def test_reads_current_ams_slot_color_from_printer_state(self, request_json):
        self.assertEqual(
            fetch_ams_slots(self.config),
            {"0": {"type": "PLA", "color": [255, 0, 0]}},
        )
        request_json.assert_called_once_with(
            "https://bridge.example/api/state",
            headers={"Authorization": "Bearer bridge-secret"},
        )

    @patch("main._request_json")
    def test_posts_material_and_rgb_color_to_ams_slot_endpoint(self, request_json):
        set_active_slot_filament(self.config, 0, "PETG", [255, 0, 0])
        request_json.assert_called_once_with(
            "https://bridge.example/api/ams/set_slot",
            method="POST",
            body={"index": 0, "type": "PETG", "color": [255, 0, 0]},
            headers={"Authorization": "Bearer bridge-secret"},
        )

    @patch("main.fetch_spools")
    def test_sync_once_tracks_material_and_color_changes(self, fetch):
        fetch.side_effect = [
            [
                {
                    "id": 23,
                    "location": LOCATIONS[0],
                    "filament": {"color_hex": "#FF0000", "material": "PLA"},
                }
            ],
            [
                {
                    "id": 23,
                    "location": LOCATIONS[0],
                    "filament": {"color_hex": "00FF00", "material": "PETG"},
                }
            ],
        ]

        first_state = sync_once(self.config)
        second_state = sync_once(self.config)

        self.assertEqual(first_state[0], second_state[0])
        self.assertEqual(
            first_state[1],
            {"0": {"color": [255, 0, 0], "material": "PLA"}},
        )
        self.assertEqual(
            second_state[1],
            {"0": {"color": [0, 255, 0], "material": "PETG"}},
        )

    def test_sync_loop_repairs_manual_mapping_changes(self):
        payload = {"slot_spools": {"0": 23}}
        with (
            patch("main.Config.from_environment", return_value=self.config),
            patch("main.sync_once", return_value=(payload, {})),
            patch(
                "main.fetch_active_slot_spools",
                side_effect=[{"0": 23}, {"0": 99}],
            ),
            patch("main.fetch_ams_slots", return_value={}),
            patch("main.post_active_spools") as post_active_spools_mock,
            patch("main.time.sleep", side_effect=[None, KeyboardInterrupt]),
        ):
            with self.assertRaises(KeyboardInterrupt):
                run()

        post_active_spools_mock.assert_called_once_with(self.config, payload)

    def test_sync_loop_updates_material_and_color_when_they_differ(self):
        payload = {"slot_spools": {"0": 23}}
        settings = {"0": {"color": [255, 0, 0], "material": "PETG"}}
        with (
            patch("main.Config.from_environment", return_value=self.config),
            patch("main.sync_once", return_value=(payload, settings)),
            patch("main.fetch_active_slot_spools", return_value={"0": 23}),
            patch("main.fetch_ams_slots") as fetch_slots_mock,
            patch("main.post_active_spools") as post_active_spools_mock,
            patch("main.set_active_slot_filament") as set_filament_mock,
            patch("main.time.sleep", side_effect=[None, None, KeyboardInterrupt]),
        ):
            fetch_slots_mock.side_effect = [
                {"0": {"type": "PLA", "color": [255, 0, 0]}},
                {"0": {"type": "PETG", "color": [0, 0, 255]}},
                {"0": {"type": "PETG", "color": [255, 0, 0]}},
            ]
            with self.assertRaises(KeyboardInterrupt):
                run()

        self.assertEqual(post_active_spools_mock.call_count, 0)
        self.assertEqual(set_filament_mock.call_count, 2)
        set_filament_mock.assert_called_with(
            self.config, 0, "PETG", [255, 0, 0]
        )


if __name__ == "__main__":
    unittest.main()
