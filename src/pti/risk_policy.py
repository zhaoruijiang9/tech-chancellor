"""Independent value and risk judgments; missing controls are actionable, not bans."""

from __future__ import annotations


def evaluate_risk_policy(contract: dict, evidence: dict | None = None,
                         controls: dict | None = None) -> dict:
    evidence, controls = evidence or {}, controls or {}
    credentials = contract.get('credential_requirements')
    credential_state = ('UNKNOWN' if credentials is None or credentials == ['UNKNOWN'] or credentials == ('UNKNOWN',)
                        else 'REQUIRED' if credentials else 'NONE')
    dimensions = {
        'execution': ('CODE' if contract.get('runtime_type') in {'CLI', 'NODE', 'PYTHON'}
                      else 'REFERENCE' if contract.get('runtime_type') == 'REFERENCE' else 'UNKNOWN'),
        'dependencies': contract.get('dependency_mode', 'UNKNOWN'),
        'network': contract.get('network_policy', 'UNKNOWN'),
        'credentials': credential_state,
        'persistence': contract.get('execution_mode', 'UNKNOWN'),
        'host_access': contract.get('host_access', 'UNKNOWN'),
        'privilege': contract.get('privilege', 'UNKNOWN'),
        'data_sensitivity': contract.get('data_sensitivity', 'UNKNOWN'),
    }
    tier = 0 if dimensions['execution'] == 'REFERENCE' else 1
    required, missing, human = [], [], []

    def require(name, present, approval=False):
        required.append(name)
        if not present:
            missing.append(name)
        if approval:
            human.append(name)

    if tier:
        if dimensions['execution'] == 'UNKNOWN':
            require('EXECUTION_BEHAVIOR_REVIEW', False)
        require('VERIFIED_CONTAINER_BACKEND', controls.get('backend') is True)
        require('PINNED_REVIEWED_SOURCE', evidence.get('source_reviewed') is True)
        require('BOUNDED_RESOURCES_AND_RO_MOUNTS', True)
        require('TEARDOWN_AND_ROLLBACK', True)
        if dimensions['dependencies'] != 'NONE':
            require('CONTAINER_DEPENDENCY_BUILD', controls.get('dependency_build') is True)
            require('DEPENDENCY_PROVENANCE', evidence.get('lock_verified') is True)
            if dimensions['dependencies'] != 'LOCKED':
                require('DEPENDENCY_RESOLUTION_REVIEW', False, True)
        if contract.get('lifecycle_policy') != 'DISABLED':
            require('LIFECYCLE_REVIEW', False, True)
        if contract.get('build_network_policy') == 'BUILD_ONLY':
            require('CONTROLLED_BUILD_EGRESS', controls.get('public_egress') is True)
        if dimensions['network'] == 'UNKNOWN':
            require('REVIEW_UNKNOWN_NETWORK', False)
        elif dimensions['network'] != 'NONE':
            tier = max(tier, 2)
            require('CONTROLLED_PUBLIC_EGRESS', controls.get('public_egress') is True)
            require('EXPLICIT_NETWORK_PURPOSE', bool(contract.get('network_purpose')))
        for behavior in evidence.get('unknown_behaviors', []):
            require('REVIEW_UNKNOWN_' + str(behavior).upper(), False)
    if dimensions['credentials'] == 'UNKNOWN':
        require('REVIEW_UNKNOWN_CREDENTIALS', False)
    elif dimensions['credentials'] != 'NONE':
        tier = max(tier, 3)
        require('CREDENTIAL_CHANNEL', False, True)
    if dimensions['persistence'] == 'UNKNOWN':
        require('REVIEW_UNKNOWN_PERSISTENCE', False)
    elif dimensions['persistence'] != 'ONE_SHOT':
        tier = max(tier, 3)
        require('SERVICE_LIFECYCLE', False, True)
    if evidence.get('sensitive_behavior'):
        tier = 4
        require('SENSITIVE_SOURCE_BEHAVIOR_APPROVAL', False, True)
    for dimension, safe, control in (
            ('host_access', {'NO_HOST_ACCESS', 'EXPLICIT_READ_ONLY_INPUT', 'EXPLICIT_OUTPUT'}, 'SENSITIVE_HOST_APPROVAL'),
            ('privilege', {'UNPRIVILEGED'}, 'SENSITIVE_PRIVILEGE_OR_DATA_APPROVAL'),
            ('data_sensitivity', {'PUBLIC'}, 'SENSITIVE_PRIVILEGE_OR_DATA_APPROVAL')):
        if dimensions[dimension] not in safe:
            if dimensions[dimension] != 'UNKNOWN':
                tier = max(tier, 4)
            require('REVIEW_UNKNOWN_' + dimension.upper() if dimensions[dimension] == 'UNKNOWN' else control,
                    False, dimensions[dimension] != 'UNKNOWN')
    eligible = not missing and not human and tier < 3
    promotion = eligible and all(evidence.get(key) is True for key in
                                ('functional_pass', 'cleanup_pass', 'rollback_pass'))
    promotion = promotion and evidence.get('evaluation') == 'IMPROVED'
    return {'model': 'RISK_TIERED_V1', 'risk_tier': tier, 'risk_dimensions': dimensions,
            'risk_tier_is_lower_bound': 'UNKNOWN' in dimensions.values() or bool(evidence.get('unknown_behaviors')),
            'qualification_state': 'INCOMPLETE' if missing else 'COMPLETE',
            'value_decision': evidence.get('value_decision', 'NOT_EVALUATED'),
            'required_controls': list(dict.fromkeys(required)), 'missing_controls': list(dict.fromkeys(missing)),
            'auto_validation_eligible': eligible, 'auto_promotion_eligible': bool(promotion),
            'human_approval_required': bool(human), 'human_gate_reasons': list(dict.fromkeys(human)),
            'execution_profile': 'NPM_BUILD_OFFLINE' if tier == 1 and dimensions['dependencies'] != 'NONE'
                                 else 'CONTROLLED_PUBLIC_EGRESS' if tier == 2 else 'BOUNDED_OFFLINE' if tier == 1
                                 else 'MODEL_ONLY_HUMAN_GATE' if tier >= 3 else 'REFERENCE_ONLY',
            'why_blocked': '; '.join(missing) or ('VALUE_EVALUATION_REQUIRED' if not promotion else '')}
