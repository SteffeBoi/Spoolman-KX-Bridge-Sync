"""Regression tests for the integrated Spoolman/KX Bridge synchronization."""
import unittest
from unittest.mock import patch
from main import (Config, build_slot_spools, build_slot_filament_signature,
                  color_hex_to_rgb, fetch_ams_slots, fetch_active_slot_spools,
                  fetch_spools, post_active_spools, set_active_slot_filament,
                  sync_cycle, sync_once, run)

LOCATIONS = ['AnycubicKobraX S1', 'AnycubicKobraX S2',
             'AnycubicKobraX S3', 'AnycubicKobraX S4']

class MainTests(unittest.TestCase):
    def setUp(self):
        self.config = Config('http://spoolman:8000', 'https://bridge.example',
                             LOCATIONS, 30, 'spoolman-secret', 'bridge-secret')

    def test_slot_mapping_and_empty(self):
        spools = [{'id': 23, 'location': LOCATIONS[0]},
                  {'id': 5, 'location': LOCATIONS[1]}]
        self.assertEqual(build_slot_spools(spools, LOCATIONS),
                         {'slot_spools': {'0': 23, '1': 5}})
        self.assertEqual(build_slot_spools([], LOCATIONS), {'slot_spools': {}})

    def test_duplicate_location_rejected(self):
        with self.assertRaisesRegex(ValueError, 'multiple spools'):
            build_slot_spools([{'id': 1, 'location': LOCATIONS[0]},
                               {'id': 2, 'location': LOCATIONS[0]}], LOCATIONS)

    def test_invalid_id_rejected(self):
        with self.assertRaisesRegex(ValueError, 'invalid ID'):
            build_slot_spools([{'id': '23', 'location': LOCATIONS[0]}], LOCATIONS)

    def test_colors(self):
        self.assertEqual(color_hex_to_rgb('#12a0FF', LOCATIONS[0]), [18, 160, 255])
        self.assertIsNone(color_hex_to_rgb(None, LOCATIONS[0]))
        with self.assertRaisesRegex(ValueError, 'six-digit'):
            color_hex_to_rgb('#1234', LOCATIONS[0])

    @patch('main._request_json', return_value=[{'id': 23, 'location': LOCATIONS[0]}])
    def test_fetch_spools(self, request):
        fetch_spools(self.config)
        request.assert_called_once_with(
            'http://spoolman:8000/api/v1/spool?limit=100&offset=0',
            headers={'X-API-KEY': 'spoolman-secret'})

    @patch('main._request_json')
    def test_post_active(self, request):
        payload = {'slot_spools': {'0': 23}}
        post_active_spools(self.config, payload)
        request.assert_called_once_with('https://bridge.example/kx/spoolman/active-spool',
            method='POST', body=payload, headers={'Authorization': 'Bearer bridge-secret'})

    @patch('main._request_json', return_value={'slot_spools': {'0': 23}})
    def test_status(self, request):
        self.assertEqual(fetch_active_slot_spools(self.config), {'0': 23})

    @patch('main._request_json', return_value={'ams_slots': [
        {'global_index': 0, 'type': 'PLA', 'color': [255, 0, 0]}]})
    def test_ams_state(self, request):
        self.assertEqual(fetch_ams_slots(self.config),
                         {'0': {'type': 'PLA', 'color': [255, 0, 0]}})

    @patch('main._request_json')
    def test_set_filament(self, request):
        set_active_slot_filament(self.config, 0, 'PETG', [255, 0, 0])
        request.assert_called_once_with('https://bridge.example/api/ams/set_slot',
            method='POST', body={'index': 0, 'type': 'PETG', 'color': [255, 0, 0]},
            headers={'Authorization': 'Bearer bridge-secret'})

    def test_filament_signature(self):
        spools = [{'id': 23, 'location': LOCATIONS[0],
                   'filament': {'color_hex': '#FF0000', 'material': 'PETG'}}]
        self.assertEqual(build_slot_filament_signature(spools, LOCATIONS),
                         {'0': {'color': [255, 0, 0], 'material': 'PETG'}})

    @patch('main.fetch_spools')
    def test_sync_once_compatibility(self, fetch):
        fetch.return_value = [{'id': 23, 'location': LOCATIONS[0],
                               'filament': {'color_hex': '#FF0000', 'material': 'PLA'}}]
        payload, settings = sync_once(self.config)
        self.assertEqual(payload['slot_spools'], {'0': 23})
        self.assertEqual(settings['0']['material'], 'PLA')

    @patch('main.sync_profiles')
    @patch('main.set_active_slot_filament')
    @patch('main.post_active_spools')
    @patch('main.fetch_ams_slots')
    @patch('main.fetch_active_slot_spools')
    def test_cycle_updates_spool_material_then_profile(self, status, ams, post, set_filament, profiles):
        spools = [{'id': 23, 'location': LOCATIONS[0],
                   'filament': {'color_hex': '#FF0000', 'material': 'PETG'}}]
        status.return_value = {'0': 99}
        ams.return_value = {'0': {'type': 'PLA', 'color': [0, 0, 255]}}
        sync_cycle(self.config, spools)
        post.assert_called_once_with(self.config, {'slot_spools': {'0': 23}})
        set_filament.assert_called_once_with(self.config, 0, 'PETG', [255, 0, 0])
        profiles.assert_called_once()
        self.assertEqual(profiles.call_args.args[1], spools)

    @patch('main.sync_profiles')
    @patch('main.set_active_slot_filament')
    @patch('main.post_active_spools')
    @patch('main.fetch_ams_slots', return_value={'0': {'type': 'PLA', 'color': [255, 0, 0]}})
    @patch('main.fetch_active_slot_spools', return_value={'0': 23})
    def test_cycle_does_not_repost_unchanged_settings(self, status, ams, post, set_filament, profiles):
        spools = [{'id': 23, 'location': LOCATIONS[0],
                   'filament': {'color_hex': '#FF0000', 'material': 'PLA'}}]
        sync_cycle(self.config, spools)
        post.assert_not_called()
        set_filament.assert_not_called()
        profiles.assert_called_once()

    def test_run_polls_and_sleeps(self):
        with (patch('main.Config.from_environment', return_value=self.config),
              patch('main.fetch_spools', return_value=[]) as fetch,
              patch('main.sync_cycle') as cycle,
              patch('main.time.sleep', side_effect=KeyboardInterrupt)):
            with self.assertRaises(KeyboardInterrupt):
                run()
        fetch.assert_called_once_with(self.config)
        cycle.assert_called_once_with(self.config, [])

if __name__ == '__main__':
    unittest.main()
