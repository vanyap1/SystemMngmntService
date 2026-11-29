"""Profiles of HW Utils tools (Modbus, Terminal, CAN) as files in the repository: one ``<slug>.json`` per profile in a
folder from config (``modbusProfiles/``, ``ttyProfiles/``, ``canProfiles/``), so they are versioned and shared by every
host. config.json keeps only this host's ``current`` profile.

``ProfileFiles(folder_fn, key, check, error)``: ``check`` is the tool's sanitiser of ``{'profiles': [...], 'current'}``
(raises ``error``), ``key`` the config key that used to hold the profiles (moved into files on first load).
"""
import json
import os
import re


class ProfileFiles:
    def __init__(self, folder_fn, key, check, error):
        self.folder_fn, self.key, self.check, self.Error = folder_fn, key, check, error

    @staticmethod
    def slug(name):
        return re.sub(r'[^\w.-]+', '_', name).strip('._') or 'profile'

    def _scan(self):
        """[(path, raw dict)] of the readable profile files."""
        folder, out = self.folder_fn(), []
        if os.path.isdir(folder):
            for e in sorted(os.scandir(folder), key=lambda e: e.name):
                if e.name.endswith('.json') and not e.name.startswith('.'):
                    try:
                        with open(e.path, encoding='utf-8') as f:
                            d = json.load(f)
                        if isinstance(d, dict):
                            out.append((e.path, d))
                    except (OSError, ValueError):
                        continue
        return out

    def save(self, profiles):
        """Write the (sanitised) profiles as files in list order (``order``); files of profiles that are gone are
        removed (git keeps them), files whose content is unchanged are not touched."""
        folder = self.folder_fn()
        os.makedirs(folder, exist_ok=True)
        keep, used = set(), set()
        for i, p in enumerate(profiles):
            slug = base = self.slug(p['name'])
            n = 2
            while slug.lower() in used:
                slug, n = f'{base}-{n}', n + 1
            used.add(slug.lower())
            path = os.path.join(folder, slug + '.json')
            keep.add(path)
            text = json.dumps(dict(p, order=i), ensure_ascii=False, indent=1, sort_keys=True) + '\n'
            try:
                with open(path, encoding='utf-8') as f:
                    if f.read() == text:
                        continue
            except OSError:
                pass
            tmp = path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                f.write(text)
            os.replace(tmp, path)
        for path, _ in self._scan():
            if path not in keep:
                os.remove(path)

    def _sanitise(self, files):
        out = []
        for _, d in sorted(files, key=lambda f: (f[1].get('order') if isinstance(f[1].get('order'), int) else 10 ** 6,
                                                 str(f[1].get('name') or ''))):
            try:
                out.append(self.check({'profiles': [d]})['profiles'][0])
            except self.Error:
                continue
        names = set()
        return [p for p in out if not (p['name'] in names or names.add(p['name']))]

    def load(self):
        """The profiles, sanitised, in saved order. Profiles still found in config.json (older versions) are moved
        into files first (a name that already has a file keeps the file)."""
        from core import config
        saved = config.get(self.key) or {}
        files = self._scan()
        if saved.get('profiles') is not None:
            have = {str(d.get('name') or '') for _, d in files}
            old = [p for p in saved['profiles'] if isinstance(p, dict) and str(p.get('name') or '').strip() not in have]
            try:
                moved = self.check({'profiles': old})['profiles'] if old else []
            except self.Error:
                moved = []
            self.save(self._sanitise(files) + moved)
            config.save_key(self.key, {'current': saved.get('current') or ''})
            files = self._scan()
        return self._sanitise(files)

    def get(self):
        """{'profiles', 'current'}: the files and this host's current profile (the first one if it is gone)."""
        from core import config
        profiles = self.load()
        current = (config.get(self.key) or {}).get('current') or ''
        return {'profiles': profiles, 'current': current if any(p['name'] == current for p in profiles)
                else (profiles[0]['name'] if profiles else '')}

    def put(self, data):
        """Store a sanitised ``{'profiles', 'current'}``: files + this host's current."""
        from core import config
        self.save(data['profiles'])
        config.save_key(self.key, {'current': data['current']})
