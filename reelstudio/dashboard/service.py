"""Keep `reel dashboard` running: a LaunchAgent on macOS, a systemd --user unit on Linux (logs in ~/.config/reelstudio/logs)."""
from __future__ import annotations

import os
import platform
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from ..studio import ROOT, ReelError
from .db import home

LABEL = 'com.reelstudio.dashboard'
UNIT = 'reelstudio-dashboard.service'
PATH = '/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin'  # ffmpeg, npx, the agent CLI


def command(port: int, python: str | None = None) -> list[str]:
    return [python or sys.executable, '-m', 'reelstudio', 'dashboard', '--port', str(port), '--no-open']


def launchd_plist(port: int, *, python: str | None = None, root: Path = ROOT, logs: Path | None = None) -> str:
    logs = logs or home() / 'logs'
    args = '\n'.join(f'    <string>{escape(a)}</string>' for a in command(port, python))
    env_path = escape(f'{Path(python or sys.executable).parent}:{os.environ.get("PATH") or PATH}')
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>{LABEL}</string>
  <key>ProgramArguments</key>
  <array>
{args}
  </array>
  <key>WorkingDirectory</key>
  <string>{escape(str(root))}</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>{env_path}</string>
  </dict>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>ThrottleInterval</key>
  <integer>30</integer>
  <key>StandardOutPath</key>
  <string>{escape(str(logs / 'dashboard.log'))}</string>
  <key>StandardErrorPath</key>
  <string>{escape(str(logs / 'dashboard.err.log'))}</string>
</dict>
</plist>
"""


def systemd_unit(port: int, *, python: str | None = None, root: Path = ROOT, logs: Path | None = None) -> str:
    logs = logs or home() / 'logs'
    cmd = ' '.join(f'"{a}"' if ' ' in a else a for a in command(port, python))
    return f"""[Unit]
Description=The Boring Reel Studio - Growth Studio dashboard (127.0.0.1:{port})

[Service]
WorkingDirectory={root}
Environment=PATH={Path(python or sys.executable).parent}:{PATH}
ExecStart={cmd}
Restart=always
RestartSec=30
StandardOutput=append:{logs / 'dashboard.log'}
StandardError=append:{logs / 'dashboard.err.log'}

[Install]
WantedBy=default.target
"""


def _paths() -> tuple[str, Path]:
    system = platform.system()
    if system == 'Darwin':
        return system, Path.home() / 'Library' / 'LaunchAgents' / f'{LABEL}.plist'
    if system == 'Linux':
        return system, Path.home() / '.config' / 'systemd' / 'user' / UNIT
    raise ReelError(f'no background service for {system}: run `reel dashboard` in a terminal instead')


def install(port: int, run=subprocess.run) -> str:
    system, path = _paths()
    (home() / 'logs').mkdir(parents=True, exist_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    if system == 'Darwin':
        path.write_text(launchd_plist(port))
        domain = f'gui/{os.getuid()}'
        run(['launchctl', 'bootout', f'{domain}/{LABEL}'], capture_output=True)  # replace an older copy
        run(['launchctl', 'bootstrap', domain, str(path)], check=True)
    else:
        path.write_text(systemd_unit(port))
        run(['systemctl', '--user', 'daemon-reload'], check=True)
        run(['systemctl', '--user', 'enable', '--now', UNIT], check=True)
    return f'installed {path}: the dashboard runs at http://127.0.0.1:{port} (logs in {home() / "logs"})'


def uninstall(run=subprocess.run) -> str:
    system, path = _paths()
    if system == 'Darwin':
        run(['launchctl', 'bootout', f'gui/{os.getuid()}/{LABEL}'], capture_output=True)
    else:
        run(['systemctl', '--user', 'disable', '--now', UNIT], capture_output=True)
    existed = path.exists()
    path.unlink(missing_ok=True)
    if system == 'Linux':
        run(['systemctl', '--user', 'daemon-reload'], capture_output=True)
    return f'removed {path}' if existed else 'no service was installed'


def status(run=subprocess.run) -> str:
    system, path = _paths()
    if not path.exists():
        return 'not installed (reel dashboard --install)'
    if system == 'Darwin':
        r = run(['launchctl', 'print', f'gui/{os.getuid()}/{LABEL}'], capture_output=True, text=True)
        state = next((ln.strip() for ln in (r.stdout or '').splitlines() if ln.strip().startswith('state =')), 'not loaded')
    else:
        r = run(['systemctl', '--user', 'is-active', UNIT], capture_output=True, text=True)
        state = (r.stdout or '').strip() or 'unknown'
    return f'installed: {path} ({state}); logs in {home() / "logs"}'
