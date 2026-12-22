"""Compatibility entry point. Only scripts/collector.py implements the scanner."""
from pathlib import Path
import sys
import runpy
import importlib.util

_entry = Path(__file__).resolve().parent / 'scripts' / 'collector.py'
sys.path.insert(0, str(_entry.parent))
if __name__ == '__main__':
    runpy.run_path(str(_entry),run_name='__main__')
else:
    _spec = importlib.util.spec_from_file_location(__name__, _entry)
    _module = importlib.util.module_from_spec(_spec)
    sys.modules[__name__] = _module
    _spec.loader.exec_module(_module)
