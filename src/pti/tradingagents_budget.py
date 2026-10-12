"""Budget and secret channel for the one authorized historical DeepSeek trial."""
import json
import csv
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import urllib.error
import urllib.request
from decimal import Decimal

MODEL = 'deepseek-flash'
MAX_REQUESTS = 128
MAX_INPUT = 1_000_000
MAX_OUTPUT = 120_000
MAX_EACH_OUTPUT = 4096
HARD_USD = Decimal('2.00')
INPUT_RATE = Decimal('0.30') / 1_000_000
OUTPUT_RATE = Decimal('1.20') / 1_000_000
SNAPSHOT_SHA = '8e4026ba46270bb5e344f0bab3253c5bb792cbf399ea89a35d26f9c58785f270'


def historical_rows(path):
    raw = Path(path).read_bytes()
    # Only the public market snapshot is hashed; never the secret channel.
    if hashlib.sha256(raw).hexdigest() != SNAPSHOT_SHA:
        raise ValueError('FROZEN_HISTORICAL_INPUT_CHANGED')
    rows = list(csv.DictReader(raw.decode().splitlines()))
    if (len(rows) != 251 or any(row['Date'] > '2025-07-31' for row in rows)
            or rows[-1]['Date'] != '2025-07-31'):
        raise ValueError('HISTORICAL_INPUT_SCOPE_REJECTED')
    return rows


class BudgetStop(ValueError):
    pass


class TrialBudget:
    def __init__(self):
        self.requests = self.input_tokens = self.output_tokens = 0
        self.cost = Decimal(0)
        self.pending = None
        self.records = []

    def restore(self, receipt):
        """Continue this owned trial without replenishing any paid allowance."""
        records = receipt['records']
        requests = receipt['requests']
        inputs = sum(r['input_tokens'] for r in records)
        outputs = sum(r['output_tokens'] for r in records)
        cost = inputs * INPUT_RATE + outputs * OUTPUT_RATE
        if (self.requests or receipt.get('pending_reservation') or requests != len(records)
                or not 0 <= requests <= MAX_REQUESTS or not 0 <= inputs <= MAX_INPUT
                or not 0 <= outputs <= MAX_OUTPUT or cost > HARD_USD
                or inputs != receipt['input_tokens'] or outputs != receipt['output_tokens']
                or cost != Decimal(receipt['peak_cost_upper_bound_usd'])
                or any(r['request'] != i + 1 or r['input_tokens'] < 0
                       or not 0 <= r['output_tokens'] <= MAX_EACH_OUTPUT for i, r in enumerate(records))):
            raise BudgetStop('INVALID_RESUME_RECEIPT')
        self.requests, self.input_tokens, self.output_tokens, self.cost = requests, inputs, outputs, cost
        self.records = list(records)

    def reserve(self, payload):
        if self.pending is not None:
            raise BudgetStop('OUTSTANDING_REQUEST')
        output_bound = payload.get('max_tokens')
        if (payload.get('model') != MODEL or payload.get('stream', False)
                or payload.get('n', 1) != 1 or isinstance(output_bound, bool)
                or not isinstance(output_bound, int) or not 1 <= output_bound <= MAX_EACH_OUTPUT
                or payload.get('thinking') != {'type': 'disabled'}):
            raise BudgetStop('FROZEN_MODEL_SETTINGS_REQUIRED')
        messages = payload.get('messages')
        if not isinstance(messages, list) or not messages or len(messages) > 100:
            raise BudgetStop('BOUNDED_TEXT_MESSAGES_REQUIRED')
        if any(not isinstance(m.get('content'), (str, type(None))) for m in messages):
            raise BudgetStop('TEXT_ONLY_INPUT_REQUIRED')
        # Byte-level ceiling: byte-BPE text cannot need more tokens than its
        # UTF-8 bytes. Add generous framing/schema overhead rather than relying
        # on a character-ratio estimate or a tokenizer from a different model.
        bound = len(json.dumps(payload, ensure_ascii=False).encode()) + 2048 + 64 * len(messages)
        reserved_cost = bound * INPUT_RATE + output_bound * OUTPUT_RATE
        if self.requests >= MAX_REQUESTS:
            raise BudgetStop('REQUEST_CAP')
        if self.input_tokens + bound > MAX_INPUT:
            raise BudgetStop('INPUT_TOKEN_CAP')
        if self.output_tokens + output_bound > MAX_OUTPUT:
            raise BudgetStop('OUTPUT_TOKEN_CAP')
        if self.cost + reserved_cost > HARD_USD:
            raise BudgetStop('USD_COST_CAP')
        self.requests += 1
        self.pending = (bound, output_bound, reserved_cost)
        return bound

    def reconcile(self, response):
        if self.pending is None:
            raise BudgetStop('NO_REQUEST_RESERVATION')
        usage = response.get('usage', {})
        values = [usage.get('prompt_tokens'), usage.get('completion_tokens')]
        if any(isinstance(v, bool) or not isinstance(v, int) or v < 0 for v in values):
            self.hold_uncertain()
            raise BudgetStop('PROVIDER_USAGE_UNAVAILABLE')
        inputs, outputs = values
        bound, output_bound, _ = self.pending
        if inputs > bound or outputs > output_bound:
            self.hold_uncertain()
            raise BudgetStop('PROVIDER_USAGE_EXCEEDED_RESERVATION')
        peak_cost = inputs * INPUT_RATE + outputs * OUTPUT_RATE
        self.input_tokens += inputs
        self.output_tokens += outputs
        self.cost += peak_cost
        self.records.append({'request': self.requests, 'input_tokens': inputs, 'output_tokens': outputs,
                             'output_reserved': output_bound,
                             'finish_reason': response.get('choices', [{}])[0].get('finish_reason'),
                             'model': response.get('model'),
                             'input_reserved': bound, 'peak_cost_upper_bound_usd': str(peak_cost),
                             'prompt_cache_hit_tokens': usage.get('prompt_cache_hit_tokens', 0),
                             'prompt_cache_miss_tokens': usage.get('prompt_cache_miss_tokens', inputs)})
        self.pending = None

    def hold_uncertain(self):
        if self.pending:
            inputs, outputs, cost = self.pending
            self.input_tokens += inputs
            self.output_tokens += outputs
            self.cost += cost
            self.pending = None

    def receipt(self):
        pending = self.pending or (0, 0, Decimal(0))
        return {'requests': self.requests, 'input_tokens': self.input_tokens, 'output_tokens': self.output_tokens,
                'peak_cost_upper_bound_usd': str(self.cost), 'records': self.records,
                'cost_is_provider_invoice': False, 'pending_reservation': self.pending is not None,
                'reserved_input_total': self.input_tokens + pending[0],
                'reserved_output_total': self.output_tokens + pending[1],
                'reserved_peak_cost_usd': str(self.cost + pending[2])}


