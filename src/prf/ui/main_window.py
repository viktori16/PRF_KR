"""Главное окно: загрузка .ui из Qt Designer и связывание с прикладным слоем."""
from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import (QEasingCurve, QFile, QIODevice, QPropertyAnimation, Qt,
                            QTimer)
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import (QApplication, QGraphicsOpacityEffect, QListWidgetItem,
                               QMessageBox, QTableWidgetItem, QWidget)

from ..app.service import (AppService, Frame, RunOutcome, UserError, format_args,
                           format_seconds, frame_to_html, parse_names)

logger = logging.getLogger("prf.ui")

UI_DIR = Path(__file__).resolve().parent
KIND_BY_INDEX = ("compose", "primrec", "mu")
RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def load_ui(name: str) -> QWidget:
    """Загрузить окно из файла .ui, лежащего рядом с этим модулем."""
    loader = QUiLoader()
    file = QFile(str(UI_DIR / name))
    if not file.open(QIODevice.OpenModeFlag.ReadOnly):
        raise FileNotFoundError(f"не удалось открыть {name}")
    try:
        widget = loader.load(file)
    finally:
        file.close()
    if widget is None:
        raise RuntimeError(loader.errorString())
    return widget


def _item(text: str, align=None) -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    if align is not None:
        item.setTextAlignment(align)
    return item


