"""Shared test setup: the Flask app with an in-memory config that never touches live files.

Import this module before anything from the project. It loads config.json read-only, then points
CONFIG_PATH, test_logs_dir, help_dir and the credentials file to a temporary directory so a test can never overwrite live settings,
add run logs or docs, turns the panel update check off (no network) and forces known credentials (auth enabled,
user/password ``test``).
"""
import atexit
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import app          # noqa: E402  (loads config.json)
from core import config, credentials  # noqa: E402

TMP = tempfile.mkdtemp(prefix='smms-tests-')
atexit.register(shutil.rmtree, TMP, ignore_errors=True)

config.CONFIG_PATH = os.path.join(TMP, 'config.json')
config.BASE_CONFIG_PATH = os.path.join(TMP, 'config.base.json')   # the repository's shared defaults never leak in
config.CFG['auth'] = {'enabled': True, 'username': 'test', 'password': 'test'}
config.CFG['public_service_actions'] = ['restart']
config.CFG['target_dir'] = config.BASE_DIR                   # the host's project may be anything (or no git repo)
config.CFG['service_name'] = 'systemmngmntservice.service'  # the host's own choice (may be "none") never leaks in
config.CFG['test_logs_dir'] = os.path.join(TMP, 'testLogs')
config.CFG['help_dir'] = os.path.join(TMP, 'help')
config.CFG['modbus_profiles_dir'] = os.path.join(TMP, 'modbusProfiles')
config.CFG['tty_profiles_dir'] = os.path.join(TMP, 'ttyProfiles')
config.CFG['can_profiles_dir'] = os.path.join(TMP, 'canProfiles')
config.CFG['modbus_sessions_dir'] = os.path.join(TMP, 'modbusSessions')
config.CFG['tty_sessions_dir'] = os.path.join(TMP, 'ttySessions')
config.CFG['can_traces_dir'] = os.path.join(TMP, 'canTraces')
config.CFG['update_check_minutes'] = 0                     # never fetch the real panel upstream
credentials.PATH = os.path.join(TMP, 'credentials.json')   # never touch the real git token
app.config['TESTING'] = True

USER, PASSWORD = 'test', 'test'


def client(logged_in=False):
    c = app.test_client()
    if logged_in:
        r = c.post('/login', data={'login': USER, 'password': PASSWORD})
        assert r.status_code == 302, r.status_code
    return c
