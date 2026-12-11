"""The incident store and the checkpointer share one SQLite connection, so they must share one lock.

Before the fix the store's setup left a transaction open and each object kept its own lock, so a
store write that came before any checkpoint commit failed with "cannot start a transaction within
a transaction". `agentops approve` failed that way in every one of five runs of the lifecycle
tests on Python 3.13.
"""

import sqlite3
import threading
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from agentops.cli import incident_store
from agentops.graph import checkpoint_serializer


def _saver(tmp_path: Path) -> SqliteSaver:
    connection = sqlite3.connect(tmp_path / "state.sqlite", check_same_thread=False)
    saver = SqliteSaver(connection, serde=checkpoint_serializer())
    saver.setup()
    return saver


def test_a_store_write_comes_first_on_a_fresh_file(tmp_path: Path) -> None:
    saver = _saver(tmp_path)
    store = incident_store(saver)
    assert not saver.conn.in_transaction
    store.put(("incidents",), "first", {"n": 1})
    assert store.get(("incidents",), "first") is not None


def test_the_incident_store_uses_the_checkpointers_lock(tmp_path: Path) -> None:
    saver = _saver(tmp_path)
    assert incident_store(saver).lock is saver.lock


def test_store_and_checkpoint_writes_on_two_threads_do_not_collide(tmp_path: Path) -> None:
    saver = _saver(tmp_path)
    store = incident_store(saver)
    errors: list[BaseException] = []

    def store_writes() -> None:
        try:
            for number in range(300):
                store.put(("incidents",), f"i{number}", {"n": number})
        except BaseException as error:  # noqa: BLE001 - the test reports any failure
            errors.append(error)

    def checkpoint_writes() -> None:
        try:
            for number in range(300):
                with saver.cursor() as cursor:
                    cursor.execute(
                        "INSERT INTO writes (thread_id, checkpoint_ns, checkpoint_id, task_id,"
                        " idx, channel, type, value) VALUES (?, '', ?, 't', 0, 'c', 'json', ?)",
                        (f"t{number}", f"c{number}", b"{}"),
                    )
        except BaseException as error:  # noqa: BLE001 - the test reports any failure
            errors.append(error)

    threads = [threading.Thread(target=store_writes), threading.Thread(target=checkpoint_writes)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert len(store.search(("incidents",), limit=1000)) == 300
