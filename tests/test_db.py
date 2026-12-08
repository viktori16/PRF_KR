import logging

import pytest

from prf.core.library import LIBRARY, add, mul
from prf.core.prf import Succ
from prf.db import (Database, DuplicateNameError, NotFoundError, Repository,
                    ValidationError)
from prf.db.log_handler import SQLiteLogHandler, attach_db_logging
from prf.db.seed import BASE_FUNCTIONS, seed_if_empty


def make_repo():
    return Repository(Database(":memory:"))


def test_schema_created():
    db = Database(":memory:")
    names = {r["name"] for r in db.query(
        "SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"functions", "tags", "function_tags", "runs", "logs", "settings"} <= names
    assert db.version == 2
    columns = {row[1] for row in db.query("PRAGMA table_info(runs)")}
    assert {"execution_time", "steps"} <= columns


def test_add_and_get_function():
    repo = make_repo()
    stored = repo.add_function("  сумма ", add, "x + y", tags=["Арифметика", " база "])
    assert stored.name == "сумма"
    assert stored.tags == ["арифметика", "база"]
    assert repo.get_function(stored.id).description == "x + y"
    assert repo.get_by_name("сумма").id == stored.id
    assert stored.build()(3, 4) == 7


def test_add_accepts_dict_definition():
    repo = make_repo()
    stored = repo.add_function("следующее", Succ().to_dict())
    assert stored.build()(9) == 10


@pytest.mark.parametrize("name", ["", "   ", "x" * 101])
def test_invalid_name(name):
    with pytest.raises(ValidationError):
        make_repo().add_function(name, add)


def test_invalid_definition_and_tag():
    repo = make_repo()
    with pytest.raises(ValidationError):
        repo.add_function("плохая", {"type": "nope"})
    with pytest.raises(ValidationError):
        repo.add_function("плохая", {"zzz": 1})
    with pytest.raises(ValidationError):
        repo.add_function("с меткой", add, tags=["  "])
    assert repo.count_functions(include_deleted=True) == 0


def test_duplicate_name_rejected():
    repo = make_repo()
    repo.add_function("f", add)
    with pytest.raises(DuplicateNameError):
        repo.add_function("f", mul)


def test_not_found():
    repo = make_repo()
    with pytest.raises(NotFoundError):
        repo.get_function(42)
    with pytest.raises(NotFoundError):
        repo.get_by_name("нет")


def test_list_filter_and_search():
    repo = make_repo()
    repo.add_function("Сумма", add, "сложение", tags=["арифметика"])
    repo.add_function("произведение", mul, "умножение 100%", tags=["арифметика", "база"])
    repo.add_function("следующее", Succ(), "", tags=["база"])
    assert [f.name for f in repo.list_functions()] == ["произведение", "следующее", "Сумма"]
    assert [f.name for f in repo.list_functions(tag="база")] == ["произведение", "следующее"]
    assert [f.name for f in repo.list_functions(search="слож")] == ["Сумма"]
    assert [f.name for f in repo.list_functions(search="100%")] == ["произведение"]
    assert [f.name for f in repo.list_functions(search="СЛОЖ")] == ["Сумма"]
    assert [f.name for f in repo.list_functions(search="сумма")] == ["Сумма"]
    assert repo.list_functions(search="нет такого") == []
    assert repo.list_tags() == [("арифметика", 2), ("база", 2)]


def test_update_function():
    repo = make_repo()
    stored = repo.add_function("f", add, "старое", tags=["a"])
    updated = repo.update_function(stored.id, name="g", description="новое",
                                   function=mul, tags=["b", "c"])
    assert (updated.name, updated.description, updated.tags) == ("g", "новое", ["b", "c"])
    assert updated.build()(3, 4) == 12
    repo.add_function("h", add)
    with pytest.raises(DuplicateNameError):
        repo.update_function(stored.id, name="h")
    assert repo.get_function(stored.id).name == "g"


def test_soft_delete_hides_function():
    repo = make_repo()
    stored = repo.add_function("f", add, tags=["t"])
    repo.delete_function(stored.id)
    assert repo.list_functions() == []
    assert repo.count_functions() == 0
    assert repo.count_functions(include_deleted=True) == 1
    assert repo.list_tags() == []
    with pytest.raises(NotFoundError):
        repo.get_function(stored.id)
    assert repo.get_function(stored.id, include_deleted=True).deleted_at is not None
    with pytest.raises(NotFoundError):
        repo.delete_function(stored.id)


def test_restore_last_deleted_order():
    repo = make_repo()
    first = repo.add_function("a", add)
    second = repo.add_function("b", mul)
    third = repo.add_function("c", Succ())
    repo.delete_function(second.id)
    repo.delete_function(first.id)
    repo.delete_function(third.id)
    assert [f.name for f in repo.list_deleted()] == ["c", "a", "b"]
    assert repo.restore_last_deleted().name == "c"
    assert repo.restore_last_deleted().name == "a"
    assert repo.restore_last_deleted().name == "b"
    assert repo.restore_last_deleted() is None
    assert [f.name for f in repo.list_functions()] == ["a", "b", "c"]


def test_restore_keeps_tags_and_definition():
    repo = make_repo()
    stored = repo.add_function("f", add, tags=["x", "y"])
    repo.delete_function(stored.id)
    restored = repo.restore_function(stored.id)
    assert restored.tags == ["x", "y"]
    assert restored.build()(2, 2) == 4


def test_restore_conflict_when_name_taken():
    repo = make_repo()
    old = repo.add_function("f", add)
    repo.delete_function(old.id)
    repo.add_function("f", mul)
    with pytest.raises(DuplicateNameError):
        repo.restore_function(old.id)
    with pytest.raises(DuplicateNameError):
        repo.restore_last_deleted()
    assert len(repo.list_deleted()) == 1


def test_restore_not_deleted():
    repo = make_repo()
    stored = repo.add_function("f", add)
    with pytest.raises(NotFoundError):
        repo.restore_function(stored.id)


def test_purge_deleted_keeps_run_history():
    repo = make_repo()
    keep = repo.add_function("keep", add, tags=["общая"])
    gone = repo.add_function("gone", mul, tags=["общая", "лишняя"])
    repo.record_run("ПРФ", [2, 3], 6, 10, 0.001, function_id=gone.id)
    repo.delete_function(gone.id)
    assert repo.purge_deleted() == 1
    assert repo.list_deleted() == []
    run = repo.list_runs()[0]
    assert run.function_id is None and run.function_name == "gone"
    assert [t for t, _ in repo.list_tags()] == ["общая"]
    assert repo.get_function(keep.id).name == "keep"


def test_runs_history():
    repo = make_repo()
    stored = repo.add_function("f", add)
    repo.record_run("ПРФ", [2, 3], 5, 11, 0.01, function_id=stored.id)
    repo.record_run("URM", (2, 3), 5, 22, 0.02, function_id=stored.id)
    repo.record_run("ПРФ", [1], 2, 1, 0.0, function_name="S")
    runs = repo.list_runs()
    assert [r.model for r in runs] == ["ПРФ", "URM", "ПРФ"]
    assert runs[1].args == [2, 3] and runs[1].function_name == "f"
    assert runs[0].steps == 1 and runs[0].seconds == 0.0
    assert runs[1].steps == 22 and runs[1].seconds == 0.02
    assert len(repo.list_runs(function_id=stored.id)) == 2
    assert len(repo.list_runs(model="URM")) == 1
    assert len(repo.list_runs(limit=1)) == 1
    assert repo.clear_runs() == 3
    assert repo.list_runs() == []


def test_settings():
    repo = make_repo()
    assert repo.get_setting("theme") is None
    assert repo.get_setting("theme", "light") == "light"
    repo.set_setting("theme", "dark")
    repo.set_setting("theme", "light")
    assert repo.get_setting("theme") == "light"


def test_data_persists_in_file(tmp_path):
    path = tmp_path / "nested" / "prf.db"
    db = Database(path)
    repo = Repository(db)
    repo.add_function("f", add, tags=["t"])
    repo.set_setting("theme", "dark")
    db.close()
    again = Repository(Database(path))
    assert again.get_by_name("f").build()(1, 2) == 3
    assert again.get_setting("theme") == "dark"


def test_seed_if_empty_is_idempotent_and_respects_deletions():
    repo = make_repo()
    assert seed_if_empty(repo) == len(LIBRARY) + len(BASE_FUNCTIONS)
    assert seed_if_empty(repo) == 0
    for stored in repo.list_functions():
        repo.delete_function(stored.id)
    assert seed_if_empty(repo) == 0
    assert repo.count_functions() == 0


def test_seeded_functions_compute_like_library():
    repo = make_repo()
    seed_if_empty(repo)
    originals = dict(LIBRARY)
    originals.update({name: item[0] for name, item in BASE_FUNCTIONS.items()})
    for name, original in originals.items():
        restored = repo.get_by_name(name).build()
        args = (3,) * original.arity
        assert restored(*args) == original(*args)


def test_log_handler_writes_to_db():
    repo = make_repo()
    handler = SQLiteLogHandler(repo, level=logging.INFO)
    log = logging.getLogger("prf.test_db_handler")
    log.setLevel(logging.DEBUG)
    log.addHandler(handler)
    try:
        log.debug("скрыто")
        log.info("привет %s", "мир")
        log.error("сбой")
    finally:
        log.removeHandler(handler)
    entries = repo.list_logs()
    assert [(e.level, e.message) for e in entries] == [("ERROR", "сбой"),
                                                       ("INFO", "привет мир")]
    assert [e.message for e in repo.list_logs(level="error")] == ["сбой"]
    assert repo.clear_logs() == 2


def test_repository_actions_are_logged():
    repo = make_repo()
    handler = attach_db_logging(repo)
    try:
        stored = repo.add_function("f", add)
        repo.delete_function(stored.id)
        repo.restore_last_deleted()
    finally:
        logging.getLogger("prf").removeHandler(handler)
    messages = [e.message for e in reversed(repo.list_logs())]
    assert messages == ["Добавлена функция «f»", "Удалена функция «f»",
                        "Восстановлена функция «f»"]


def test_two_database_connections_share_the_same_file(tmp_path):
    """Настольный и веб-процессы видят изменения через общий SQLite-файл."""
    db_path = tmp_path / "shared" / "prf.db"
    desktop_db = Database(db_path)
    web_db = Database(db_path)
    desktop_repo = Repository(desktop_db)
    web_repo = Repository(web_db)

    desktop_repo.add_function("shared_from_desktop", add)
    assert web_repo.get_by_name("shared_from_desktop").name == "shared_from_desktop"

    web_repo.add_function("shared_from_web", mul)
    assert desktop_repo.get_by_name("shared_from_web").name == "shared_from_web"

    desktop_db.close()
    web_db.close()
