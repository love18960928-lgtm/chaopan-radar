#!/usr/bin/env python3
"""Root compatibility entry: use the validated scripts T86 parser and CLI.

Do not keep a second, older, date-blind parser in the repository root.
Maintains imports used by legacy QA and scripts while preserving the official
T86 validation, timeout behavior, and --allow-unavailable semantics.
"""
from scripts.update_institutions import (  # noqa: F401
    T86Unavailable, parse_t86, fetch_t86, mark_unavailable,
    candidate_date, col, run,
)

if __name__ == '__main__':
    import runpy
    runpy.run_module('scripts.update_institutions', run_name='__main__')
