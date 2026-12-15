import os
import tempfile

# Before hunter_outreach.sb chooses Sellbird's folder, and before anything imports Sellbird.
os.environ["HUNTER_HOME"] = tempfile.mkdtemp(prefix="hunter-outreach-test-")
os.environ.pop("HUNTER_WORKSPACE", None)

import keyring  # noqa: E402
import keyring.backend  # noqa: E402
import keyring.errors  # noqa: E402
import pytest  # noqa: E402

from hunter import store  # noqa: E402


class MemoryKeyring(keyring.backend.KeyringBackend):
    """The operating system's keychain, kept in memory for tests."""

    priority = 1

    def __init__(self):
        super().__init__()
        self.items = {}

    def get_password(self, service, username):
        return self.items.get((service, username))

    def set_password(self, service, username, password):
        self.items[(service, username)] = password

    def delete_password(self, service, username):
        if self.items.pop((service, username), None) is None:
            raise keyring.errors.PasswordDeleteError(username)


@pytest.fixture(autouse=True)
def memory_keyring():
    ring = MemoryKeyring()
    keyring.set_keyring(ring)
    return ring


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setenv("HUNTER_HOME", str(tmp_path / "hunter"))
    monkeypatch.delenv("HUNTER_WORKSPACE", raising=False)
    connection = store.connect()
    yield connection
    connection.close()
