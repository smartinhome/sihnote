import sys

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture(autouse=True, scope="session")
def mock_bluetooth_adapters():
    """Integracja nie używa Bluetooth – bez łatek adapterów z pytest-homeassistant."""
    yield


if sys.platform == "win32":
    import pytest_socket

    # Pętla asyncio na Windows tworzy socketpair przez localhost – pytest-socket go blokuje.
    pytest_socket.disable_socket = lambda *a, **k: None
