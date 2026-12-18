"""
Общие фикстуры pytest для тестов портала «Воля».
"""

import shutil
import tempfile
from pathlib import Path
import pytest
from PySide6.QtWidgets import QApplication

from portal_volya.core.crypto import KeyPair
from portal_volya.core.genesis import ensure_genesis_tree
from portal_volya.storage.dag_store import DagStore


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if not app:
        app = QApplication([])
    return app


@pytest.fixture
def temp_node_dir():
    d = Path(tempfile.mkdtemp(prefix="test_volya_fixture_"))
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def temp_store_with_genesis():
    """Временное хранилище DAG с посаженным генезисом и тремя ключами."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="test_store_with_genesis_"))
    store = DagStore(db_path=tmp_dir / "dag.rocksdb")

    key_sigom = KeyPair.generate()
    key_ladomir = KeyPair.generate()
    key_eira = KeyPair.generate()

    ensure_genesis_tree(store, key_sigom, key_ladomir, key_eira)

    yield store, key_sigom, key_ladomir, key_eira

    store.close()
    shutil.rmtree(tmp_dir, ignore_errors=True)
