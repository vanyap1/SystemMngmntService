# CLAUDE.md — rules for AI assistants working on this project

## Communication
- Talk to the user in **Ukrainian**.
- All code, comments, commit messages, docs inside the repo: **English**.

## Environment
- Work happens over **SSH on the target device** (OrangePi, aarch64, Debian, Python 3.11, Flask 3.x from apt).
- The panel itself runs as systemd unit `systemmngmntservice.service` (as root, port from `config.json`, usually 80),
  entry point `app.py`. It is the user's live tool — **do not restart/stop it, reboot, or touch the managed
  service (`service_name` in config) without asking.**
- To test changes, run a second instance on a free port instead:
  `python3 -c "from app import app; app.run(host='127.0.0.1', port=5099)"`
  (as a normal user `sudo -n` fails, so status output shows a sudo error — expected).
- `config.json` holds live settings and credentials; it is edited from the web UI and is git-ignored (shared
  defaults live in `config.base.json`). `.secret_key` is generated at first start and is git-ignored.
- `config.base.json` (in git) = `{"default": {...}}` shared defaults; `config.json` (git-ignored, local) =
  `{"default": {...}, "hosts": {"<hostname>": {...}}}` with passwords / camera logins — never commit it.
  Effective = BUILTIN_DEFAULTS ← base default ← local default ← local hosts[HOSTNAME]. Tests point both paths to
  temp files (support.py).
- `config.json` = `{"default": {...}, "hosts": {"<hostname>": {...}}}`. The same repo is deployed to several
  machines; each one is identified by `socket.gethostname()` (`config.HOSTNAME`).
- Effective config (`config.CFG`) = `BUILTIN_DEFAULTS` ← `default` ← `hosts[HOSTNAME]` (deep merge).
  A host without a section runs on defaults; saving settings writes the full set of `HOST_KEYS` into
  `hosts[HOSTNAME]` only. `reset_host()` removes the section. `default` is edited by hand.
