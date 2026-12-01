# -*- coding: utf-8 -*-
"""Raw-project root for author-side / controlled-access scripts.

Set CAAE_RAW_ROOT to the local raw project layout (see CONTROLLED_ACCESS.md).
Public-only reproduction needs none of these scripts: use the five public
editions named in README.md instead.
"""
import os

RAW_ROOT = os.environ.get('CAAE_RAW_ROOT', '')


def raw(*parts):
    if not RAW_ROOT:
        raise SystemExit('CAAE_RAW_ROOT is not set. This script needs the raw '
                         'project layout; request controlled access '
                         '(CONTROLLED_ACCESS.md) or use the public editions '
                         'listed in README.md.')
    return os.path.join(RAW_ROOT, *parts)