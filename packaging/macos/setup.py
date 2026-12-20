"""Build-only py2app configuration; no runtime dependency additions."""
import plistlib
from pathlib import Path
from setuptools import setup

HERE = Path(__file__).resolve().parent
with (HERE / 'Info.plist').open('rb') as source:
    plist = plistlib.load(source)
setup(name='Dokkaebi', version='0.4.0', app=[str(HERE / 'launcher.py')],
      options={'py2app': {'plist': plist, 'packages': ['cueglide']}},
      setup_requires=[])
