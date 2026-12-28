"""KX Bridge v1.0.0-rc2 filament profile synchronization helpers.

Spoolman fields: filament_id and print_profile, on spool.extra or filament.extra.
"""

PROFILE_LIST_PATH = '/kx/filament/profiles'
PROFILE_SLOTS_PATH = '/kx/filament/slots'


def _field(spool, key):
    for obj in (spool, spool.get('filament') or {}):
        extra = obj.get('extra') or {}
        value = extra.get(key)
        if isinstance(value, str):
            value = value.strip()
            while len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1].strip()
            if value:
                return value
    return ''


def desired_profiles(spools, locations):
    result = {}
    for index, location in enumerate(locations):
        matches = [s for s in spools if s.get('location') == location]
        if len(matches) > 1:
            raise ValueError('Location {!r} contains multiple spools'.format(location))
        if matches:
            spool = matches[0]
            result[str(index)] = {
                'id': _field(spool, 'filament_id'),
                'name': _field(spool, 'print_profile'),
            }
    return result


def match_profile(requested, available):
    """Resolve only unambiguous IDs/names; otherwise return empty mapping.

    If both fields are present, name disambiguates an ID shared by profiles.
    A name can be written as 'Vendor: Name' to disambiguate duplicate names.
    """
    fid = requested.get('id', '').strip()
    name = requested.get('name', '').strip()
    profiles = [p for p in available if isinstance(p, dict) and p.get('name') and p.get('vendor')]
    if fid:
        by_id = [p for p in profiles if p.get('id') == fid]
        if len(by_id) == 1:
            return {'vendor': by_id[0]['vendor'], 'name': by_id[0]['name']}
        if len(by_id) > 1 and name:
            profiles = by_id
        elif len(by_id) > 1:
            return {'vendor': '', 'name': ''}
        # If ID is invalid, a valid name can still be used.
    if name:
        exact = [p for p in profiles if p['name'] == name or '{}: {}'.format(p['vendor'], p['name']) == name]
        if len(exact) == 1:
            return {'vendor': exact[0]['vendor'], 'name': exact[0]['name']}
    return {'vendor': '', 'name': ''}


def sync_profiles(config, spools, request_json, headers):
    """Read actual bridge state each cycle; repair manual dropdown changes.

    request_json is the existing main._request_json function.
    """
    desired = desired_profiles(spools, config.slot_locations)
    if not desired:
        return
    base = config.kx_bridge_url
    profile_response = request_json(base + PROFILE_LIST_PATH, headers=headers)
    slot_response = request_json(base + PROFILE_SLOTS_PATH, headers=headers)
    profiles = profile_response.get('result') if isinstance(profile_response, dict) else None
    slots = slot_response.get('result') if isinstance(slot_response, dict) else None
    if not isinstance(profiles, list) or not isinstance(slots, list):
        raise ValueError('KX Bridge returned invalid filament profile/slot response')
    current = {str(s['slot_index']): s for s in slots if isinstance(s, dict) and 'slot_index' in s}
    for slot, requested in desired.items():
        if slot not in current:
            raise ValueError('KX Bridge has no filament profile slot {}'.format(slot))
        target = match_profile(requested, profiles)
        existing = current[slot]
        if (existing.get('filament_vendor') or '') == target['vendor'] and (existing.get('filament_name') or '') == target['name']:
            continue
        request_json('{}/{}/{}/profile'.format(base, PROFILE_SLOTS_PATH.lstrip('/'), slot),
                     method='POST', body=target, headers=headers)
