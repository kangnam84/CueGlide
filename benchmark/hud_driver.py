"""Run the 16-case inventory against a private no-window server.

Default is model-unconfigured and non-live; skipped/manual cases are not passes.
--live is for the team lead's isolated practice desktop only.
"""
import argparse
import os
import queue
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from benchmark import hud_eval


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--configured-model', action='store_true')
    parser.add_argument('--timeout', default='15')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix='hud-red-') as profile:
        env = dict(os.environ, LOCALAPPDATA=profile, PYTHONIOENCODING='utf-8')
        if not args.configured_model:
            for key in ('CUEGLIDE_BASE_URL','CUEGLIDE_MODEL','CUEGLIDE_API_KEY'):
                env.pop(key, None)
        process = subprocess.Popen([sys.executable,'-u','-m','cueglide.hud','--no-window'],
            cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding='utf-8')
        lines = queue.Queue()
        def read():
            for line in process.stdout:
                if line.startswith('http://127.0.0.1:'): lines.put(line.strip())
        threading.Thread(target=read, daemon=True).start()
        try:
            try: url = urlsplit(lines.get(timeout=30))
            except queue.Empty:
                print('HUD startup failed or timed out; no credentials printed.')
                return 2
            token = parse_qs(url.query)['t'][0]
            argv = ['--url',url.scheme+'://'+url.netloc,'--token',token,'--timeout',args.timeout]
            if args.live: argv.append('--live')
            return hud_eval.main(argv)
        finally:
            process.terminate()
            try: process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill(); process.wait(timeout=10)
            process.stdout.close()


if __name__ == '__main__':
    raise SystemExit(main())
