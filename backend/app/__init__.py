import os
import sys

# Make the shared ``cvdxai`` package (repo root) importable from the backend.
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if os.path.isdir(os.path.join(_ROOT, "cvdxai")) and _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
