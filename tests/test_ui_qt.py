"""Проверка окна с настоящим Qt (offscreen). Пропускается, если нет PySide6."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from prf.app.service import AppService  # noqa: E402
from prf.db import Database, Repository  # noqa: E402
from prf.db.seed import seed_if_empty  # noqa: E402
from prf.ui.main_window import MainController  # noqa: E402


def make_controller():
    QApplication.instance() or QApplication([])
    repo = Repository(Database(":memory:"))
    seed_if_empty(repo)
    controller = MainController(AppService(repo))
    controller.show_dialogs = False
    return controller


def select_compute(controller, name):
    combo = controller.ui.computeFunction
    combo.setCurrentIndex(combo.findText(name))


def test_library_is_filled_and_searchable():
    controller = make_controller()
    total = controller.ui.functionList.count()
    assert total > 20
    controller.ui.searchEdit.setText("простое")
    assert controller.ui.functionList.count() == 1
    controller.ui.searchEdit.setText("")
    assert controller.ui.functionList.count() == total


def test_selecting_function_shows_details():
    controller = make_controller()
    controller.ui.searchEdit.setText("fact")
    controller.ui.functionList.setCurrentRow(0)
    assert controller.ui.nameLabel.text() == "fact"
    assert "Арность: 1" in controller.ui.descriptionView.toPlainText()


def test_run_updates_result_trace_and_history():
    controller = make_controller()
    select_compute(controller, "add")
    controller.ui.argsEdit.setText("4 3")
    controller.ui.modelCombo.setCurrentIndex(controller.ui.modelCombo.findText("Тьюринг"))
    controller.run_selected()
    assert "= 7" in controller.ui.resultLabel.text()
    assert controller.ui.traceList.count() > 1
    assert controller.ui.playButton.isEnabled()
    controller._play_next()
    assert controller.ui.traceList.currentRow() == 1
    controller.refresh_history()
    assert controller.ui.historyTable.rowCount() == 1


def test_compare_fills_table():
    controller = make_controller()
    select_compute(controller, "add")
    controller.ui.argsEdit.setText("2 5")
    controller.compare_models()
    assert controller.ui.compareTable.rowCount() == 4
    assert "результат 7" in controller.ui.resultLabel.text()


def test_bad_arguments_do_not_crash():
    controller = make_controller()
    select_compute(controller, "add")
    controller.ui.argsEdit.setText("1")
    controller.run_selected()
    assert "нужно аргументов" in controller.ui.statusBar().currentMessage()


def test_delete_and_restore():
    controller = make_controller()
    total = controller.ui.functionList.count()
    controller.ui.searchEdit.setText("min")
    controller.ui.functionList.setCurrentRow(0)
    assert controller.ui.nameLabel.text() == "min"
    controller.delete_selected()
    controller.ui.searchEdit.setText("")
    assert controller.ui.functionList.count() == total - 1
    assert controller.ui.restoreButton.isEnabled()
    controller.restore_last()
    assert controller.ui.functionList.count() == total


def test_constructor_creates_function():
    controller = make_controller()
    ui = controller.ui
    ui.ctorFirst.setCurrentIndex(ui.ctorFirst.findText("add"))
    ui.ctorInner.setText("I_2^1, I_2^1")
    assert "Арность: 2" in ui.ctorPreview.text()
    ui.ctorName.setText("двойное")
    controller.create_function()
    assert ui.ctorName.text() == ""
    ui.searchEdit.setText("двойное")
    assert ui.functionList.count() == 1


def test_theme_toggle_is_saved():
    controller = make_controller()
    controller.ui.actionDarkTheme.setChecked(True)
    assert controller.service.get_theme() == "dark"
    controller.ui.actionDarkTheme.setChecked(False)
    assert controller.service.get_theme() == "light"
