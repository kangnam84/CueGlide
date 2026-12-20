"""Dictionary invariants; no desktop, model, or network access."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MESSAGES = json.loads((ROOT / 'cueglide/hud/i18n/messages.json').read_text(encoding='utf-8'))


def test_language_key_sets():
    assert set(MESSAGES) == {'ko', 'en', 'ja', 'zh'}
    assert all(set(values) == set(MESSAGES['ko']) for values in MESSAGES.values())


def test_no_empty_values():
    for lang, values in MESSAGES.items():
        for key, value in values.items():
            assert isinstance(value, str) and value.strip(), (lang, key)


def test_embedded_dictionary_matches():
    source = (ROOT / 'cueglide/hud/static/i18n.js').read_text(encoding='utf-8')
    embedded, _ = json.JSONDecoder().raw_decode(source.split('window.DOKKAEBI_MESSAGES = ', 1)[1])
    assert embedded == MESSAGES


def test_placeholder_parity():
    for key, value in MESSAGES['ko'].items():
        expected = sorted(re.findall(r'\{\w+\}', value))
        for lang in MESSAGES:
            assert sorted(re.findall(r'\{\w+\}', MESSAGES[lang][key])) == expected, (lang, key)


def test_required_server_and_guide_keys():
    required = {'server.tool.' + name for name in ('list_windows', 'open_app', 'focus_window', 'find', 'highlight', 'move_pointer', 'click', 'type_text', 'press_keys', 'look', 'done')}
    required |= {'tour.' + name for name in ('core','command','mode','context','telemetry','next','skip','done','replay','progress')}
    assert required <= MESSAGES['ko'].keys()


def test_second_round_server_placeholders():
    expected = {
        'server.tool.unknown': set(),
        'server.error.not_found': set(),
        'server.error.verify': set(),
        'server.approval.app': {'{app}'},
        'server.approval.window': {'{title}'},
        'server.approval.target': {'{name}', '{role}'},
        'server.approval.text': {'{text}'},
        'server.approval.keys': {'{keys}'},
        'server.vision.clicked': set(),
        'server.windows.list': {'{titles}'},
    }
    for lang, values in MESSAGES.items():
        for key, placeholders in expected.items():
            assert key in values, (lang, key)
            assert set(re.findall(r'\{\w+\}', values[key])) == placeholders, (lang, key)


def test_ui_catalog_coverage():
    """Cover literal call sites, DOM attributes, and known dynamic families."""
    js = (ROOT / 'cueglide/hud/static/hud.js').read_text(encoding='utf-8')
    html = (ROOT / 'cueglide/hud/static/index.html').read_text(encoding='utf-8')
    keys = set(re.findall(r'''\bt\(\s*['"]([a-zA-Z][\w.-]*[\w])['"]\s*[,)]''', js))
    keys.update(re.findall(r'''data-(?:hud-)?i18n(?:-placeholder|-aria|-title)?=['"]([^'"]+)['"]''', html))
    keys.update(re.findall(r'''hudText\.(?:ko|en|ja|zh)\[['"]([^'"]+)['"]\]''', js))
    keys.update('status.' + state for state in ('idle','listening','thinking','acting','waiting'))
    keys.update('depth.' + depth + suffix for depth in ('fast','balanced','deep') for suffix in ('','Help'))
    for lang, values in MESSAGES.items():
        assert not keys - values.keys(), (lang, sorted(keys - values.keys()))


def test_green_fallback_keys_migrated():
    js = (ROOT / 'cueglide/hud/static/hud.js').read_text(encoding='utf-8')
    initial = js.split('const hudText=', 1)[1].split(';', 1)[0]
    for lang, body in re.findall(r'(ko|en|ja|zh):\{([^}]+)\}', initial):
        keys = re.findall(r"'([^']+)':'[^']*'", body)
        assert set(keys) <= MESSAGES[lang].keys()
    for lang, key in re.findall(r'''hudText\.(ko|en|ja|zh)\[['"]([^'"]+)['"]\]''', js):
        assert key in MESSAGES[lang], (lang, key)


def test_server_name_limit_translation():
    for values in MESSAGES.values():
        assert '16' in values['server.agent.name_invalid']
        assert '40' not in values['server.agent.name_invalid']
        assert values['server.agent.council_denied']


def test_platform_error_available():
    for values in MESSAGES.values():
        assert values['server.error.platform'].strip()


def test_region_and_voice_keys():
    required = {
        'server.error.stale_target', 'server.error.region_expired',
        'server.approval.region', 'server.approval.replace',
        'voice.listening', 'voice.thinking', 'voice.speaking', 'voice.exit',
        'composer.region', 'status.selecting',
    }
    required.update('region.' + key for key in (
        'selecting', 'label', 'clear', 'expired', 'small', 'cancelled',
        'failed', 'unknownApp', 'preview', 'ask', 'click', 'summarize'))
    for lang, values in MESSAGES.items():
        assert required <= values.keys(), lang
        assert set(re.findall(r'\{\w+\}', values['server.approval.region'])) == {'{x}', '{y}'}


def test_no_controllable_window_messages():
    for values in MESSAGES.values():
        assert values['server.windows.no_controllable'].strip()
        assert set(re.findall(r'\{\w+\}', values['server.windows.filtered_empty'])) == {'{count}'}


def test_input_focus_dialog_messages():
    for values in MESSAGES.values():
        assert values['server.error.input_unverified'].strip()
        assert values['server.error.focus_target'].strip()
        assert set(re.findall(r'\{\w+\}', values['server.error.dialog'])) == {'{title}'}


def test_target_and_window_guidance():
    for values in MESSAGES.values():
        for key in ('server.error.find_first', 'server.error.window_query'):
            assert values[key].strip()
            assert not re.findall(r'\{\w+\}', values[key])


def test_completion_summary_placeholders():
    expected = {
        'server.agent.completed_input': {'{target}', '{text}'},
        'server.agent.completed_action': {'{target}', '{action}'},
        'server.agent.input_target': set(),
        'server.agent.limit_summary': {'{summary}'},
    }
    for lang, values in MESSAGES.items():
        for key, placeholders in expected.items():
            assert values[key].strip(), (lang, key)
            assert set(re.findall(r'\{\w+\}', values[key])) == placeholders, (lang, key)


def test_selection_approval_message():
    for values in MESSAGES.values():
        assert values['server.approval.selection'].strip()
        assert not re.findall(r'\{\w+\}', values['server.approval.selection'])


def test_model_failure_and_wait_messages():
    for values in MESSAGES.values():
        assert set(re.findall(r'\{\w+\}', values['server.error.model_failed'])) == {'{model}'}
        assert values['server.tool.wait_for'].strip()
        assert not re.findall(r'\{\w+\}', values['server.tool.wait_for'])


def test_server_reference_coverage():
    import ast
    sources = [(ROOT / 'cueglide/hud' / name).read_text(encoding='utf-8')
               for name in ('agent.py', 'tools.py')]
    required = set()
    for source in sources:
        required.update(key for key in re.findall(r'''['"](server\.[\w.]+)['"]''', source)
                        if not key.endswith('.'))
        required.update('server.error.' + code for code in re.findall(
            r'''DesktopError\(['"]([^'"]+)['"]''', source))
    tree = ast.parse(sources[1])
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == 'PARAMS' and isinstance(node.value, ast.Dict):
                required.update('server.tool.' + ast.literal_eval(key) for key in node.value.keys)
            if (isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name)
                    and target.value.id == 'PARAMS' and isinstance(target.slice, ast.Constant)):
                required.add('server.tool.' + target.slice.value)
    for lang, values in MESSAGES.items():
        assert not required - values.keys(), (lang, sorted(required - values.keys()))


def test_step_budget_placeholders():
    expected = {
        'settings.maxSteps.label': set(),
        'settings.maxSteps.help': set(),
        'settings.maxSteps.adminCap': {'{n}'},
        'activity.budget': {'{used}', '{limit}'},
        'chip.continue': set(),
        'server.agent.limit_reached': {'{used}', '{limit}', '{summary}'},
        'server.agent.limit_admin': {'{admin}'},
    }
    for lang, values in MESSAGES.items():
        for key, placeholders in expected.items():
            assert values[key].strip(), (lang, key)
            assert set(re.findall(r'\{\w+\}', values[key])) == placeholders, (lang, key)


def test_navigation_approval_placeholders():
    expected = {
        'approval.allowTurn': set(),
        'server.tool.navigate': set(),
        'server.approval.navigate': {'{url}'},
        'server.approval.url_risky': {'{reason}'},
    }
    for lang, values in MESSAGES.items():
        for key, placeholders in expected.items():
            assert values[key].strip(), (lang, key)
            assert set(re.findall(r'\{\w+\}', values[key])) == placeholders, (lang, key)


def test_saved_approval_rule_placeholders():
    expected = {
        'approval.always': set(),
        'approval.alwaysHigh': set(),
        'settings.rules.title': set(),
        'settings.rules.empty': set(),
        'settings.rules.uses': {'{n}', '{when}'},
        'settings.rules.adminOff': set(),
        'activity.autoRule': set(),
    }
    for lang, values in MESSAGES.items():
        for key, placeholders in expected.items():
            assert values[key].strip(), (lang, key)
            assert set(re.findall(r'\{\w+\}', values[key])) == placeholders, (lang, key)


def test_mode_and_approval_reason_placeholders():
    keys = ('mode.default', 'mode.careful', 'mode.default.help',
            'mode.careful.help', 'approval.reason.unpermitted',
            'approval.reason.sensitive')
    for lang, values in MESSAGES.items():
        for key in keys:
            assert values[key].strip(), (lang, key)
            expected = {'{reason}'} if key == 'approval.reason.sensitive' else set()
            assert set(re.findall(r'\{\w+\}', values[key])) == expected, (lang, key)


def test_frequent_approval_suggestions():
    keys = ('approval.frequentHint', 'settings.suggestions.title',
            'settings.suggestions.empty', 'settings.suggestions.dismiss')
    for lang, values in MESSAGES.items():
        for key in keys:
            assert values[key].strip(), (lang, key)
            expected = {'{n}'} if key == 'approval.frequentHint' else set()
            assert set(re.findall(r'\{\w+\}', values[key])) == expected, (lang, key)


def test_unlimited_sessions_and_stop_reasons():
    expected = {
        'settings.maxSteps.unlimited': set(),
        'settings.maxSteps.helpUnlimited': set(),
        'activity.budgetUnlimited': {'{used}'},
        'context.meter': {'{percent}'},
        'context.compacting': set(),
    }
    expected.update({'session.' + name: set() for name in (
        'title', 'new', 'switch', 'rename', 'archive', 'archived', 'active',
        'empty', 'readOnly', 'titlePlaceholder', 'handoff')})
    expected.update({'server.agent.' + name: {'{summary}'} for name in (
        'stop_repeat', 'stop_no_progress', 'stop_watchdog', 'stop_cancelled')})
    for lang, values in MESSAGES.items():
        for key, placeholders in expected.items():
            assert values[key].strip(), (lang, key)
            assert set(re.findall(r'\{\w+\}', values[key])) == placeholders, (lang, key)
    for key in expected:
        if key.startswith('server.agent.stop_'):
            assert '실행 한도' not in MESSAGES['ko'][key]


def test_phase_two_session_and_prompt_keys():
    keys = {
        'session.search', 'session.starred', 'session.star', 'session.unstar',
        'session.needsReask', 'session.pending', 'model.fallback', 'context.estimated',
    }
    keys.update('session.execution.' + state for state in ('idle', 'running', 'interrupted', 'error'))
    keys.update('prompts.' + name for name in ('title', 'add', 'insert', 'delete', 'empty', 'text'))
    for lang, values in MESSAGES.items():
        for key in keys:
            assert values[key].strip(), (lang, key)
            expected = {'{from}', '{to}'} if key == 'model.fallback' else set()
            assert set(re.findall(r'\{\w+\}', values[key])) == expected, (lang, key)


def test_mini_window_messages():
    for lang, values in MESSAGES.items():
        for key in ('window.mini', 'window.full', 'window.topmost', 'window.miniHint'):
            assert values[key].strip(), (lang, key)
            assert not re.findall(r'\{\w+\}', values[key]), (lang, key)


def test_endpoint_settings_messages():
    names = ('title', 'add', 'edit', 'delete', 'test', 'name', 'kind', 'openai',
             'acp', 'baseUrl', 'command', 'args', 'model', 'vision', 'enabled',
             'apiKey', 'keyHint', 'hasKey', 'noKey', 'save', 'cancel', 'testing',
             'testSuccess', 'testFailed', 'empty', 'onboarding', 'myServers',
             'urlHint', 'modelHint', 'acpHint')
    for lang, values in MESSAGES.items():
        for name in names:
            key = 'endpoints.' + name
            assert values[key].strip(), (lang, key)
        assert 'https://vllm.example.invalid/v1' in values['endpoints.urlHint']


def test_account_pool_messages():
    names = ('title', 'add', 'label', 'provider', 'configDir', 'configDirHint',
             'plan', 'priority', 'enabled', 'usage5h', 'usage7d', 'resetsAt',
             'status.ready', 'status.limited', 'status.needsLogin', 'status.disabled',
             'login', 'loginHint', 'copy', 'strategy', 'strategy.stay', 'strategy.first',
             'strategy.spread', 'strategy.expiringFirst', 'threshold', 'empty',
             'up', 'down', 'delete')
    for lang, values in MESSAGES.items():
        for name in names:
            key = 'accounts.' + name
            assert values[key].strip(), (lang, key)
            expected = {'{time}'} if name in ('resetsAt', 'status.limited') else set()
            assert set(re.findall(r'\{\w+\}', values[key])) == expected, (lang, key)
        assert values['approval.sensitiveKeyboard'].strip()


def test_action_claim_guard_messages():
    for lang, values in MESSAGES.items():
        assert set(re.findall(r'\{\w+\}', values['server.agent.not_performed'])) == {'{reason}'}, lang
        assert values['server.agent.claim_guard'].strip(), lang
        assert not re.findall(r'\{\w+\}', values['server.agent.claim_guard']), lang


def test_partial_input_message():
    for lang, values in MESSAGES.items():
        assert values['server.error.partial_input'].strip(), lang
        assert set(re.findall(r'\{\w+\}', values['server.error.partial_input'])) == {'{readback}'}, lang


def test_verification_messages():
    for lang, values in MESSAGES.items():
        for key in ('verify.ok', 'verify.changed', 'verify.final', 'verify.drift'):
            assert values[key].strip(), (lang, key)
            expected = {'{labels}'} if key in ('verify.changed', 'verify.drift') else set()
            assert set(re.findall(r'\{\w+\}', values[key])) == expected, (lang, key)


def test_verification_error_messages():
    for lang, values in MESSAGES.items():
        for key in ('server.error.verification_changed', 'server.error.verification_unavailable'):
            assert values[key].strip(), (lang, key)
            assert not re.findall(r'\{\w+\}', values[key]), (lang, key)


def test_ambiguous_target_message():
    for lang, values in MESSAGES.items():
        assert values['server.error.ambiguous'].strip(), lang
        assert not re.findall(r'\{\w+\}', values['server.error.ambiguous']), lang


def test_implausible_vision_box_message():
    for lang, values in MESSAGES.items():
        assert values['server.error.vision_box_implausible'].strip(), lang
        assert not re.findall(r'\{\w+\}', values['server.error.vision_box_implausible']), lang


def test_vision_label_messages():
    for lang, values in MESSAGES.items():
        for key in ('server.error.vision_label_mismatch', 'server.error.vision_label_absent'):
            assert values[key].strip(), (lang, key)
            assert not re.findall(r'\{\w+\}', values[key]), (lang, key)


def test_action_outcome_placeholders():
    expected = {
        'server.agent.action_denied': {'{target}', '{action}'},
        'server.agent.action_failed': {'{target}', '{action}', '{reason}'},
    }
    for lang, values in MESSAGES.items():
        for key, placeholders in expected.items():
            assert values[key].strip(), (lang, key)
            assert set(re.findall(r'\{\w+\}', values[key])) == placeholders, (lang, key)


def test_vision_model_settings_messages():
    for lang, values in MESSAGES.items():
        for suffix in ('label', 'auto', 'help', 'unavailable'):
            key = 'settings.visionModel.' + suffix
            assert values[key].strip(), (lang, key)
            assert not re.findall(r'\{\w+\}', values[key]), (lang, key)
