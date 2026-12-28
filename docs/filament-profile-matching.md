# Filament Profile Matching

## Overview

Spoolman KX Bridge Sync can automatically select a filament print profile for each occupied KX Bridge slot using custom fields stored in Spoolman.

This allows a spool's filament information in Spoolman to determine which print profile KX Bridge selects. KX Bridge then makes that profile available to OrcaSlicer.

The synchronization service does not communicate directly with OrcaSlicer. Profile selection is handled through the KX Bridge API.

## How it works

The service uses two optional Spoolman custom fields:

| Custom field | Purpose |
| --- | --- |
| `filament_id` | Identifies a KX Bridge filament profile by its profile ID. |
| `print_profile` | Identifies a profile by its exact name, optionally including its vendor. |

Both fields can be stored in either location:

- On an individual spool (`spool.extra`).
- On the underlying filament definition (`spool.filament.extra`).

If a field is populated on the individual spool, that value takes precedence over the corresponding field on the filament definition.

This makes it possible to use a default profile for a filament type while overriding the profile for a particular spool when needed.

## Profile matching rules

The service uses the following matching process.

### 1. Match by profile ID

If `filament_id` contains a value that matches exactly one available KX Bridge profile, that profile is selected.

A unique ID is sufficient, even if `print_profile` is also populated.

### 2. Resolve duplicate IDs using the profile name

If multiple available profiles share the same ID, the service uses `print_profile` to try to identify exactly one of those profiles.

If the name does not resolve the ambiguity, the service falls back to `Default`.

### 3. Match by profile name

If the ID is missing or does not match an available profile, the service attempts an exact name match using `print_profile`.

The name can be supplied in either format:

```text
Anycubic PLA 0.4 Calibrated
```

or:

```text
Anycubic: Anycubic PLA 0.4 Calibrated
```

Including the vendor is useful when multiple profiles have the same name.

### 4. Fall back to Default

If neither field produces one unambiguous match, the service selects the KX Bridge `Default` profile.

This includes cases where:

- Both fields are empty.
- The ID does not exist and the name does not match.
- The ID is duplicated and the name cannot resolve it.
- The supplied name matches multiple profiles.

The service represents this selection by sending an empty vendor and profile name to KX Bridge.

## Examples

| `filament_id` | `print_profile` | Result |
| --- | --- | --- |
| Valid, unique ID | Empty | Profile selected by ID |
| Valid, unique ID | Different name | Profile selected by ID |
| Duplicate ID | Matching name | Matching profile selected |
| Invalid ID | Valid exact name | Profile selected by name |
| Empty | Valid exact name | Profile selected by name |
| Invalid ID | Invalid name | Default |
| Empty | Empty | Default |
| Duplicate ID | Ambiguous name | Default |

## Empty slots

Profile synchronization only considers configured Spoolman locations that currently contain a spool.

If a location is empty, that slot is omitted from the profile synchronization request. Its existing KX Bridge profile is therefore left unchanged.

This prevents an empty AMS slot from having its profile unnecessarily reset.

## Automatic synchronization and manual changes

The service checks filament profiles during each normal synchronization cycle.

For every occupied configured slot, it:

1. Reads the available profiles from KX Bridge.
2. Reads the current profile assignments for the slots.
3. Determines the desired profile using the Spoolman custom fields.
4. Compares the desired profile with the current KX Bridge assignment.
5. Updates the slot only when a change is needed.

The service also checks the actual KX Bridge state on every cycle. If a profile is manually changed through KX Bridge, the next synchronization cycle restores the profile specified by Spoolman.

Spoolman remains the source of truth for the desired profile assignment.

## Spoolman custom field values

The service reads the fields from Spoolman's `extra` data.

Spoolman's API represents custom field values as JSON-encoded strings. Depending on how the data is displayed, quotation marks may appear escaped in the API response. This is normal.

The synchronization code removes surrounding quotation marks before attempting to match a profile.

Do not manually alter the stored API representation simply because the response displays escaped quotation marks.

## Example configuration

Suppose KX Bridge has the following available profile:

| Vendor | Profile name | Profile ID |
| --- | --- | --- |
| Anycubic | Anycubic PLA 0.4 Calibrated | `AC_PLA_04` |

A Spoolman filament or spool can contain these custom fields:

| Field | Value |
| --- | --- |
| `filament_id` | `AC_PLA_04` |
| `print_profile` | `Anycubic PLA 0.4 Calibrated` |

When that spool is assigned to a configured Spoolman location, the service identifies the matching KX Bridge profile and assigns it to the corresponding slot.

If the profile is later renamed or removed from KX Bridge, the service will no longer find the same match. It will use the name fallback if possible; otherwise, it will select `Default`.

## Important notes

- Profile names and IDs must match the values returned by KX Bridge.
- Matching is exact; the service does not use approximate or fuzzy name matching.
- A profile must have both a vendor and a name to be considered available for matching.
- A unique profile ID takes precedence over the supplied name.
- Spool-level custom field values take precedence over filament-level values.
- Unmatched or ambiguous profiles safely fall back to `Default`.
- Empty slots are not assigned a new profile.
- The service does not create, edit, or delete profiles in KX Bridge. It selects from profiles that already exist there.

## Troubleshooting

### A slot keeps selecting Default

Check the following:

1. Confirm that `filament_id` and/or `print_profile` is populated in Spoolman.
2. Check whether the fields are on the spool or its underlying filament definition.
3. Confirm that the ID or name matches a profile currently available in KX Bridge.
4. If an ID is duplicated, provide a name that uniquely identifies the intended profile.
5. Check the synchronization container logs for errors.

### A manually selected profile changes back

This is expected behaviour. Spoolman is the source of truth, so the service restores the profile specified by its custom fields during the next synchronization cycle.

To make a different profile persist, update the corresponding Spoolman custom field.

### A profile is not available in OrcaSlicer

The service selects profiles through KX Bridge. Confirm that the desired profile exists and is available in KX Bridge, and that KX Bridge is correctly exposing its selected profile to OrcaSlicer.

### Synchronization is not updating profiles

Check that the KX Bridge profile endpoints are accessible and returning valid responses:

- `GET /kx/filament/profiles`
- `GET /kx/filament/slots`
- `POST /kx/filament/slots/{slot}/profile`

The service expects the profile list and slot list to be returned in a `result` field.

Also check the synchronization container logs for connection errors or API failures.
