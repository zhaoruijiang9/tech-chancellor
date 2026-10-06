import io
import json
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pti.tradingagents_budget import (TrialBudget, BudgetStop, historical_rows,
                                     load_deepseek_key, provider_main)


def payload():
    return {'model': 'deepseek-flash', 'max_tokens': 768, 'thinking': {'type': 'disabled'},
            'messages': [{'role': 'user', 'content': 'fixed historical facts'}]}


class TradingAgentsTrialTests(unittest.TestCase):
    def test_reservations_enforce_all_hard_caps_and_unknown_usage_stays_reserved(self):
        for field, value, reason in [('requests', 16, 'REQUEST_CAP'), ('input_tokens', 95999, 'INPUT_TOKEN_CAP'),
                                     ('output_tokens', 12288, 'OUTPUT_TOKEN_CAP'),
                                     ('cost', Decimal('0.24999'), 'USD_COST_CAP')]:
            with self.subTest(cap=field):
                budget = TrialBudget()
                setattr(budget, field, value)
                before = budget.receipt()
                with self.assertRaisesRegex(BudgetStop, reason):
                    budget.reserve(payload())
                self.assertEqual(budget.receipt(), before)
        budget = TrialBudget()
        for _ in range(16):
            budget.reserve(payload())
            budget.reconcile({'usage': {'prompt_tokens': 100, 'completion_tokens': 100}})
        with self.assertRaisesRegex(BudgetStop, 'REQUEST_CAP'):
            budget.reserve(payload())
        self.assertEqual(budget.input_tokens, 1600)
        self.assertEqual(budget.output_tokens, 1600)
        restored = TrialBudget()
        restored.restore(budget.receipt())
        self.assertEqual(restored.receipt(), budget.receipt())
        with self.assertRaisesRegex(BudgetStop, 'REQUEST_CAP'):
            restored.reserve(payload())
        uncertain = TrialBudget()
        bound = uncertain.reserve(payload())
        with self.assertRaisesRegex(BudgetStop, 'PROVIDER_USAGE_UNAVAILABLE'):
            uncertain.reconcile({})
        self.assertEqual(uncertain.input_tokens, bound)
        self.assertEqual(uncertain.output_tokens, 768)

    def test_secret_is_selected_only_from_ignored_channel_and_provider_never_echoes_it(self):
        secret = 'synthetic-key-only'
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'state').mkdir()
            channel = root / 'state/secrets.local.env'
            channel.write_text('OTHER=unused\nDEEPSEEK_API_KEY=' + secret, encoding='utf-8')
            with patch('subprocess.run') as check:
                check.return_value.returncode = 1
                with self.assertRaisesRegex(ValueError, 'MUST_BE_GIT_IGNORED'):
                    load_deepseek_key(root)
                check.return_value.returncode = 0
                self.assertEqual(load_deepseek_key(root), secret)
            output = io.StringIO()
            response = json.dumps({'secret_reflection': secret}).encode()
            with patch.dict('os.environ', {'DEEPSEEK_API_KEY': secret}), \
                    patch('sys.stdin', io.StringIO(json.dumps({'body': payload()}) + '\n')), \
                    patch('sys.stdout', output), patch('urllib.request.build_opener') as opener:
                opener.return_value.open.return_value.__enter__.return_value.read.return_value = response
                provider_main()
            self.assertNotIn(secret, output.getvalue())
            self.assertEqual(json.loads(output.getvalue().splitlines()[-1])['reason'], 'PROVIDER_RESPONSE_REJECTED')
            self.assertEqual(channel.read_text(), 'OTHER=unused\nDEEPSEEK_API_KEY=' + secret)

    def test_changed_or_future_historical_snapshot_is_rejected_before_model_call(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'input.csv'
            path.write_text('Date,Close\n2025-08-01,999\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'FROZEN_HISTORICAL_INPUT_CHANGED'):
                historical_rows(path)
