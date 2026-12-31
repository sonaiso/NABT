"""Fixed profile dispatch; profile data cannot select an import or checker."""
from . import linguistic_profile


def _owner(profile_id):
    if profile_id in linguistic_profile.profile_ids():
        return linguistic_profile
    from . import method_profile
    if profile_id in method_profile.profile_ids():
        return method_profile
    from nabt.cognitive_fde import framework_profile
    if profile_id in framework_profile.profile_ids():
        return framework_profile
    from nabt.cognitive_fde import goals_profile
    if profile_id in goals_profile.profile_ids():
        return goals_profile
    from nabt.cognitive_fde import evidence_sufficiency
    if profile_id in evidence_sufficiency.profile_ids():
        return evidence_sufficiency
    raise ValueError('Unknown installed FDE profile')


def profile_ids():
    from . import method_profile
    from nabt.cognitive_fde import framework_profile, goals_profile, evidence_sufficiency
    return (tuple(linguistic_profile.profile_ids()) + tuple(method_profile.profile_ids())
            + tuple(framework_profile.profile_ids()) + tuple(goals_profile.profile_ids())
            + tuple(evidence_sufficiency.profile_ids()))


def build_profile(profile_id):
    return _owner(profile_id).build_profile(profile_id)


def check_witness(profile, witness_id):
    return _owner(profile['metadata']['profile_id']).check_witness(profile, witness_id)


def algebraic_residual(profile, target_key=None):
    return _owner(profile['metadata']['profile_id']).algebraic_residual(profile, target_key)


def concept_map(profile):
    return _owner(profile['metadata']['profile_id']).concept_map(profile)


def goals_snapshot(profile, target=None):
    owner = _owner(profile['metadata']['profile_id'])
    if not hasattr(owner, 'goals_snapshot'):
        return None
    from nabt.cognitive_fde.goals_contract import cumulative_goals
    return cumulative_goals(profile, None if target is None else [target])


def sufficiency_snapshot(profile,target=None):
    owner = _owner(profile["metadata"]["profile_id"])
    return owner.sufficiency_snapshot(profile,target) if hasattr(owner,"sufficiency_snapshot") else None