class MainController:
    """Окно приложения: интерфейс описан в main_window.ui, логика в AppService."""

    def __init__(self, service: AppService) -> None:
        self.service = service
        self.show_dialogs = True
        self.ui = load_ui("main_window.ui")
        self._frames: list[Frame] = []
        self.ui.tapeLabel.setTextFormat(Qt.TextFormat.RichText)
        self._build_animations()
        self._connect_signals()
        self._apply_theme(self.service.get_theme())
        self.refresh_all()

    def show(self) -> None:
        self.ui.show()

    def _build_animations(self) -> None:
        ui = self.ui
        self._fade_effect = QGraphicsOpacityEffect(ui.resultFrame)
        ui.resultFrame.setGraphicsEffect(self._fade_effect)
        self._fade = QPropertyAnimation(self._fade_effect, b"opacity", ui)
        self._fade.setDuration(450)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._timer = QTimer(ui)
        self._timer.timeout.connect(self._play_next)
        self._set_speed(ui.speedSlider.value())

    def _connect_signals(self) -> None:
        ui = self.ui
        ui.tabs.currentChanged.connect(self._on_tab_changed)
        ui.actionDarkTheme.toggled.connect(self._on_theme_toggled)

        ui.searchEdit.textChanged.connect(self.refresh_library)
        ui.tagCombo.currentIndexChanged.connect(self.refresh_library)
        ui.functionList.currentItemChanged.connect(self._show_details)
        ui.functionList.itemDoubleClicked.connect(self._open_in_compute)
        ui.deleteButton.clicked.connect(self.delete_selected)
        ui.restoreButton.clicked.connect(self.restore_last)
        ui.purgeButton.clicked.connect(self.purge_deleted)

        ui.ctorKind.currentIndexChanged.connect(self._update_ctor_layout)
        ui.ctorFirst.currentIndexChanged.connect(self._preview_ctor)
        ui.ctorSecond.currentIndexChanged.connect(self._preview_ctor)
        ui.ctorInner.textChanged.connect(self._preview_ctor)
        ui.createButton.clicked.connect(self.create_function)

        ui.computeFunction.currentIndexChanged.connect(self._on_compute_function_changed)
        ui.runButton.clicked.connect(self.run_selected)
        ui.argsEdit.returnPressed.connect(self.run_selected)
        ui.compareButton.clicked.connect(self.compare_models)
        ui.traceList.currentRowChanged.connect(self._show_frame)
        ui.playButton.clicked.connect(self._toggle_play)
        ui.speedSlider.valueChanged.connect(self._set_speed)

        ui.clearHistoryButton.clicked.connect(self.clear_history)
        ui.logLevelCombo.currentIndexChanged.connect(self.refresh_logs)
        ui.clearLogButton.clicked.connect(self.clear_logs)

    def _status(self, text: str) -> None:
        self.ui.statusBar().showMessage(text, 6000)

    def _warn(self, text: str) -> None:
        self.ui.statusBar().showMessage(f"⚠ {text}", 8000)
        if self.show_dialogs:
            QMessageBox.warning(self.ui, "Курсовая", text)

    def _confirm(self, text: str) -> bool:
        if not self.show_dialogs:
            return True
        answer = QMessageBox.question(self.ui, "Курсовая", text)
        return answer == QMessageBox.StandardButton.Yes

    def _animate_result(self) -> None:
        self._fade.stop()
        self._fade.start()

    def refresh_all(self) -> None:
        self.refresh_library()
        self.refresh_compute_combo()
        self.refresh_ctor_combos()
        self.refresh_history()
        self.refresh_logs()

    def _refresh_function_views(self) -> None:
        self.refresh_library()
        self.refresh_compute_combo()
        self.refresh_ctor_combos()

    def _on_tab_changed(self, index: int) -> None:
        name = self.ui.tabs.widget(index).objectName()
        handlers = {
            "libraryTab": self.refresh_library,
            "constructorTab": self.refresh_ctor_combos,
            "computeTab": self.refresh_compute_combo,
            "historyTab": self.refresh_history,
            "logTab": self.refresh_logs,
        }
        handler = handlers.get(name)
        if handler:
            handler()

    def _on_theme_toggled(self, checked: bool) -> None:
        theme = "dark" if checked else "light"
        self.service.set_theme(theme)
        self._apply_theme(theme)

    def _apply_theme(self, theme: str) -> None:
        css = (UI_DIR / "styles" / f"{theme}.qss").read_text(encoding="utf-8")
        QApplication.instance().setStyleSheet(css)
        self.ui.actionDarkTheme.blockSignals(True)
        self.ui.actionDarkTheme.setChecked(theme == "dark")
        self.ui.actionDarkTheme.blockSignals(False)

    # ---------------------------------------------------------------- библиотека

    def _selected_function_id(self) -> int | None:
        item = self.ui.functionList.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def refresh_library(self, *_args) -> None:
        ui = self.ui
        selected = self._selected_function_id()
        current_tag = ui.tagCombo.currentData()
        ui.tagCombo.blockSignals(True)
        ui.tagCombo.clear()
        ui.tagCombo.addItem("Все метки", None)
        for tag, count in self.service.tags():
            ui.tagCombo.addItem(f"{tag} ({count})", tag)
        index = ui.tagCombo.findData(current_tag) if current_tag else 0
        ui.tagCombo.setCurrentIndex(max(index, 0))
        ui.tagCombo.blockSignals(False)

        functions = self.service.functions(
            tag=ui.tagCombo.currentData(), search=ui.searchEdit.text())
        ui.functionList.blockSignals(True)
        ui.functionList.clear()
        for stored in functions:
            item = QListWidgetItem(stored.name)
            item.setData(Qt.ItemDataRole.UserRole, stored.id)
            ui.functionList.addItem(item)
            if stored.id == selected:
                ui.functionList.setCurrentItem(item)
        ui.functionList.blockSignals(False)
        self._show_details()
        has_deleted = self.service.deleted_count() > 0
        ui.restoreButton.setEnabled(has_deleted)
        ui.purgeButton.setEnabled(has_deleted)

    def _show_details(self, *_args) -> None:
        ui = self.ui
        function_id = self._selected_function_id()
        ui.deleteButton.setEnabled(function_id is not None)
        if function_id is None:
            ui.nameLabel.setText("Выберите функцию")
            ui.tagsLabel.setText("")
            ui.descriptionView.setPlainText("")
            return
        try:
            stored = self.service.get_function(function_id)
            function = stored.build()
            models = ", ".join(self.service.models_for(stored))
            text = (f"{stored.description}\n\nФормула:\n{function.formula()}\n\n"
                    f"Арность: {function.arity}\nМодели вычисления: {models}\n"
                    f"Создана: {stored.created_at}")
        except Exception as exc:
            self._warn(str(exc))
            return
        ui.nameLabel.setText(stored.name)
        ui.tagsLabel.setText("Метки: " + (", ".join(stored.tags) or "—"))
        ui.descriptionView.setPlainText(text)

    def _open_in_compute(self, item: QListWidgetItem) -> None:
        index = self.ui.computeFunction.findData(item.data(Qt.ItemDataRole.UserRole))
        if index >= 0:
            self.ui.computeFunction.setCurrentIndex(index)
        self.ui.tabs.setCurrentWidget(self.ui.computeTab)

    def delete_selected(self) -> None:
        function_id = self._selected_function_id()
        if function_id is None:
            return
        try:
            stored = self.service.delete_function(function_id)
        except UserError as exc:
            self._warn(str(exc))
            return
        self._refresh_function_views()
        self._status(f"Удалена «{stored.name}». Её можно вернуть кнопкой "
                     f"«Восстановить последнюю удалённую»")

    def restore_last(self) -> None:
        try:
            stored = self.service.restore_last()
        except UserError as exc:
            self._warn(str(exc))
            return
        if stored is None:
            self._status("Удалённых функций нет")
            return
        self._refresh_function_views()
        self._status(f"Восстановлена «{stored.name}»")

    def purge_deleted(self) -> None:
        if not self._confirm("Окончательно удалить все функции из корзины?"):
            return
        count = self.service.purge_deleted()
        self._refresh_function_views()
        self._status(f"Окончательно удалено функций: {count}")

    # ---------------------------------------------------------------- конструктор

    def _ctor_kind(self) -> str:
        return KIND_BY_INDEX[self.ui.ctorKind.currentIndex()]

    def refresh_ctor_combos(self, *_args) -> None:
        names = [stored.name for stored in self.service.functions()]
        for combo in (self.ui.ctorFirst, self.ui.ctorSecond):
            current = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(names)
            combo.setCurrentIndex(max(combo.findText(current), 0))
            combo.blockSignals(False)
        self._update_ctor_layout()

    def _update_ctor_layout(self, *_args) -> None:
        ui = self.ui
        kind = self._ctor_kind()
        labels = {
            "compose": ("Внешняя функция h", "", True, False),
            "primrec": ("Базис g", "Шаг h", False, True),
            "mu": ("Функция f", "", False, False),
        }
        first, second, show_inner, show_second = labels[kind]
        ui.ctorFirstLabel.setText(first)
        ui.ctorSecondLabel.setText(second)
        for widget in (ui.ctorInnerLabel, ui.ctorInner):
            widget.setVisible(show_inner)
        for widget in (ui.ctorSecondLabel, ui.ctorSecond):
            widget.setVisible(show_second)
        self._preview_ctor()

    def _ctor_arguments(self) -> tuple[str, str, str, list[str]]:
        ui = self.ui
        kind = self._ctor_kind()
        second = ui.ctorSecond.currentText() if kind == "primrec" else ""
        inner = parse_names(ui.ctorInner.text()) if kind == "compose" else []
        return kind, ui.ctorFirst.currentText(), second, inner

    def _preview_ctor(self, *_args) -> None:
        kind, first, second, inner = self._ctor_arguments()
        try:
            function = self.service.construct(kind, first, second, inner)
        except UserError as exc:
            self.ui.ctorPreview.setText(f"⚠ {exc}")
            return
        self.ui.ctorPreview.setText(
            f"Формула: {function.formula()}\nАрность: {function.arity}")

    def create_function(self) -> None:
        ui = self.ui
        kind, first, second, inner = self._ctor_arguments()
        name = ui.ctorName.text().strip()
        try:
            stored = self.service.create_function(
                name, ui.ctorDescription.text(), ui.ctorTags.text(),
                kind, first, second, inner)
        except UserError as exc:
            self._warn(str(exc))
            return
        for field in (ui.ctorName, ui.ctorDescription, ui.ctorTags):
            field.clear()
        self._refresh_function_views()
        self._status(f"Функция «{stored.name}» сохранена в библиотеку")

    # ---------------------------------------------------------------- вычисление

    def _current_compute_function(self):
        function_id = self.ui.computeFunction.currentData()
        if function_id is None:
            return None
        return self.service.get_function(function_id)

    def refresh_compute_combo(self, *_args) -> None:
        combo = self.ui.computeFunction
        current = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        for stored in self.service.functions():
            combo.addItem(stored.name, stored.id)
        index = combo.findData(current) if current is not None else 0
        combo.setCurrentIndex(max(index, 0))
        combo.blockSignals(False)
        self._on_compute_function_changed()

    def _on_compute_function_changed(self, *_args) -> None:
        ui = self.ui
        stored = self._current_compute_function()
        previous_model = ui.modelCombo.currentText()
        ui.modelCombo.clear()
        if stored is None:
            ui.arityLabel.setText("Арность: —")
            return
        arity = stored.build().arity
        ui.arityLabel.setText(f"Арность: {arity}")
        ui.argsEdit.setPlaceholderText(
            "аргументы не нужны" if arity == 0 else f"введите чисел: {arity}, через пробел")
        ui.modelCombo.addItems(self.service.models_for(stored))
        ui.modelCombo.setCurrentIndex(max(ui.modelCombo.findText(previous_model), 0))

    def _read_request(self):
        stored = self._current_compute_function()
        if stored is None:
            self._warn("Сначала выберите функцию")
            return None
        arity = stored.build().arity
        try:
            args = self.service.parse_args(self.ui.argsEdit.text(), arity)
        except UserError as exc:
            self._warn(str(exc))
            return None
        return stored, args

    def run_selected(self) -> None:
        request = self._read_request()
        if request is None:
            return
        stored, args = request
        model = self.ui.modelCombo.currentText()
        try:
            outcome = self.service.run(stored, model, args)
        except UserError as exc:
            self._warn(str(exc))
            return
        self._show_outcome(outcome)
        logger.info("Вычисление: %s(%s) = %d [%s]", stored.name, format_args(args),
                    outcome.result, model)

    def _show_outcome(self, outcome: RunOutcome) -> None:
        ui = self.ui
        ui.resultLabel.setText(
            f"{outcome.function}({format_args(outcome.args)}) = {outcome.result}"
            f"   ·   {outcome.model}, шагов: {outcome.steps}, "
            f"{format_seconds(outcome.seconds)}")
        ui.compareTable.setRowCount(1)
        self._fill_row(ui.compareTable, 0, [
            outcome.model, str(outcome.result), str(outcome.steps),
            format_seconds(outcome.seconds)])
        self._set_frames(outcome.frames)
        self._animate_result()

    def compare_models(self) -> None:
        request = self._read_request()
        if request is None:
            return
        stored, args = request
        try:
            runs = self.service.compare(stored, args)
        except UserError as exc:
            self._warn(str(exc))
            return
        ui = self.ui
        ui.compareTable.setRowCount(len(runs))
        for row, run in enumerate(runs):
            self._fill_row(ui.compareTable, row, [
                run.model, str(run.result), str(run.steps),
                format_seconds(run.seconds)])
        results = {run.result for run in runs}
        verdict = (f"все модели дали результат {runs[0].result}" if len(results) == 1
                   else "результаты моделей различаются!")
        ui.resultLabel.setText(f"{stored.name}({format_args(args)}): {verdict}")
        self._set_frames([])
        ui.tapeLabel.setText("Для пошагового хода нажмите «Вычислить»")
        self._animate_result()
        logger.info("Сравнение моделей: %s(%s), %s", stored.name, format_args(args),
                    verdict)

    @staticmethod
    def _fill_row(table, row: int, values: list[str]) -> None:
        for column, value in enumerate(values):
            align = RIGHT if column > 0 else None
            table.setItem(row, column, _item(value, align))

    def _set_frames(self, frames: list[Frame]) -> None:
        ui = self.ui
        self._stop_play()
        self._frames = frames
        ui.traceList.blockSignals(True)
        ui.traceList.clear()
        for frame in frames:
            ui.traceList.addItem(frame.label)
        ui.traceList.blockSignals(False)
        ui.playButton.setEnabled(len(frames) > 1)
        if frames:
            ui.traceList.setCurrentRow(0)
        else:
            ui.tapeLabel.setText("")

    def _show_frame(self, row: int) -> None:
        if 0 <= row < len(self._frames):
            self.ui.tapeLabel.setText(frame_to_html(self._frames[row]))

    def _toggle_play(self) -> None:
        if self._timer.isActive():
            self._stop_play()
            return
        if not self._frames:
            return
        if self.ui.traceList.currentRow() >= len(self._frames) - 1:
            self.ui.traceList.setCurrentRow(0)
        self._timer.start()
        self.ui.playButton.setText("⏸ Пауза")

    def _play_next(self) -> None:
        row = self.ui.traceList.currentRow() + 1
        if row >= len(self._frames):
            self._stop_play()
            return
        self.ui.traceList.setCurrentRow(row)

    def _stop_play(self) -> None:
        self._timer.stop()
        self.ui.playButton.setText("▶ Воспроизвести")

    def _set_speed(self, value: int) -> None:
        self._timer.setInterval(int(1000 / max(value, 1)))

    # ---------------------------------------------------------- история и журнал

    def refresh_history(self, *_args) -> None:
        runs = self.service.history()
        table = self.ui.historyTable
        table.setRowCount(len(runs))
        for row, run in enumerate(runs):
            stamp = run.created_at.replace("T", " ").replace("+00:00", "")
            values = [stamp, run.function_name, run.model, format_args(run.args),
                      str(run.result), str(run.steps), format_seconds(run.seconds)]
            for column, value in enumerate(values):
                align = RIGHT if column >= 4 else None
                table.setItem(row, column, _item(value, align))

    def clear_history(self) -> None:
        if not self._confirm("Очистить всю историю вычислений?"):
            return
        count = self.service.clear_history()
        self.refresh_history()
        self._status(f"Удалено записей истории: {count}")

    def refresh_logs(self, *_args) -> None:
        text = self.ui.logLevelCombo.currentText()
        level = None if text == "Все" else text
        entries = self.service.logs(level=level)
        table = self.ui.logTable
        table.setRowCount(len(entries))
        for row, entry in enumerate(entries):
            stamp = entry.created_at.replace("T", " ").replace("+00:00", "")
            for column, value in enumerate([stamp, entry.level, entry.logger,
                                            entry.message]):
                table.setItem(row, column, _item(value))

    def clear_logs(self) -> None:
        if not self._confirm("Очистить журнал событий?"):
            return
        count = self.service.clear_logs()
        self.refresh_logs()
        self._status(f"Удалено записей журнала: {count}")
