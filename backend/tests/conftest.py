"""Tests use their own empty storage folder, never the real one."""

import os
import tempfile

os.environ["STREAMOPS_STORAGE"] = tempfile.mkdtemp(prefix="streamops-test-")
