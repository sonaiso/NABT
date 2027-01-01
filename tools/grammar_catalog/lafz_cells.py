"""Installed raw-cell owner adapter; externally accessible only via NTP.

The request supplies source bytes and explicit occurrence spans, never proof,
license, executable, neural model or acceptance claims. The raw owner retains
its exact ENCODING_ONLY result and all DEFER/residual information.
"""
from copy import deepcopy
import re

from nabt import lafz_raw_cells as owner
from tools.evidence_lifecycle_v1 import ResourceLimit

SCHEMA = 'nabt.lafz-cells.request.v2'
REQUIRED = frozenset(('schema', 'raw_hex', 'source_id', 'source_version', 'occurrences'))
OPTIONAL = frozenset(('profile_id',))


def _decode(payload):
    if (type(payload) is not dict or not REQUIRED <= payload.keys()
            or set(payload) - REQUIRED - OPTIONAL or payload['schema'] != SCHEMA):
        raise ValueError('Lafz cells requires the installed closed request schema')
    raw_hex = payload['raw_hex']
    if type(raw_hex) is not str:
        raise ValueError('Lafz raw_hex must be a canonical lowercase hex string')
    if len(raw_hex) > 2 * owner.MAX_BYTES:
        raise ResourceLimit('SOURCE_RESOURCE_LIMIT')
    if re.fullmatch(r'(?:[0-9a-f]{2})*', raw_hex) is None:
        raise ValueError('NONCANONICAL_RAW_HEX')
    if type(payload['occurrences']) is not list:
        raise ValueError('Lafz occurrences must be an explicit JSON list')
    if len(payload['occurrences']) > owner.MAX_OCCURRENCES:
        raise ResourceLimit('OCCURRENCE_RESOURCE_LIMIT')
    profile_id = payload.get('profile_id', owner.PROFILE_ID)
    if type(profile_id) is not str or profile_id != owner.PROFILE_ID:
        raise ValueError('UNKNOWN_INSTALLED_PROFILE')
    return bytes.fromhex(raw_hex), {
        'source_id': payload['source_id'], 'source_version': payload['source_version'],
        'occurrences': payload['occurrences'], 'profile_id': profile_id,
    }


def _project(payload):
    raw, request = _decode(payload)
    try:
        return owner.project(raw, **request)
    except owner.ProjectionError as error:
        if error.status == 'RESOURCE_LIMIT':
            raise ResourceLimit(error.code) from error
        raise ValueError(error.code) from error


def validate(payload):
    # The pure bounded projection checks byte/scalar/profile-cluster boundaries.
    # It does not load native owners, mutable models or lexical evidence.
    _project(payload)
    return deepcopy(payload)


def evaluate(payload):
    # No caller result enters this computation. Gateway admission independently
    # replays the same installed owner through the original gateway.run path.
    return _project(payload)