- A legacy flat config is migrated automatically on load (its values become this host's section and the defaults).
- New setting: add it to `BUILTIN_DEFAULTS`, to `EDITABLE_KEYS` (or `HOST_KEYS`) if it is editable,
  to `templates/settings.html` + `static/js/settings.js`, and expose an accessor in `core/config.py`.

## Layout
```
app.py                 create_app(): registers blueprints, runs the server
core/
  config.py            config.json store (defaults + per-host sections); read via accessors
  auth.py              is_logged_in(), login_required, can_service_action(), safe_next()
  shell.py             run_command() (sudo -n), sh() (quiet), quote(), resolve_inside()
  nav.py               SECTIONS – top bar sections and their pages (sub-tabs), SETTINGS
  updates.py           panel self-update: background fetch of the panel upstream, pull --ff-only, own-unit restart
  web.py               template context for every page, asset() cache-busting helper
  test_runner.py       runs test-platform scripts, verdicts, per-run log files
  test_logs.py         test log viewer: parse testLogs/*.log (cached), filters, yield/FPY, step stats, CSV
  backups.py           project archives: skip / keep patterns, create + deploy as one background job (progress, cancel)
  gpio_ctl.py          manual GPIO control for the HW Utils popup: per-client claimed lines under a lease
  i2c.py               I²C tools for HW Utils: scan (i2cdetect), register read/write (i2ctransfer), labels
  net.py               interfaces/routes (ip -j), CAN link config, CanBus (raw socket, per-ID stats, cyclic send,
                       recording, trace player, lease)
  can_trace.py         CAN trace files (candump log) in canTraces/: tree, folders, rename, delete to .trash, upload, line format
  netcfg.py            Settings → Network: NetworkManager (nmcli) connections, Wi-Fi — every change under a checkpoint
  hostname.py          Settings → General: rename the machine (hostnamectl, /etc/hosts, config.rename_host moves the host section)
  netap.py             Settings → Network: Wi-Fi client ↔ access point, DHCP pool + MAC → IP reservations, clients, network map
  udev.py              udev db grouping, USB/PCI/I2C buses, rules files + lint, UdevMonitor (lease)
  monitor.py           system monitor sampler (CPU/RAM/temp/active iface/disk I/O, 15 min history, lease)
  terminal.py          interactive shell in a pty for the editor's Terminal tab (SSE output, POST keys, lease)
  spawn.py             popen() with PDEATHSIG from one long-lived thread (children die with the panel only)
  pyrun.py             run / debug a .py from the editor: pty session, output buffer, lease, gentle stop
  pydbg_agent.py       bdb debugger running inside the debugged process (stdlib only), JSON over two pipes
  help_docs.py         documentation store: Markdown pages in help_dir, img/ + docs/ assets, search, .trash
  git_ops.py           git for target_dir / panel / help_dir repos: status, actions, problems + fixes (runs as repo owner)
  credentials.py       host secrets (git token) in ~/.config/systemmngmntservice/credentials.json — outside repos
  diagrams.py          diagram store: help_dir/diagrams/<name>.json + exported <name>.svg, rename relinks pages
  profile_files.py     HW Utils profiles as repository files (modbusProfiles/, ttyProfiles/, canProfiles/): one JSON per profile
  ttyterm.py           HW Utils Terminal: serial / TCP client / UDP sessions with a reader thread, polled chunks, lease
  modbus.py            HW Utils Modbus master: RTU (serial, over TCP / UDP), Modbus TCP / UDP; run / scan / profiles
  sysclone.py          HW Utils Clone / Image: disks, minimal partition, image locations, one background job
                       (tools/clone-system.sh or tools/write-image.sh)
  smb.py               SMB share for images: mount(2) at /mnt/smms-share, browse, mkdir; login in credentials.py
  display_ui.py        device display: supervisor of one Kivy script from UI/ on the board's screen (Settings → Display),
                       GPU detection (render nodes, renderer from Kivy's log)
  ui_screens.py        UI designer screens UI/screens/<name>.json: schema (TYPES), validation, store, .trash
routes/                one blueprint per feature; listed in routes/__init__.py BLUEPRINTS
templates/
  base.html            page skeleton: top bar, shared modals, shared scripts
  partials/            flash, services modal, video controls/modal, devices modal, power menu, update button, monitor_float
  <page>.html          extends base.html
UI/                    device display scripts (Kivy): smms_ui.py helper, system_monitor / test_status / demo_*.py, images/,
                       backgrounds/ (one picture for all scripts, chosen in Settings → Display, drawn by smms_ui)
help/                  documentation (user content): *.md pages, img/, docs/ attachments, examples/ raw notes
tests/                 unittest suite (support.py isolates config/logs), devserver.py, screenshot.sh
install.sh             installer: menu, online/offline install, service unit, `bundle` → tools/offline_bundle.py,
                       `network` → install-network.sh
install-network.sh     access point + DHCP tools (dnsmasq-base, iw, wireless-regdb, rfkill), online only; `status`
tools/offline_bundle.py  builds offline bundles (local apt repo + Flask wheels) for armhf (H3) / arm64 (H5),
                         flavor `rpi` for Raspberry Pi OS (+ archive.raspberrypi.com, tag <suite>-<arch>-rpi)
docs/MANUAL.md         manual + technical reference (install, config, pages, API tables); README.md = project overview
docs/img/              README screenshots (tests/docs_screenshots.sh, scenarios in tests/docs_shots/)
static/
  vendor/              Font Awesome 6.5.1, Monaco 0.44.0, xterm 5.3.0 (+fit), marked 12, DOMPurify 3, highlight.js 11
                       — local copies, see vendor/README.md
  css/base.css         tokens (CSS variables), reset, top bar, buttons, forms, cards, modal, table, badges, utils
  css/components.css   shared widgets: services, status log, sysinfo, video, power menu
  css/<page>.css       page-only styles
  js/core.js           App namespace (config, api, onEscape, formatters), esc(), toast()
  js/services.js       Services: selector, actions, modal, status colouring  (public)
  js/sysinfo.js        SysInfo: polling + render helpers                    (logged in)
  js/monitor.js        MonitorData (shared poller), TimeChart (canvas), Monitor.create(el), MonitorFloat (logged in)
  js/video.js          Video: device list + stream popup                    (logged in)
  js/power.js          power menu (reboot, shutdown, logout)                (logged in)
  js/updates.js        panel update button + popup                          (logged in)
  js/devices.js        HW Utils popup shell: tab registry, info panel, text popup (logged in)
  js/devices_<tab>.js  popup tabs: nodes (Devices + /dev), buses, net, gpio, i2c, udev, can — Devices.register({...})
  js/can_analyzer.js   CAN tab: analyser popup of one ID (bits, values, signals with charts)
  js/can_txedit.js     CAN tab: visual editor of a TX row (bits, bytes, signed / unsigned fields, sweep)
  js/<page>.js         page-only logic
```

## Access model (must be preserved)
- **Anonymous**: main page with the *Service Control* card for the **target service only** (`service_name`;
  no selector, no *All Services* modal/button). `/api/services` returns only that service, `/api/status` and
  `/api/service/<action>` ignore `name` and use it; actions limited to `config.public_service_actions`
  (default `["restart"]`). Below it the read-only *System Monitor* card (`/api/monitor` is public);
  the floating Monitor window on other pages is logged-in only.
- **Logged in**: everything else (backups, sysinfo, editor, terminal, settings, video, devices/GPIO, power, macros).
- Settings → Access → *Without login* (`config.public_access()` = `public: {home, backups, docs}`) opens more, checked by
  `auth.can(feature)` / the decorator `@public_or_login('tests'|'backups'|'docs')` (nav: `NavItem.public` = feature):
  `home: tests` = test machine — `/` redirects anonymous visitors to `/tests` (info panel at `/main`), tests run /
  stop / answer and the log viewer are open (deleting logs is not); `backups` = archive list + job + download (no
  create / upload / deploy / delete); `docs` = Docs read only (`Help.readonly`, no Diagrams editor, no git.js).
  Anonymous pages must never call a closed API (App.api turns 401 into a login redirect) — render the controls only
  for `logged_in` / `App.config.loggedIn`. Tests: `tests/test_access.py` `PublicAccess`.
- `auth.enabled = false` ⇒ every visitor is treated as logged in.
- The device display script (core/display_ui) counts as logged in with its `X-SMMS-Token` — only from 127.0.0.1 and
  only while that process runs (`auth._display_token`). Nothing else may bypass the login.
- Backend is the source of truth: **every route is `@login_required` unless it is intentionally public**.
  Public routes are only the ones listed above plus `/login`, `/logout`, `/favicon.ico`, `/main`, static files, and the
  `public_or_login` routes while their feature is opened.
  Hiding a button in a template is never a substitute for the decorator.
- `login_required` returns JSON 401 for `/api/*` and non-GET requests, otherwise redirects to `/login?next=…`.
- Templates use `logged_in` and `can_service('restart')`; JS uses `App.config.loggedIn` and `Services.canAct()`.
  Scripts/markup for logged-in widgets are not rendered for anonymous users at all.

## Backups (main page + Settings → Backups)
- `core/backups.py` + `routes/backups.py` + `static/js/dashboard.js`, tests `tests/test_backups.py` (temp project and
  backup dir, service `none` / mocked systemctl — never stop a real service, never deploy over a real folder in tests).
- One job at a time; archives are written as `.partial` and renamed; the job's archives can't be downloaded / deleted.
- Deploy never touches the project before the new tree is fully extracted next to it; then keep → rename swap
  (rolled back if the second rename fails) → delete old. `check_deploy_target` refuses system / home dirs, mount points,
  a project containing the backup dir or the panel. The service is stopped only if running, never the panel's own unit.

## Network (Settings → Network)
- Sub-pages (Settings nav `.st-sub`, panes `network` / `network-conn` / `network-ap`): overview map
  (`static/js/settings_netmap.js` `NetMap`), Interfaces & Wi-Fi (`settings_net.js` `NetCfg`), Access point & DHCP
  (`settings_netap.js` `NetAP`). The pending-change box `#nc-pending` sits above all Settings panes; NetAP hands its
  changes to `NetCfg.track()`, the others refresh on the `netcfg-changed` DOM event.
- `core/netcfg.py` + `routes/netcfg.py` + `static/js/settings_net.js`, tests `tests/test_netcfg.py` (fake nmcli / busctl
  via `netcfg._run` — **never change the board's real network in tests or by hand**; reading with nmcli is fine).
- Access point + DHCP: `core/netap.py`, tests `tests/test_netap.py` with `tests/fake_net.py` (also
  `devserver.py --fake-net`; it patches every /etc and /run path into a temp dir). The AP is one keyfile
  `smms-ap.nmconnection` (mode ap, `ipv4.method=shared`, `shared-dhcp-range` / `-lease-time`, NM ≥ 1.42) — NM is the
  only store of its settings (nothing in config.json). Reservations: `HOSTS_FILE` (outside the dnsmasq conf dir —
  dnsmasq parses every file there) via `dhcp-hostsfile` in `DNSMASQ_DIR/CONF_NAME`, applied by SIGHUP to NM's dnsmasq
  — the only network-related write outside `_guarded` (DHCP data, no link change). Mode switch / AP save / restart go
  through `_guarded`. Paths are duplicated in `install-network.sh` (tested). Defaults 10.10.10.1/24, pool .2 – .254.
- The only place that reconfigures Ethernet / Wi-Fi. Every change goes through `_guarded()`: NM checkpoint (rollback
  ROLLBACK_SECONDS) → command → pending; the browser confirms once it still reaches the panel, else NM rolls back.
  A failing command rolls back at once; one pending change at a time. Never apply a network change outside `_guarded`.
- Wi-Fi passwords only through keyfiles (0600, `KEYFILE_DIR`, `nmcli connection load`) — never as nmcli arguments,
  never returned. Arguments are validated (`_check_uuid`, `_check_ifname`, `_check_ipv4`, `check_ssid`, `check_psk`).

## GPIO control (HW Utils popup)
- Lines are requested **only** on explicit Claim and only while the GPIO tab is open; every exit path
  (tab switch, popup close, `pagehide` beacon, lease timeout) must release them. Never hold lines otherwise.
- Claim requests "as is" (no state change). Claiming is refused while a test runs; `/api/tests/start`
  calls `gpio_ctl.release_all()` so scripts get the fixture lines.

## System monitor
- Main page: `Monitor.create(#mon-card)`; other pages: `MonitorFloat` window (`partials/monitor_float.html`,
  not rendered on `dashboard.index`). Both use one `MonitorData` poller of `/api/monitor?since=`.
- Charts follow one rule: one y-axis per chart (CPU %, RAM %, network rate) — never mix units in a chart.
  Colours only from CSS variables; TX is dashed so RX/TX differ without colour.
- The sampler thread (`core/monitor.py`) lives only while polled (30 s lease); keep it to cheap /proc and /sys
  reads — subprocesses (`lsblk`, `ip`) run per request and are cached.

## HW Utils popup (formerly "Devices"; the JS object and ids are still `Devices` / `devices_*`)
- A non-modal floating window (`Devices.Win`, overlay class `dev-float`, z-index below real modals): no backdrop, the
  page stays usable; drag / resize / maximise, state in localStorage `devices.win` (reopens after page changes). Keys
  typed inside it stop at the box (except Esc); page key handlers ignore `.modal-overlay.open.dev-float`.
- Routes: `routes/devices.py` (devices, buses, GPIO), `routes/udev.py` (service, events, rules, udevadm tools),
  `routes/net.py` (interfaces, CAN), `routes/i2c.py` (I²C tools, `core/i2c.py`), `routes/sysclone.py` (Clone / Image,
  `core/sysclone.py` + `core/smb.py` + `tools/clone-system.sh`, tab `devices_clone.js`). Only CAN links may be reconfigured there — never touch other interfaces (SSH/web) from HW Utils.
- CAN without hardware: test in a user+net namespace with vcan:
  `unshare -rnm sh -c 'mount -t sysfs sysfs /sys; ip link set lo up; ip link add vcan0 type vcan; ip link set vcan0 up; …'`.
- New tab: a button in `partials/devices_modal.html` (`data-tab`), a `<section class="dev-pane" id="devpane-<id>">`
  (`.dev-toolbar` + `.dev-scroll`), and `static/js/devices_<id>.js` calling `Devices.register({id, autoMs, load,
  render, onShow, onHide, canLeave})`, included in `base.html`. Pass `this.id` to `Devices.summary()`.
- Background resources (GPIO lines, `udevadm monitor`) live only while their view is open and polled
  (lease on the server); every exit path must release them. Long-lived child processes are started with
  `core/spawn.py` `popen()` (PDEATHSIG fires when the *forking thread* exits — never fork them from a request thread).
- Rules are written only to `/etc/udev/rules.d` (names `^[\w.@+-]+\.rules$`); system dirs are read-only.
  Never scan I²C buses or open device nodes just to list them: the I²C tab touches a bus only on Scan / Read /
  Write (POST, explicit user action), locked while a test runs. Arguments are validated in `core/i2c.py`
  before `i2cdetect` / `i2ctransfer` run. Tests and `tests/devserver.py --fake-i2c` use the simulated bus in
  `tests/fake_i2c.py` — never probe the real buses of this board in tests (i2c-0 holds the PMIC).

## CAN (HW Utils)
- Layout: one top row (pages Monitor / Traces, link toggle + ⚙ bit timing popover, Record); elements of a page carry
  `.can-page[data-page]` (`setPage`). Popovers (`.can-pop`, TX editor `#can-te`) stay inside the tab.
- Own tab after Terminal: `static/js/devices_can.js` (`Devices.tabs.can`), API in `routes/net.py` (`/api/net/can/*`,
  `/api/can/traces*`), `core/net.py` `CanBus` + `core/can_trace.py`. Network → *CAN tool* only switches to this tab.
- Per-ID statistics, recording and the player live in `CanBus` (server side, reader thread, kernel `SO_TIMESTAMP`) —
  never count or record in the browser (the frame buffer may overflow). Recording writes rx / tx / err only, never
  replayed (`rp`) frames. Everything dies with the socket (lease): `_close()` stops the recording and the player.
- Trace files: candump log format (`format_line` / `parse_line`, keep can-utils compatibility), folder
  `config.can_traces_dir()` (git-ignored `canTraces/`, tests / devserver use a temp dir); paths through
  `can_trace.check_path`; delete = move to `.trash`. File view: `can_trace.scan()` (cached by mtime/size, index every
  INDEX_EVERY frames) + `read_frames()` — never load a whole trace into memory or the browser. Replay filter = ID keys
  (`frame_key`: s:123 / x:… / err) in `skip`, kept per file in the browser (localStorage `can.skips`).
- TX list = profiles as files in `canProfiles/` (`net.PROFILE_FILES`, `net.check_profiles`; config.json `can` keeps only `current`), rows sent by server cyclic jobs tagged
  with the row uid; editing a running row calls `update_cyclic` (frame swapped atomically, period re-planned via
  `_wake`) — never stop / restart a job to change it. Notes tags `[[ID#data]]` (candump syntax).
- Analyser: `static/js/can_analyzer.js` (`CanAnalyzer`, popup `#can-an` over the tab). Live data only from the server
  watch (`CanBus.watch`, own deque filled in `_record`, WATCH_LEASE) — while it is open the tab does not poll its
  list (`analyzing`). Decoding (LSB = little-endian, MSB = big-endian) lives only in the browser.
- TX frame editor: `static/js/can_txedit.js` (`CanTxEdit`, popup `#can-te`) edits one row; fields in `row.fields`
  (`net._check_fields`). All changes go through `Devices.tabs.can.rowChanged()` — its live update is a throttle (latest
  state every 40 ms), never a debounce (a sweep faster than the delay would starve it).
- Checksum / rolling counter of a TX row (`cs`, `cnt`): computed per transmission by the server (`net.apply_mods` in
  `_cyclic`, `send`) — never in the browser (it does not see every frame). The editor's JS `checksum` only mirrors
  `net.checksum` for display — keep both equal. Replay onto the bus is refused while a test / pyrun runs and is
  stopped by `net.stop_all_cyclic()`. Tests: `tests/test_can_trace.py` (fake socket, patched `_send_raw`), by hand only
  on vcan in a namespace (see HW Utils) — never replay onto a real bus while checking things.

## Modbus (HW Utils)
- `core/modbus.py` (own framing: CRC, MBAP; no pymodbus — it is not on every host) + `routes/modbus.py` +
  `static/js/devices_modbus.js`. A link is opened per request batch and closed (no port stays claimed); a per-port
  lock serialises requests; serial is refused while a test script runs (`modbus.blocked`). Registers / bits travel
  raw — formats (s16, u32, float32, ascii, word swap) are converted in the browser.
- Two tables: manual rows and timer rows (`auto: true`, own `period`, `cycle` = timer on). One scheduler in the browser
  (`startCycle`) sends the due rows as one batch, the next batch only after the answer; it stops when the tab closes.
- Requests of one batch are separated by the profile's **pause** (`conn.gap`, ms; edited in the widget panel header, `/api/modbus/panel` `gap`; `core/modbus.run` also takes `gap_ms`,
  the longer one wins) and RTU frames by a silent interval t3.5 (`Link.quiet_until`). Slow devices (MUST inverter) ignore a request that follows at
  once; the widget panel sends `gap_ms` = the profile's pause, 100 ms when it is 0 (`MbPanel.DEFAULT_GAP`).
- Widget panel (*Widgets* button): `static/js/modbus_panel.js` (`MbPanel`, own floating window, loaded on every page, reopens via
  localStorage `mbpanel.win`) + `/api/modbus/panel?profile=` (widgets are stored **in the Modbus profile**, `panel`, sanitised by `_check_widgets`; saving them
  never rewrites the profile table, and `/api/modbus/profiles` keeps the stored widgets of same-named profiles; the old
  `modbus_panel` key is moved into its profile once). Polls only while open (one request
  in flight, writes queued behind it, only on user action: slider release / Enter, switch click). Connection = a profile.
- Sessions (research snapshots) are files in `config.modbus_sessions_dir()` (git-ignored `modbusSessions/`; tests and
  devserver point it to a temp dir); names → file slugs via `_slug`.
- Profiles are files in the **repository**: `modbusProfiles/<slug>.json`, one per profile (`config.modbus_profiles_dir()`, tracked in git;
  tests / devserver use a temp dir), sanitised by `check_profiles`, stored by `core/profile_files.ProfileFiles` (`modbus.PROFILE_FILES`:
  list order in `order`, unchanged files untouched, a deleted profile's file removed). config.json `modbus` keeps only this host's
  `current` profile; profiles still found there are moved into files on first load. The same for the Terminal (`ttyProfiles/`,
  `ttyterm.PROFILE_FILES`) and the CAN TX lists (`canProfiles/`, `net.PROFILE_FILES`). Profiles hold connections, rows and widgets,
  never credentials — keep it so (they are committed). Tests (`tests/test_modbus.py`)
  use fake TCP / UDP servers and a pseudo terminal — never the board's real serial ports; never write to a real
  device while checking things by hand.

## Terminal (HW Utils)
- `core/ttyterm.py` + `routes/ttyterm.py` + `static/js/devices_tty.js`. A session holds the device open with a reader
  thread; chunks {i, t, dir rx|tx|sys, data, src} in a bounded buffer, the browser polls `read(id, since)`. Closed by
  Close, `pagehide` beacon, the peer, or LEASE_SECONDS without a poll — never leave a port claimed otherwise.
- Flood guard (`Session._guard` / `_drain`): above FLOOD_BYTES / FLOOD_CHUNKS per second nothing is stored; pending
  data is drained in bounded batches with pauses; the mode ends after two calm seconds. Keep it — a stream on the
  wrong port must not load the panel or the browser.
- Serial ports are opened with `exclusive=True` in both the terminal and Modbus (flock), and refused while a test
  runs. Line splitting, hex view, JSON detection (also multi-line) and the plot live in the browser.
- Not connected, a send is `oneshot()` (a Session that is not registered: open → send → reply until peer close /
  idle / timeout → close). A tx chunk is logged *before* the bytes go out (a fast reply / close must follow it).
- Sessions of both Modbus and the terminal use `core/session_files.SessionStore` (`modbusSessions/`, `ttySessions/`).
- Tests (`tests/test_ttyterm.py`): pseudo terminal, local TCP / UDP sockets — never the board's real ports.

## Clone / Image (HW Utils)
- `tools/clone-system.sh` does the work (also usable from SSH); `core/sysclone.py` only validates and runs it
  (env vars, `ASSUME_YES=yes`), one job at a time, in its own session (Stop = SIGTERM to the group; the script's
  trap unmounts, detaches the loop device and deletes an unfinished `.partial` image). Never the system disk, never
  a disk with mounted partitions, a clone / write needs `confirm` = the disk name (the UI sends it only with the red
  "all data will be destroyed" box ticked) — checked in the backend, not only in the UI.
- Reliability: `preflight()` refuses a job while processes hang in uninterruptible I/O (`hung_io`) or a loop device
  of an earlier image job cannot be detached (`stale_loops`); an image needs free space and a 1 MiB write probe on
  the share (`probe_write`, bounded by a thread timeout — never block a request on the share). A watchdog thread
  notes stalls in the job log (`[watchdog]`, processes in state D). The image loop device uses direct I/O
  (buffered reads past 4 GiB of a file on a CIFS share hang for good on 32-bit 6.6 sunxi — never read / write
  a share file buffered in the scripts: loop with direct I/O or `dd iflag=direct`) and the scripts never call a global `sync`
  (it hangs on any stuck device): flush the own device / file only, `udevadm settle -t`.
- Partition = used data + `RESERVE_MB` (+5 % ext4) + extra MiB, same formula in the script and `min_partition_mb`.
  It starts at the sector of the running root partition (rockchip u-boot needs 16 MiB); u-boot via Armbian's
  `/usr/lib/u-boot/platform_install.sh` (`write_uboot_platform`), a sunxi .bin as fallback.
- SMB: mount(2) through ctypes with `ip=` (no cifs-utils, the password never on a command line); the password is
  stored only on *remember* (credentials.py, 0600, outside repos) and never returned (`smb_public()`).
- Write image → disk: `tools/write-image.sh` (dd, gzip/xz/zstd stream); image locations = `image_roots()` (share,
  mounted non-system disks, /home/*, /root) — client paths are a root from that list + a relative path checked by
  `_in_root` (realpath must stay inside). Same target rules as a clone (`_target`).
- Tests (`tests/test_sysclone.py`) use a fake script, a fake lsblk tree and a temp folder as the share — never run
  the real script, mount a share or touch a disk in tests.

## Test platform
- `testPlatform/` holds the user's hardware test sequences (GPIO relays via gpiod, stm8flash, UART, DMM) copied
  from the real fixture PC (nanopiduo2). This machine has no fixture: `uut_test.py`/`gpio_test.py` end in ERROR
  here — use `demo_*_test.py` to test the UI. Don't change hardware logic in those scripts without asking.
- `core/test_runner.py` runs `*_test.py` as a subprocess and parses `@@RESULT {json}` lines emitted by
  `testStrategy.py` when `TEST_RUNNER=1`. Results must always go through `TestStrategy` methods.
  Console behaviour of the scripts (SSH use) must stay unchanged.
- New test script: `<name>_test.py` in `tests_dir`, module docstring = description, use `TestStrategy`,
  run one sequence and exit (an `input()` prompt gets one Enter, then EOF).
- Operator input: only via `TestStrategy.askText/askNumber/askChoice/askButtons/askYesNo` — never `input()`
  (stdin is closed after one Enter). Protocol: `@@PROMPT {id,type,name,message,options,min,max,units,default}`
  on stdout, answer `{"id","value"}` on the pipe fd `TEST_RUNNER_ANSWER_FD`; the runner validates the value
  (`TestRunner._validate_answer`) before passing it on. New prompt type ⇒ update `PROMPT_TYPES`,
  `_parse_prompt`, `_validate_answer`, `Tests._promptField` (tests.js) and the console fallback in testStrategy.py.
- Result statuses: PASS / FAIL / ERROR affect the verdict; INFO (operator answers) and SECTION (separator rows)
  do not.
- Scripts use `ts.run(steps, finalize)`: `finalize` must bring the fixture to a safe state and always runs (pass,
  stop-on-fail, exception, Stop). Stop-on-fail is implemented in `testStrategy._print_result` (raises
  `StopOnFail` only while `run()` executes the steps), enabled by `TEST_STOP_ON_FAIL=1` from the runner.
- Background checks (emergency stop, interlocks): `testPlatform/testWatch.py` `TestWatch` passed to
  `ts.run(steps, finalize, watch=w)`. A failing check is delivered to the main thread as SIGINT → `AbortTest`
  (ERROR row, steps skipped, finalize runs; the watch is stopped before finalize). A real SIGINT without a pending
  abort stays a KeyboardInterrupt (Stop button). Tests: `tests/test_watch.py` (subprocesses), `demo_estop_test.py`.
- Instrument drivers live in the package `testPlatform/instruments/`; scripts import them as
  `from instruments.psu_custom6020 import PSU_CUSTOM6020`. **Naming: file = maker + model / series in lower case,
  class = the same in capitals** (`psu_custom6020.py` / `PSU_CUSTOM6020`, `psu_custom305.py`, `siglent_spd1305x.py` / `SIGLENT_SPD1305X`, `siglent_sdg1032x.py` / `SIGLENT_SDG1032X`, `siglent_sdl1020x.py` / `SIGLENT_SDL1020X`, `siglent_sds802xhd.py` / `SIGLENT_SDS802XHD`, `rigol_dho924.py` /
  `RIGOL_DHO924`, `rigol_dho804.py`, `owon_xdm.py` / `OWON_XDM`, `owon_oel.py` / `OWON_OEL`, `controllino_mega.py` / `CONTROLLINO_MEGA` (Controllino MEGA firmware, Modbus TCP :502 unit 255 / RTU slave; tests `tests/test_controllino.py` use a fake server — never switch the real controller's relays without asking), `fs9922.py`,
  `fs9922_bridge.py`, `ads1115.py`, `stlink_stm8.py`). A family shares a common module (`rigol_dho.py` `RigolScope`, `siglent_spd.py` `SiglentSPD`, `siglent_sdg.py` `SiglentSDG`, `siglent_sdl.py` `SiglentSDL`, `siglent_sds.py` `SiglentSDS`,
  `psu_tcp.py` `OneShotTcpPsu`) and each model is a small file on top. Protocols / tools keep generic names
  (`modbus.py`, `scpi.py`, `serial_term.py`, `ssh_term.py`, `param_file.py`, `uut_serial.py`). Every file must be
  in the catalog tables of `help/testing/instruments.md` (tested). Firmware images and
  other binaries are in `testPlatform/instruments/fw/` — reach them via `instruments.FW_DIR` / `fw_path()` (the
  STM8 flasher defaults to it), never via a path relative to the working directory. The framework
  (`testStrategy.py`, `testWatch.py`) and the `*_test.py` scripts stay in `testPlatform/`. `psu_custom6020.py`:
  PSU_CUSTOM6020 (.91) on the shared `psu_tcp.OneShotTcpPsu` transport (raw TCP :8080, one connection per command, `ERROR…` → `PsuError`);
  `psu_custom305.py`: PSU_CUSTOM305 (.99, SCPI-99, setpoints only with REM on — `auto_remote`); tests use fake
  servers (`tests/test_psu.py`), never the real bench; public methods must be in `help/testing/psu-custom6020.md` /
  `psu-custom305.md`. `demo_pass_test.py` uses the real PSU — tests don't run it.
- More drivers: `rigol_dho*.py` (Rigol DHO800/900, LXI :5555, `checkModel()`), `owon_xdm.py` / `owon_oel.py` (OWON meter / load,
  SCPI words in an overridable `COMMANDS` dict), `serial_term.py` (text command / answer on a UART), `ssh_term.py`
  (system OpenSSH, password via SSH_ASKPASS, ControlMaster), `param_file.py` (key = value / JSON, atomic writes,
  `data_path()` → git-ignored `testPlatform/data/`). SCPI drivers subclass `scpi.ScpiInstrument` (TCP or serial
  transport, lock, one reconnect, IEEE blocks; "no valid value" 9.9E37 → None). How-to + every function:
  `help/testing/instruments.md` and one page per driver — `tests/test_docs_content.py` checks each public function
  is described. Tests (`tests/test_instruments.py`) use a fake SCPI server, a pty, a fake `ssh`, temp folders.
  Siglent SPD (.74): setpoints read back after writing (it drops commands), output state from SYST:STAT?, skip
  the empty line after an error answer. Siglent SDG (.73): BSWV values read back (out-of-range values are silently
  limited → InstrumentError), an unknown query gets no answer (timeout). `checkModel()` (MODEL) and `SKIP_EMPTY` live
  in `scpi.ScpiInstrument`. PSU_CUSTOM6020 presets reach the module up to ~1.5 s late and get lost back to back —
  `setVoltage`/`setCurrent` confirm them in `getData()` (VERIFY_TIMEOUT). Measure the supply only through its
  external sensors (`getVoltage`/`getCurrent`), never the module's registers. Below 1 A the module's current limit
  is not exact (0.6 A at a 0.4 A preset): in tests the load's CC level bounds the current.
  The real scope (192.168.1.146) and PSUs (.91, .99, .74), generator (.73), scope SDS802X HD (.75), load (.72, on PSU .91 CH2: max 16 V / 1 A) may be queried by hand, read-only — never change settings or
  switch outputs without asking. Drivers that import `instruments.*` start with the `__package__` shim so
  `python3 instruments/<driver>.py` (read-only self-check in `__main__`) works.
- `modbus.py`: low-level Modbus master for scripts (ModbusRTU / TCP / UDP / RTUoverTCP / RTUoverUDP, functions
  01–06, 15, 16, raw `request`, `scan`, register format helpers). Self-contained — testPlatform never imports
  `core/` (its framing duplicates `core/modbus.py` on purpose). The serial port stays open (exclusive) until
  `close()`. Tests `tests/test_instruments_modbus.py` (pty slave, local TCP / UDP); the real charger on
  /dev/ttyUSB0 (115200, unit 1, only fn 03) may be read by hand — never written.
- Serial number from the UI reaches the script as `--sn <serial>` (validated by `SERIAL_PATTERN`); scripts read
  it via `ts.serial`. It is part of the log file name (`__<serial>`, see `LOG_PATTERN`) and the log header.
- Charts on steps: `TestStrategy.attachChart()` → `@@CHART {json}` → `test_runner.clean_chart()` (limits on curves / points) →
  `testLogs/<log base>.charts/<n>.json`, the step gets `chart` + `chart_base`, the log a line `# chart <n>.json <title>`
  (parsed by `test_logs`, deleted with the log). Popup `static/js/chart_view.js` (`ChartView.open(base, file)`,
  `partials/chart_modal.html`) is shared by the Run and Logs pages; endpoint `/api/tests/chart/<base>/<n>.json` is public
  with the tests feature. Colours from CSS variables only.
- Page: `routes/tests.py`, `templates/tests.html`, `static/js/tests.js`, `static/css/tests.css`.
- Log viewer: `core/test_logs.py` (parser + cache, filters, statistics), `routes/logs.py`, `templates/logs.html`,
  `static/js/logs.js`, `static/css/logs.css`. It parses the text format written by `TestRunner._add_result` /
  `_open_log` / `_close_log` — if that format changes, update the parser and `tests/test_logs.py` together.

## Documentation (Docs page)
- `core/help_docs.py` + `routes/help.py` + `templates/help.html` + `static/js/help.js` + `static/css/help.css`,
  tests in `tests/test_help.py` (support.py points `help_dir` to a temp dir). Login only, including `/help/file/…`.
- Page paths are relative to `help_dir` and validated by `check_doc_path` (no `..`, hidden or reserved top-level
  folders `img`, `docs`, `examples`; max 3 folder levels). Assets: uploads get `safe_file_name`, images only with
  image extensions. Delete/remove = move to `help_dir/.trash`, never `os.remove`.
- Links inside pages stay **relative to the page** (portable Markdown); the front end resolves them
  (`Help._resolve`) to `/help/file/<path>` or `?doc=`. `rename_doc` rewrites `img/`/`docs/` links (`relink`).
- Rendered HTML always goes through DOMPurify; served files get a sandbox CSP (`_RAW_HEADERS`).
- `help/examples/` holds the user's raw notes — source material, do not edit or serve it as pages.
- Diagram editor lives **only inside the Docs page** (no own page/nav item): `#dg-pane` in `help.html`,
  `static/js/diagrams.js` (editor) + `static/js/diagram_render.js` (model → SVG, the model is documented at its top),
  API `/api/help/diagram*` in `routes/help.py`, store `core/diagrams.py`. The renderer is the single source of the
  SVG look: the editor shows `renderItems(..., {editor: true})`, saving uploads `toSvg()`. Keep `kinds` key order
  (legend order): the diagram GET avoids `jsonify` (it sorts keys).
- Test equipment library: a diagram whose `unit` item has `master: true` is a library component (categories and port
  types: `CATEGORIES` / `PORT_TYPES` in diagram_render.js, typical ports: `UNIT_TEMPLATES` in diagrams.js). Other
  diagrams place it as `unit` with `ref` and a **copy** of category/title/ports (exports stay self-contained); the
  editor compares the copy on open (`checkUnits`) and offers *Update*. Wire ends on units are `{id, port}` — when
  ports disappear, wires are detached (`_detachMissing`), never dropped. `rename` relinks `ref`s (`_relink_units`).
  Catalogs (sidebar groups station / assembly / bus / component / uut / diagram; `bus` = symbol with `detail: "bus"`) are virtual: `doc.catalog` or derived by
  `DiagramRender.catalogOf` = `core/diagrams.catalog()` (keep both rules equal, tested in tests/test_help.py);
  files stay flat in help/diagrams — never move them into folders (links and `ref`s use the bare name).
  Wire colour without `color` = `DiagramRender.wireColor` (start port type → end port type → tapped line); ports adopt
  the colour of their wire (`portColors`). A wire end may tap a line `{wire, t}`: signal ends any line, bus ends buses
  only (`_lineAt`, `_fixTaps`); taps chain, the editor refuses loops (`_dependents`), the renderer stops at one (`seen`).
  A tap into a line of the same kind is a branch: colour / width / dash come from `DiagramRender.styleRoot` (the panel
  edits the root, `_propTarget`). When a line changes shape in the editor, its taps are re-projected (`_tapRec` /
  `_tapFollow`). Ortho wires with `via` get elbows between unaligned points (`_orthoVia`). Every place that
  moves/copies/deletes wire ends must treat taps as attached (`Diagrams._attached`).
  Visual checks without touching help/: `python3 tests/devserver.py --help-dir <scratch>`.

## Git (Settings → Git, popup in editor / docs)
- `core/git_ops.py` + `routes/git.py` + `static/js/git.js` (one `Git` panel: `Git.mount(el, repo)` on Settings,
  `Git.openModal(repo)` with `partials/git_modal.html`; toolbar icons use `data-git-badge="<repo>"`), styles in
  `components.css`, tests `tests/test_git.py` (temporary repos only — never run git actions on the real repo in tests).
- Repos inside target_dir (cloned projects) are found by `scan_target()` and addressed as `dir:<rel>`; `resolve()`
  confines them to target_dir and requires a `.git`. Editor integration: `static/js/editor_git.js` (`EditorGit`,
  tree marks from `/api/git/tree_status`, refreshed on tree load, save and the `git-changed` DOM event that `Git`
  fires after every action). From editor.js reach it with `typeof EditorGit !== 'undefined'` (`const` is not on window).
  Visual checks with another target_dir: `python3 tests/devserver.py --target DIR`.
- Git always runs through `git_ops._run_raw` (as the repo owner, `GIT_TERMINAL_PROMPT=0`, timeouts). Paths from the
  client must pass `check_paths` (current status list), branch names `check_branch`; keep `--` before paths.
- **The token must never reach a repository or the browser**: only `core/credentials.py` stores it (outside repos,
  0600, never in config.json); pass it only via `token=` (one-shot credential helper + env); run every text shown to
  the user through `scrub()`; `credentials.public()` is the only thing returned. Destructive actions create a
  backup first (`Repo.backup()`). New problem ⇒ `Repo.problems()` + its fix in `Repo.fix()` + a test.

## Device display (Settings → Display)
- `core/display_ui.py` (supervisor) + `routes/display.py` + Settings tab (`settings_display.js`) + scripts in `UI/`.
  The supervisor thread starts only in the panel's main process (`app.py __main__`, `devserver.py --display`) —
  never in tests. It runs the script as the project owner, replaces it when the settings change (SIGTERM to the
  group, SIGKILL after STOP_SECONDS), restarts it after a crash with BACKOFF, stops it when disabled.
- Scripts start with `import smms_ui; smms_ui.setup()` before other Kivy imports; they read the panel only through
  the HTTP API (`smms_ui.api`, `poll`) — never import `core/`. Blocking work off the Kivy thread (`in_background`).
- `python3` here carries a file capability (cap_net_bind_service), so the kernel drops PR_SET_PDEATHSIG at exec:
  `smms_ui.die_with_panel()` sets it again (SMMS_PARENT). Other python children of spawn.popen rely on systemd's
  cgroup kill when the panel stops.
- Output `auto` = X (`/tmp/.X11-unix/X<n>`) else DRM/KMS (`SDL_VIDEODRIVER=kmsdrm`); X cookie: the user's
  ~/.Xauthority or a copy of lightdm's in `UI/.run/`. Tests (`tests/test_display.py`) use fake scripts in a temp UI/
  — never start Kivy or touch the real screen in tests; check by hand with `SMMS_SHOT` screenshots.
- New dependency for scripts ⇒ component `display` in install.sh `PKGS` and tools/offline_bundle.py `COMPONENTS`.
- UI designer (page `/ui`, section UI between Code and Docs): `core/ui_screens.py` + `routes/uidesign.py` +
  `templates/uidesign.html` + `static/js/uidesign.js`; screens run on the device through `UI/screen_runner.py`
  (display script `screens/<name>.json`, reloads the file when it changes). The widget schema lives in
  `ui_screens.TYPES` only (the editor gets it as ordered lists from `meta()`); a new widget type ⇒ TYPES +
  `_widgetHtml` / `_field` in uidesign.js + `Stage.make` / `got` in screen_runner.py + tests/test_uidesign.py.
  Camera widget: `CameraReader` thread (OpenCV, else ffmpeg) keeps only the newest frame; every exit path stops it
  (screen reload, app stop joins it — a reading OpenCV thread at exit aborts the process). Never re-assign a
  Rectangle's texture per frame (it resets tex_coords). The editor keeps one preview <img> per camera across renders.
  Value formats exist twice (`fmtValue` in JS, `fmt` in the runner) — keep them equal; editor colours
  `THEME_HEX` = `smms_ui.THEME` (tested).

## Installer
- `install.sh` is the only installer (`setup.sh`/`setup_offline.sh` just call it). Steps must stay idempotent and
  never restart the running panel without a confirmation (`--yes` for scripts). Tests: `tests/test_install.py`.
- New runtime dependency ⇒ add the Debian package to a component in **both** `PKGS` (install.sh) and
  `COMPONENTS` (tools/offline_bundle.py) — the test checks they match; pure-Python packages go to `WHEELS` (both).
- The offline path must work without Python (parse `manifest.json` with sed) and without network: apt reads the
  bundle as `deb [trusted=yes] file:…/debs ./` with private lists/cache. Bundles live in git-ignored `setup_data/`,
  except `setup_data/bookworm-arm64-rpi/` (Raspberry Pi OS, core,git,gpio,devices, ~60 MB) which is committed so a
  GitHub archive installs offline; .gitignore un-ignores it and its `wheels/` (a generic `wheels/` rule exists).
  Never commit `.tar` bundles (GitHub limit 100 MB per file) or bundles with `video` / `display`.
- Bundle tag = `bundle_tag()` (tools/offline_bundle.py) = `machine_tag()` (install.sh): `<suite>-<arch>` plus
  `-<flavor>` for non-Debian flavors (`rpi`: Raspberry Pi OS, detected by /etc/rpi-issue or its apt source) - tested.
- Files the bundle builder writes are opened with `encoding='utf-8'` (Packages indexes contain UTF-8 and the
  boards may run with a non-UTF-8 locale).

## Top bar
- Layout: brand · `.tb-sections` (core/nav.py) · `.tb-page` (block `topbar_tools`) · `.tb-tools` (Video, Monitor,
  Devices, Services, Settings) · power menu (+ Logout) · update button. Labels in `.tb-label` hide on narrow screens.
- Git panel → *Update panel* (only for the panel's own repo): `updates.plan()` / `force_update()` — asks only when
  local commits / modified files / untracked files in the way exist, saves them (backup branch, stash, copies in
  `.git/panel-update-backup/`), `reset --hard @{u}`, never replaces `KEEP` (`config.json`), restarts the unit.
  The UI (top bar button and Git → *Update panel*) uses the progress window `Updates.openFlow()`
  (`partials/update_modal.html`): plan → confirm → `start_job()` (thread, steps via the `log` callback of
  `plan` / `force_update`, then `syntax_errors()` of app.py, core/, routes/) → polled `/api/update/job` → the user
  chooses *Restart now* / *Later* — the job never restarts the panel by itself.
- The update check (`core/updates.py`) runs only while the UI polls `/api/update/status`, at most every
  `update_check_minutes`; tests and `tests/devserver.py` set it to 0 (`devserver.py --fake-update` shows the button).
  Never fetch or pull the real repository in tests — point `config.BASE_DIR` to a temporary clone (`tests/test_updates.py`).

## Run / debug Python (code editor)
- `static/js/editor_debug.js` (`PyDebug`) ↔ `routes/pyrun.py` ↔ `core/pyrun.py` (session) ↔ `core/pydbg_agent.py`
  (inside the child, started via `python3 -c` so `__main__` can be replaced; it must import only the stdlib and
  removes its own folder from `sys.path`). Tests: `tests/test_pyrun.py` (temporary target_dir).
- The script runs in a pty (console behaviour like SSH); terminal input goes to it while a session is active.
- One session; lives while polled (`LEASE_SECONDS`), page close sends a stop beacon, child has PDEATHSIG.
  Stop = debugger quit / SIGINT first (finally/finalize must run), then SIGTERM, SIGKILL.
- Mutually exclusive with the test runner (`pyrun.blocked`, check in `/api/tests/start`); start releases GPIO.
- Hover evaluation accepts only names / attributes / constant subscripts (`hover_safe`) — never calls code.

## Terminal (code editor)
- `core/terminal.py` + `routes/terminal.py` + `static/js/web_terminal.js` (`WebTerm`): a login shell in a pty,
  output as Server-Sent Events with byte offsets (reconnect resumes), keys as batched POSTs (order kept), resize via
  TIOCSWINSZ. No websockets (offline, Flask dev server). Runs as the owner of target_dir via `spawn.popen`
  (user/group/extra_groups); closed IDLE_SECONDS after the last stream; max MAX_SESSIONS. Tests: `tests/test_terminal.py`.
- Page shortcuts must not steal keys inside `.xterm` (mc uses F-keys, Ctrl+key). The *Run* tab is the console of
  `PyDebug` (its keys go to the script's pty via `/api/pyrun/input`). Macros type into the shell (`WebTerm.run`).
- Headless screenshots: a page with an open EventSource never idles, so `--virtual-time-budget` hangs; drive such
  pages with real waits (Chrome DevTools protocol) instead.

## Documentation window in the editor
- `static/js/help_float.js` (`HelpFloat`), markup in `templates/editor.html`, styles in `editor.css`; it reads the
  same docs via `/api/help/tree` + `/api/help/doc` and renders like the Docs page (marked → DOMPurify, hljs per line).
- `help/testing/test-platform.md` documents `TestStrategy`: a new public method must be described there
  (`tests/test_docs_content.py` checks it, and that every relative link / image in `help/` exists).

## Code editor file tree
- `/api/tree?path=` returns **one folder**; the front end loads folders when opened and remembers open ones
  (`localStorage`). Never walk target_dir recursively on the server — it may hold big mounted disks.
  `git_ops.scan_target()` stays on target_dir's filesystem, has a time budget and a short cache.

## Adding a page
1. `routes/<name>.py`: `bp = Blueprint('<name>', __name__)`, view decorated with `@login_required`
   (or deliberately public), `return render_template('<name>.html', ...)`.
2. Add `<name>.bp` to `BLUEPRINTS` in `routes/__init__.py`.
3. `templates/<name>.html`:
   ```jinja
   {% extends 'base.html' %}
   {% block title %}My Page — {% endblock %}
   {% block head %}<link rel="stylesheet" href="{{ asset('css/<name>.css') }}">{% endblock %}
   {% block content %}<main class="page"> … cards … </main>{% endblock %}
   {% block scripts %}<script src="{{ asset('js/<name>.js') }}"></script>{% endblock %}
   ```
   Other blocks: `topbar_tools` (page controls in the top bar), `modals`, `body_class`.
4. Add a `NavItem('<name>.<view>', 'Label', 'fa-solid fa-icon', public=False)` to a section's pages in `core/nav.py`
   (a section with several pages shows them as sub-tabs, like Tests → Run / Logs), or a new `Section` for a new
   area of work. Global tools (popups, Settings, power) are not sections — they go into `.tb-tools` in base.html.
5. Create `static/css/<name>.css` / `static/js/<name>.js` only if the page needs them.

## Adding an API endpoint
- Put it in the blueprint of its feature (or a new one), URL under `/api/...`, decorate with `@login_required`.
- State-changing endpoints use **POST** with a JSON body; read it with `request.get_json(silent=True) or {}`.
- Respond with `jsonify({...})`; errors as `jsonify({'error': msg}), <status>`.
- Read settings via `core.config` accessors (`config.target_dir()`, `config.get(key)`), never module constants.
- Shell: interpolate every argument through `quote()`; use `run_command()` for privileged commands,
  `sh()` for quiet read-only ones. File paths from the client must go through `resolve_inside(path, root)`.

## Front-end conventions
- **Offline only**: the panel runs in closed networks. Never link CDNs/external URLs (scripts, styles, fonts,
  images); put third-party files into `static/vendor/<lib>/` with their license and list them in
  `static/vendor/README.md`. `tests/test_offline.py` enforces this.
- No Bootstrap, no inline `<style>` blocks in pages (tiny page-local styles in `{% block head %}` are the
  exception, e.g. login). Reuse classes from `base.css`/`components.css` before adding new ones:
  layout `.page .grid .grid-main-side .stack .row .spacer`, cards `.card .card-head .card-body`,
  buttons `.btn` + `.btn-primary|success|danger|warning|info|ghost|nav|start|stop|restart` (`.btn-sm|lg|block`),
  forms `.field .input .select-mono .hint .field-row .check-row`, tables `.tbl`, `.badge-*`,
  modals `.modal-overlay(.open) > .modal-box > .modal-head/.modal-body/.modal-foot`, text `.muted .text-ok .text-error`.
- Colours come from CSS variables in `base.css` (`--accent`, `--danger`, `--code`, …); don't hardcode new ones.
- JS: use `App.api(url, {json})` (handles JSON/text, errors, 401 → login), `esc()` for every value inserted
  into HTML, `toast(msg, isError)`, `App.onEscape(fn)` for closing popups. Pass values into inline handlers as
  `esc(JSON.stringify(value))`. Group page logic in one object (`const MyPage = {...}`), like `Dashboard`.
- Server data for JS goes through `window.APP_CONFIG` (built in `core/web.py`) or an API call — never
  Jinja inside `.js` files.
- Link static files with `{{ asset('path') }}` (adds a cache-busting version).

## Verification before finishing
Use the test suite instead of ad-hoc scripts — it is fast, quiet and saves tokens (see `tests/README.md`):
- `python3 -m unittest discover -s tests -t . -q` must pass (prints only failures; ~20 s). While iterating,
  run just the relevant module (`python3 -m unittest tests.test_<feature> -q`).
- New/changed route ⇒ update the URL lists in `tests/test_access.py`; new feature ⇒ add `tests/test_<feature>.py`
  (import `tests.support` first — it isolates `config.json` and `testLogs/`).
- UI changes: `python3 tests/devserver.py &` (port 5099, login off; `--auth` for the anonymous view), then
  `tests/screenshot.sh '<path>[?js=…]' <scratch>/x.png [WxH] [budget_ms] [port]` — it also prints JS errors.
  Look at screenshots only when layout matters; crop with PIL to the area you changed. Kill the server by PID.
- README screenshots: `tests/docs_screenshots.sh` (regenerates `docs/img`; needs `devserver.py --fake-devices`,
  scenarios in `tests/docs_shots/*.js`).
- Update `docs/MANUAL.md` (routes / API tables, tool descriptions) when routes or tools change. `README.md` is the
  project overview (goal, diagrams, screenshots) — keep API details and instructions out of it.