def load_deepseek_key(root):
    """Return only the selected env entry; never persist, print or hash it."""
    from .protected_roots import check_target
    root = Path(root).absolute()
    path = root / 'state/secrets.local.env'
    if check_target(root, path) != path:
        raise ValueError('SECRET_CHANNEL_LINK_REJECTED')
    ignored = subprocess.run(['git', '-C', str(root), 'check-ignore', '--quiet', '--', 'state/secrets.local.env'],
                             env={k: os.environ[k] for k in ('SystemRoot', 'WINDIR', 'PATH') if k in os.environ},
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if ignored.returncode != 0:
        raise ValueError('SECRET_CHANNEL_MUST_BE_GIT_IGNORED')
    if not path.is_file():
        return None
    if path.stat().st_size > 8192:
        raise ValueError('SECRET_CHANNEL_TOO_LARGE')
    selected = None
    with path.open(encoding='utf-8-sig') as handle:
        for line in handle:
            name, sep, value = line.strip().removeprefix('export ').partition('=')
            if sep and name.strip() == 'DEEPSEEK_API_KEY':
                if selected is not None:
                    raise ValueError('DUPLICATE_DEEPSEEK_KEY')
                selected = value.strip()
                if len(selected) >= 2 and selected[0] == selected[-1] and selected[0] in '\"\'':
                    selected = selected[1:-1]
    return selected or None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, *args):
        return None


def provider_main():
    """The sole key-bearing child: fixed DeepSeek endpoint, no tools or SDK."""
    key = os.environ.pop('DEEPSEEK_API_KEY', '')
    budget = TrialBudget()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    for line in sys.stdin:
        packet = json.loads(line)
        if packet.get('type') == 'resume':
            budget.restore(packet['budget'])
            print(json.dumps({'type': 'resumed', 'budget': budget.receipt()}), flush=True)
            continue
        if packet.get('type') == 'finish':
            print(json.dumps({'type': 'ledger', 'budget': budget.receipt()}), flush=True)
            break
        try:
            if not key:
                raise BudgetStop('WAITING_FOR_LOCAL_DEEPSEEK_KEY')
            payload = packet['body']
            budget.reserve(payload)
            print(json.dumps({'type': 'reserved', 'budget': budget.receipt()}), flush=True)
            request = urllib.request.Request('https://api.deepseek.com/chat/completions',
                data=json.dumps(payload, ensure_ascii=False).encode(),
                headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key})
            with opener.open(request, timeout=180) as response:
                raw = response.read(131073)
            if len(raw) > 131072 or key.encode() in raw:
                raise BudgetStop('PROVIDER_RESPONSE_REJECTED')
            body = json.loads(raw)
            budget.reconcile(body)
            reply = {'type': 'response', 'body': body, 'budget': budget.receipt()}
        except urllib.error.HTTPError as error:
            budget.hold_uncertain()
            reply = {'type': 'error', 'reason': 'PROVIDER_HTTP_' + str(error.code), 'budget': budget.receipt()}
        except Exception as error:
            budget.hold_uncertain()
            # Never emit exception text, HTTP bodies or request headers.
            reason = str(error) if isinstance(error, BudgetStop) else type(error).__name__
            reply = {'type': 'error', 'reason': reason, 'budget': budget.receipt()}
        print(json.dumps(reply), flush=True)
        if reply['type'] == 'error':
            break
    key = ''


if __name__ == '__main__':
    provider_main()
