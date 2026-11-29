"""Modbus tool of the HW Utils popup (core/modbus.py): read / write / scan over serial RTU, RTU over TCP / UDP,
Modbus TCP / UDP; macro profiles per host in config.json (``modbus``); saved sessions (profile + results + frame log)
as JSON files in ``modbus_sessions_dir``. Login only. Serial ports are locked while a
test script runs (it may own the same UART)."""
from flask import Blueprint, jsonify, request

from core import config, modbus
from core.auth import login_required
from core.modbus import ModbusError
from core.test_runner import runner

bp = Blueprint('modbus', __name__)

modbus.blocked = lambda: 'A test script is running — serial ports are locked' if runner.is_running() else None


@bp.errorhandler(ModbusError)
def _error(e):
    return jsonify({'error': str(e)}), e.status


def _body():
    return request.get_json(silent=True) or {}


@bp.route('/api/modbus/info')
@login_required
def api_info():
    try:
        profiles = _profiles_config()
    except ModbusError:
        profiles = {'profiles': [], 'current': ''}
    return jsonify({'ports': modbus.ports(), 'bauds': modbus.BAUDS, 'funcs': modbus.FUNCS,
                    'transports': modbus.TRANSPORTS, 'blocked': modbus.blocked(), **profiles})


@bp.route('/api/modbus/request', methods=['POST'])
@login_required
def api_request():
    d = _body()
    return jsonify(modbus.run(d.get('conn'), d.get('ops'), d.get('gap_ms', 0)))


@bp.route('/api/modbus/scan', methods=['POST'])
@login_required
def api_scan():
    d = _body()
    return jsonify(modbus.scan(d.get('conn'), d.get('first', 1), d.get('last', 247), d.get('fn', 3), d.get('addr', 0),
                               d.get('timeout')))


@bp.route('/api/modbus/sessions')
@login_required
def api_sessions():
    return jsonify({'sessions': modbus.list_sessions()})


@bp.route('/api/modbus/session')
@login_required
def api_session():
    return jsonify(modbus.load_session(request.args.get('name', '')))


@bp.route('/api/modbus/session/save', methods=['POST'])
@login_required
def api_session_save():
    d = _body()
    return jsonify(modbus.save_session(d.get('name', ''), d.get('data'), bool(d.get('overwrite'))))


@bp.route('/api/modbus/session/delete', methods=['POST'])
@login_required
def api_session_delete():
    return jsonify(modbus.delete_session(_body().get('name', '')))


@bp.route('/api/modbus/profiles', methods=['POST'])
@login_required
def api_profiles():
    body = _body()
    try:
        stored = {p['name']: p['panel'] for p in _profiles_config()['profiles']}
    except ModbusError:
        stored = {}
    for p in body.get('profiles') if isinstance(body.get('profiles'), list) else []:
        if isinstance(p, dict) and p.get('name') in stored:        # the table of the tab may hold an older copy
            p['panel'] = stored[p['name']]
    data = modbus.check_profiles(body)
    modbus.PROFILE_FILES.put(data)
    return jsonify(data)


def _legacy_widgets(legacy):
    sets = legacy.get('sets') if isinstance(legacy.get('sets'), list) else [legacy]
    return any(isinstance(x, dict) and x.get('widgets') for x in sets)


def _profiles_config():
    """{'profiles', 'current'}: the profile files of the repository (``config.modbus_profiles_dir``) and this host's
    current one. Widgets of the old ``modbus_panel`` key are moved into their profile once."""
    data = modbus.PROFILE_FILES.get()
    profiles = data['profiles']
    legacy = config.get('modbus_panel')
    if legacy and profiles:
        saved = modbus.migrate_legacy_panel(data, legacy)
        if saved:
            modbus.save_profiles(saved['profiles'])
            data = saved
        if saved or not _legacy_widgets(legacy):          # never drop widgets that could not be placed
            config.save_key('modbus_panel', {})
    return data


@bp.route('/api/modbus/panel')
@login_required
def api_panel():
    """Widgets of one profile (the connection session): ?profile=NAME."""
    name = request.args.get('profile', '')
    prof = next((p for p in _profiles_config()['profiles'] if p['name'] == name), None)
    gap = int((prof or {}).get('conn', {}).get('gap') or 0)
    return jsonify({'profile': name, 'widgets': prof['panel'] if prof else [], 'gap': gap})


@bp.route('/api/modbus/panel', methods=['POST'])
@login_required
def api_panel_save():
    """Store the widgets in the profile only — the profile table of the Modbus tab is never touched."""
    d = _body()
    data = _profiles_config()
    prof = next((p for p in data['profiles'] if p['name'] == d.get('profile')), None)
    if not prof:
        raise ModbusError('Unknown profile', 404)
    prof['panel'] = modbus._check_widgets(d.get('widgets'))
    if 'gap' in d:                                              # pause between the requests of a batch (ms), kept in the profile
        prof['conn']['gap'] = str(modbus._int(d['gap'], 0, 5000, 'Pause (ms)'))
    modbus.save_profiles(data['profiles'])
    return jsonify({'profile': prof['name'], 'widgets': prof['panel'], 'gap': int(prof['conn'].get('gap') or 0)})
