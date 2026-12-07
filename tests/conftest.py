import os

import pytest

from dvp_copilot.ccx import find_ccx


@pytest.fixture
def ccx():
    """Skip solver tests without ccx locally; CI sets DVP_REQUIRE_CCX=1 so they never silently skip there."""
    exe = find_ccx()
    if exe is None:
        if os.environ.get("DVP_REQUIRE_CCX"):
            pytest.fail("DVP_REQUIRE_CCX is set but CalculiX was not found")
        pytest.skip("CalculiX not installed")
    return exe
