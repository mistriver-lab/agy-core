"""
Global Lifecycle Hooks test suite (SPEC-17 / SPEC-32).
Alias / mirror test module pointing to test_global_hook_circuit_breaker.
"""
from tests.test_global_hook_circuit_breaker import *

import pytest
pytestmark = pytest.mark.slow
