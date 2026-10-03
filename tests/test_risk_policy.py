import unittest

from pti.secure_execution import ExecutionContract, SandboxRejected


def contract(**changes):
    return ExecutionContract.from_dict({
        'sandbox_backend': 'DOCKER_WSL2_LINUX', 'sandbox_image': 'node@sha256:' + 'a' * 64,
        'source_pin': 'b' * 40, 'runtime_type': 'NODE', 'contract_version': 2,
        'runtime_ecosystem': 'NPM', 'dependency_mode': 'LOCKED',
        'build_network_policy': 'BUILD_ONLY', 'command': ['node', '/home/node/build/main.js'],
        'expected_outputs': ['result.txt'], **changes})


class RiskPolicyTests(unittest.TestCase):
    def test_unknown_execution_and_sensitive_reference_fail_closed(self):
        from pti.risk_policy import evaluate_risk_policy
        unknown = evaluate_risk_policy({})
        self.assertEqual(unknown['risk_tier'], 1)
        self.assertEqual(unknown['qualification_state'], 'INCOMPLETE')
        self.assertTrue(unknown['risk_tier_is_lower_bound'])
        self.assertFalse(unknown['auto_validation_eligible'])
        self.assertNotIn('CREDENTIAL_CHANNEL', unknown['required_controls'])
        self.assertNotIn('SERVICE_LIFECYCLE', unknown['required_controls'])
        safe = {'runtime_type': 'REFERENCE', 'host_access': 'NO_HOST_ACCESS',
                'privilege': 'UNPRIVILEGED', 'data_sensitivity': 'PUBLIC',
                'credential_requirements': [], 'execution_mode': 'ONE_SHOT'}
        self.assertEqual(evaluate_risk_policy(safe)['risk_tier'], 0)
        result = evaluate_risk_policy({**safe, 'data_sensitivity': 'SENSITIVE'})
        self.assertEqual(result['risk_tier'], 4)
        self.assertFalse(result['auto_validation_eligible'])

    def test_v2_locked_dependencies_are_tier_one_not_permanent_reject(self):
        from pti.risk_policy import evaluate_risk_policy
        spec = contract()
        result = evaluate_risk_policy(spec.to_dict(), {'lock_verified': True, 'source_reviewed': True},
                                      {'backend': True, 'dependency_build': True, 'public_egress': True})
        self.assertEqual(result['risk_tier'], 1)
        self.assertTrue(result['auto_validation_eligible'])
        self.assertFalse(result['auto_promotion_eligible'])

    def test_network_is_separate_from_dependencies_and_value(self):
        from pti.risk_policy import evaluate_risk_policy
        result = evaluate_risk_policy(contract(network_policy='PUBLIC_EGRESS').to_dict(),
                                     {'value_decision': 'REFERENCE_ONLY'})
        self.assertEqual(result['risk_tier'], 2)
        self.assertEqual(result['value_decision'], 'REFERENCE_ONLY')
        self.assertIn('CONTROLLED_PUBLIC_EGRESS', result['missing_controls'])

    def test_contract_keeps_credential_service_host_privilege_gates(self):
        from pti.risk_policy import evaluate_risk_policy
        for changes, tier in (({'credential_requirements': ['API_KEY']}, 3),
                              ({'execution_mode': 'EPHEMERAL_SERVICE'}, 3),
                              ({'execution_mode': 'PERSISTENT_SERVICE'}, 3),
                              ({'host_access': 'SELECTED_USER_FILES'}, 4),
                              ({'privilege': 'ADMIN'}, 4),
                              ({'data_sensitivity': 'SENSITIVE'}, 4)):
            result = evaluate_risk_policy(contract(**changes).to_dict())
            self.assertEqual(result['risk_tier'], tier)
            self.assertTrue(result['human_approval_required'])
            self.assertFalse(result['auto_validation_eligible'])

    def test_unknowns_and_unlocked_are_review_not_permanent_ban(self):
        from pti.risk_policy import evaluate_risk_policy
        for change, code in (({'dependency_mode': 'UNLOCKED'}, 'DEPENDENCY_RESOLUTION_REVIEW'),
                             ({'lifecycle_policy': 'UNKNOWN'}, 'LIFECYCLE_REVIEW'),
                             ({'credential_requirements': ['UNKNOWN']}, 'REVIEW_UNKNOWN_CREDENTIALS')):
            result = evaluate_risk_policy(contract(**change).to_dict())
            self.assertFalse(result['auto_validation_eligible'])
            self.assertIn(code, result['required_controls'])

    def test_unknown_dimensions_and_behaviors_do_not_invent_high_risk(self):
        from pti.risk_policy import evaluate_risk_policy
        for field in ('runtime_type', 'network_policy', 'execution_mode', 'host_access', 'privilege', 'data_sensitivity'):
            result = evaluate_risk_policy(contract().to_dict() | {field: 'UNKNOWN'})
            self.assertEqual(result['risk_tier'], 1, field)
            self.assertEqual(result['qualification_state'], 'INCOMPLETE')
            self.assertFalse(result['auto_validation_eligible'])
        result = evaluate_risk_policy(contract().to_dict(), {'unknown_behaviors': ['network_or_agent']})
        self.assertEqual(result['risk_tier'], 1)
        self.assertTrue(result['risk_tier_is_lower_bound'])

    def test_invalid_v2_fields_and_legacy_network_rejected(self):
        for changes in ({'build_network_policy': 'HOST'}, {'dependency_mode': 'ARBITRARY'},
                        {'runtime_ecosystem': 'PIP'}, {'environment_policy': 'INHERIT_HOST'},
                        {'network_policy': 'ALLOWLIST'}, {'cleanup': 'KEEP_CONTAINER'}):
            with self.subTest(changes=changes), self.assertRaises(SandboxRejected):
                contract(**changes)
        with self.assertRaises(SandboxRejected):
            contract(contract_version=1, network_policy='PUBLIC_EGRESS')
