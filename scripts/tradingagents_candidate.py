"""One fixed offline TradingAgents graph and one same-model direct baseline."""
import contextlib
import json
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace

sys.path.insert(0, '/candidate')
from pti_tradingagents_budget import historical_rows

AS_OF = '2025-07-31'
SCOPE = ('AAPL / Apple Inc., stock, historical research as of 2025-07-31. '
         'Only the fixed supplied raw OHLCV and indicators are evidence. '
         'No news, fundamentals, later observations or remembered real-world events may be used. '
         'State such matters as UNKNOWN. Separate verified facts from inference. '
         'No real portfolio, account, broker, order or financial return claim.')
PROTOCOL = sys.stdout


def emit(value):
    PROTOCOL.write(json.dumps(value, ensure_ascii=False) + '\n')
    PROTOCOL.flush()


def main(dry=False, resume=False):
    import httpx
    import pandas as pd
    from stockstats import wrap
    from tradingagents.llm_clients.openai_client import DeepSeekChatOpenAI
    import tradingagents.graph.trading_graph as graph_module
    import tradingagents.agents.tools as tools
    import tradingagents.dataflows.vendors.yahoo.snapshot as snapshot
    from tradingagents.default_config import DEFAULT_CONFIG

    class FlashClient(DeepSeekChatOpenAI):
        def _get_request_payload(self, input_, *, stop=None, **kwargs):
            payload = super()._get_request_payload(input_, stop=stop, **kwargs)
            # This SDK now emits OpenAI's newer field; the frozen DeepSeek
            # chat-completions path uses max_tokens instead.
            payload['max_tokens'] = payload.pop('max_completion_tokens', 4096)
            return payload

        def with_structured_output(self, *args, **kwargs):
            # The paid run showed this source/model returning free text to the
            # typed request, then making another model call. Select upstream's
            # supported free-text path at binding time: one call per role.
            raise NotImplementedError('Scoped Flash trial uses single-call free text')

    assert 'DEEPSEEK_API_KEY' not in os.environ
    assert not Path('/var/run/docker.sock').exists()
    rows = historical_rows('/candidate/historical.csv')
    frame = pd.DataFrame(rows)
    frame['Date'] = pd.to_datetime(frame['Date'])
    for col in ['Open', 'High', 'Low', 'Close', 'Volume']:
        frame[col] = pd.to_numeric(frame[col])
    tool_calls = []

    def fixed_ohlcv(symbol, as_of_date, **kwargs):
        if symbol != 'AAPL' or str(as_of_date) > AS_OF:
            raise ValueError('FROZEN_INPUT_ONLY')
        return frame[frame['Date'] <= pd.Timestamp(as_of_date)].copy()

    def fixed_route(kind, symbol, *args):
        if kind == 'get_stock_data':
            start, end = args
            selected = fixed_ohlcv(symbol, end)
            selected = selected[selected['Date'] >= pd.Timestamp(start)]
            result = 'Frozen public raw OHLCV; no later data.\n' + selected.to_csv(index=False)
        elif kind == 'get_indicators':
            indicator, current, look_back = args
            selected = fixed_ohlcv(symbol, current)
            dates = selected['Date'].copy()
            data = wrap(selected)
            values = pd.DataFrame({'Date': dates, indicator: data[indicator].to_numpy()})
            start = pd.Timestamp(current) - pd.Timedelta(days=max(1, int(look_back)))
            values = values[values['Date'] >= start]
            result = f'Frozen {symbol} {indicator}, as of {current}; {len(values)} dated rows\n' + values.to_csv(index=False)
        else:
            raise ValueError('NO_VENDOR_FALLBACK')
        tool_calls.append({'tool': kind, 'as_of': str(args[1]), 'symbol': symbol})
        return result

    snapshot.load_ohlcv = fixed_ohlcv
    tools.route_to_vendor = fixed_route
    original_snapshot = tools.build_verified_market_snapshot

    def verified(symbol, current, look_back):
        tool_calls.append({'tool': 'get_verified_market_snapshot', 'as_of': current, 'symbol': symbol})
        return original_snapshot(symbol, current, look_back)

    tools.build_verified_market_snapshot = verified

    class Relay(httpx.BaseTransport):
        def handle_request(self, request):
            if request.url.host != 'api.deepseek.com' or request.url.path != '/chat/completions':
                raise ValueError('FIXED_PROVIDER_ONLY')
            payload = json.loads(request.content)
            emit({'type': 'request', 'phase': phase, 'body': payload})
            reply = json.loads(sys.stdin.readline())
            if reply['type'] != 'response':
                raise RuntimeError(reply.get('reason', 'PROVIDER_FAILED'))
            return httpx.Response(200, json=reply['body'], request=request)

    client = httpx.Client(transport=Relay(), timeout=180, trust_env=False)
    llm = FlashClient(model='deepseek-flash', api_key='not-a-real-key',
        base_url='https://api.deepseek.com', http_client=client, max_tokens=4096, max_retries=0,
        extra_body={'thinking': {'type': 'disabled'}})
    graph_module.create_tier_client = lambda config, tier, **extra: SimpleNamespace(get_llm=lambda: llm)
    config = {**DEFAULT_CONFIG, 'llm_provider': 'deepseek', 'quick_think_llm': 'deepseek-flash',
        'deep_think_llm': 'deepseek-flash', 'max_debate_rounds': 1, 'max_risk_discuss_rounds': 1,
        'max_tool_rounds': 3, 'max_recur_limit': 32, 'llm_max_retries': 0, 'max_tokens': 4096,
        'checkpoint_enabled': False, 'results_dir': '/output/results', 'data_cache_dir': '/output/cache',
        'memory_log_path': '/output/memory.md',
        'data_vendors': {k: 'frozen_snapshot_only' for k in DEFAULT_CONFIG['data_vendors']},
        'tool_vendors': {}, 'output_language': 'English'}
    graph = graph_module.TradingAgentsGraph(selected_analysts=['market'], debug=False, config=config)
    graph.resolve_instrument_context = lambda *args: SCOPE
    graph._memory_step = lambda state: {'past_context': '', 'memory_note': 'Fresh trial; settlement/reflection disabled.'}
    # The compiled graph captured the old bound method; recompile this one-shot
    # graph so even a fresh empty log never enters settlement/vendor code.
    graph.workflow = graph.graph_setup.setup_graph(['market'], memory_node=graph._memory_step)
    graph.graph = graph.workflow.compile()
    facts = snapshot.build_verified_market_snapshot('AAPL', AS_OF, 30)
    facts += '\n' + fixed_route('get_stock_data', 'AAPL', '2024-07-31', AS_OF)
    indicator_names = ['close_10_ema', 'close_50_sma', 'close_200_sma', 'rsi', 'boll',
                       'boll_ub', 'boll_lb', 'macd', 'macds', 'macdh', 'atr', 'vwma']
    derived_rows = fixed_ohlcv('AAPL', AS_OF)
    derived_dates = derived_rows['Date'].copy()
    derived = wrap(derived_rows)
    for indicator in indicator_names:
        derived[indicator]
    dated = pd.DataFrame({'Date': derived_dates,
                         **{k: derived[k].to_numpy() for k in indicator_names}})
    dated = dated[dated['Date'] >= pd.Timestamp(AS_OF) - pd.Timedelta(days=60)]
    facts += '\nSame-source technical indicator series, last 60 calendar days:\n'
    facts += dated.to_csv(index=False)
    emit({'type': 'facts', 'text': facts, 'rows': len(rows), 'as_of': AS_OF})
    if dry:
        from pti_tradingagents_budget import TrialBudget
        checked = []

        def capture(request):
            payload = json.loads(request.content)
            TrialBudget().reserve(payload)
            checked.append(True)
            return httpx.Response(200, json={'id': 'offline-check', 'object': 'chat.completion',
                'model': 'deepseek-flash', 'choices': [{'index': 0, 'finish_reason': 'stop',
                    'message': {'role': 'assistant', 'content': 'offline SDK check'}}],
                'usage': {'prompt_tokens': 1, 'completion_tokens': 1}}, request=request)

        offline = FlashClient(model='deepseek-flash', api_key='not-a-real-key',
            base_url='https://api.deepseek.com', max_tokens=4096, max_retries=0,
            extra_body={'thinking': {'type': 'disabled'}},
            http_client=httpx.Client(transport=httpx.MockTransport(capture), trust_env=False))
        offered_tools = __import__('tradingagents.agents.analysts.market_analyst', fromlist=['TOOLS']).TOOLS
        offline.bind_tools(offered_tools).invoke('offline SDK check; do not call a provider')
        probe = fixed_route('get_indicators', 'AAPL', 'rsi', AS_OF, 60)
        import csv
        checked_rows = list(csv.DictReader(probe.split('\n', 1)[1].splitlines()))
        assert len(checked_rows) == len(dated) > 30
        assert checked_rows[-1]['Date'] == AS_OF
        assert checked == [True]
        emit({'type': 'result', 'status': 'DRY_RUN_PASS', 'rows': len(rows), 'facts': facts,
              'tools': [t.name for t in offered_tools], 'sdk_budget_payload_check': 'PASS',
              'real_key_in_candidate': False, 'network': 'NONE'})
        return
    started = time.monotonic()
    phase = 'baseline'
    if resume and Path('/candidate/baseline.json').is_file():
        saved = json.loads(Path('/candidate/baseline.json').read_text(encoding='utf-8'))
        baseline = SimpleNamespace(content=saved['text'])
        baseline_seconds = saved['seconds']
        baseline_finish = saved.get('finish_reason')
    else:
        baseline = llm.invoke([{'role': 'system', 'content': SCOPE}, {'role': 'user', 'content':
        'Provide a complete market research report using these fixed input facts. Include verified facts, '
        'bull and bear hypotheses, reconcile disagreement, uncertainty, risk and a final research judgment. '
        'Use enough detail to support the full judgment, roughly 800-1400 words. Prioritize completing all sections '
        'over repeating tables. Explain conflicting signals, plausible alternative readings, what would change the '
        'judgment, and what is unknown. Include data provenance, numeric checks and limitations of technical inference. '
            'Use explicit Fact/Inference labels and cite concrete dates/values. No profitability claims.\n' + facts}])
        baseline_seconds = round(time.monotonic() - started, 3)
        baseline_finish = baseline.response_metadata.get('finish_reason')
    emit({'type': 'baseline', 'text': baseline.content, 'seconds': baseline_seconds,
          'finish_reason': baseline_finish})
    phase = 'tradingagents'
    started = time.monotonic()
    state, signal = graph.propagate('AAPL', AS_OF, portfolio=None)
    reports = {k: state.get(k) for k in ['market_report', 'investment_debate_state',
        'trader_investment_plan', 'risk_debate_state', 'final_trade_decision', 'memory_note']}
    graph.save_reports(state, 'AAPL', save_path='/output/reports', html=False)
    emit({'type': 'result', 'status': 'WORKFLOW_COMPLETED', 'reports': reports,
          'baseline': baseline.content, 'baseline_seconds': baseline_seconds,
          'candidate_seconds': round(time.monotonic() - started, 3), 'signal': signal,
          'tool_calls': tool_calls, 'input_rows': 251, 'as_of': AS_OF,
          'real_key_in_candidate': False, 'direct_network': 'NONE'})


if __name__ == '__main__':
    try:
        with contextlib.redirect_stdout(sys.stderr):
            main('--dry' in sys.argv, '--resume' in sys.argv)
    except Exception as error:
        emit({'type': 'failure', 'error_type': type(error).__name__, 'reason': str(error)[:200]})
        raise SystemExit(1)
