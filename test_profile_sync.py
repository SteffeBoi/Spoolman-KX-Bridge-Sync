import unittest
from unittest.mock import Mock
from types import SimpleNamespace
from profile_sync import desired_profiles, match_profile, sync_profiles

LOC = ['S1', 'S2']
PROFILES = [
    {'id': 'P123', 'vendor': 'SUNLU', 'name': 'PLA+'},
    {'id': 'SHARED', 'vendor': 'A', 'name': 'Matte'},
    {'id': 'SHARED', 'vendor': 'B', 'name': 'Silk'},
]

class ProfileSyncTests(unittest.TestCase):
    def test_spool_and_filament_extra(self):
        spools = [{'location': 'S1', 'extra': {'filament_id': 'P123'},
                   'filament': {'extra': {'print_profile': 'PLA+'}}}]
        self.assertEqual(desired_profiles(spools, LOC)['0'], {'id': 'P123', 'name': 'PLA+'})

    def test_unique_id(self):
        self.assertEqual(match_profile({'id': 'P123'}, PROFILES), {'vendor': 'SUNLU', 'name': 'PLA+'})

    def test_duplicate_id_uses_name(self):
        self.assertEqual(match_profile({'id': 'SHARED', 'name': 'Silk'}, PROFILES), {'vendor': 'B', 'name': 'Silk'})

    def test_ambiguous_and_missing_go_generic(self):
        self.assertEqual(match_profile({'id': 'SHARED'}, PROFILES), {'vendor': '', 'name': ''})
        self.assertEqual(match_profile({'name': 'unknown'}, PROFILES), {'vendor': '', 'name': ''})

    def test_posts_only_when_changed(self):
        config = SimpleNamespace(kx_bridge_url='http://bridge', slot_locations=LOC)
        responses = [{'result': PROFILES}, {'result': [{'slot_index': 0, 'filament_vendor': '', 'filament_name': ''}]}]
        req = Mock(side_effect=responses + [None])
        sync_profiles(config, [{'location': 'S1', 'extra': {'filament_id': 'P123'}}], req, {})
        self.assertEqual(req.call_count, 3)
        self.assertEqual(req.call_args.kwargs['body'], {'vendor': 'SUNLU', 'name': 'PLA+'})

if __name__ == '__main__':
    unittest.main()
