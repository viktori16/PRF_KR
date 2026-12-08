"""Проверки интерфейса без запуска Qt: файл .ui, контроллер и стили."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

UI_DIR = Path(__file__).resolve().parent.parent / "src" / "prf" / "ui"
UI_FILE = UI_DIR / "main_window.ui"
CONTROLLER = UI_DIR / "main_window.py"
QSS_FILES = sorted((UI_DIR / "styles").glob("*.qss"))

NON_WIDGET_ATTRIBUTES = {"show", "statusBar"}


def ui_tree():
    return ET.parse(UI_FILE).getroot()


def all_names():
    root = ui_tree()
    return [el.get("name") for el in root.iter()
            if el.tag in ("widget", "layout", "action", "spacer")]


def widget_names():
    return {el.get("name") for el in ui_tree().iter() if el.tag in ("widget", "action")}


def test_ui_file_is_well_formed():
    root = ui_tree()
    assert root.tag == "ui"
    assert root.findtext("class") == "MainWindow"


def test_object_names_are_unique():
    names = all_names()
    duplicates = {n for n in names if names.count(n) > 1}
    assert not duplicates, duplicates


def test_menu_actions_are_defined():
    root = ui_tree()
    actions = {a.get("name") for a in root.iter("action")}
    used = {a.get("name") for a in root.iter("addaction")}
    assert used and used <= actions


def test_tabs_exist_in_order():
    root = ui_tree()
    tabs = next(w for w in root.iter("widget") if w.get("name") == "tabs")
    names = [w.get("name") for w in tabs.findall("widget")]
    assert names == ["libraryTab", "constructorTab", "computeTab", "historyTab", "logTab"]


def test_controller_uses_only_existing_widgets():
    source = CONTROLLER.read_text(encoding="utf-8")
    used = set(re.findall(r"\bui\.([A-Za-z_]\w*)", source))
    assert len(used) > 40
    missing = used - widget_names() - NON_WIDGET_ATTRIBUTES
    assert not missing, f"в контроллере есть имена, которых нет в .ui: {sorted(missing)}"


def test_controller_dispatches_to_real_tabs():
    source = CONTROLLER.read_text(encoding="utf-8")
    for tab in re.findall(r'"(\w+Tab)":', source):
        assert tab in widget_names()


def test_table_column_counts_match_controller():
    root = ui_tree()
    tables = {w.get("name"): len(w.findall("column"))
              for w in root.iter("widget") if w.get("class") == "QTableWidget"}
    assert tables == {"compareTable": 4, "historyTable": 7, "logTable": 4}


@pytest.mark.parametrize("path", QSS_FILES, ids=lambda p: p.name)
def test_qss_is_balanced_and_targets_exist(path):
    text = path.read_text(encoding="utf-8")
    assert text.count("{") == text.count("}") > 20
    selectors = set(re.findall(r"(?<=[A-Za-z])#([A-Za-z_]\w*)", text))
    assert selectors and selectors <= widget_names(), selectors - widget_names()


def test_both_themes_exist_and_define_same_selectors():
    assert [p.name for p in QSS_FILES] == ["dark.qss", "light.qss"]
    pattern = re.compile(r"^([^\n{}]+)\{", re.M)
    light, dark = (set(s.strip() for s in pattern.findall(p.read_text(encoding="utf-8")))
                   for p in (QSS_FILES[1], QSS_FILES[0]))
    assert light == dark


UI_CHILDREN = {"class", "widget", "resources", "connections", "customwidgets",
               "tabstops", "includes"}
WIDGET_CHILDREN = {"property", "attribute", "layout", "widget", "action",
                   "actiongroup", "addaction", "item", "column", "row", "zorder"}
LAYOUT_CHILDREN = {"property", "attribute", "item"}
LAYOUT_ATTRIBUTES = {"class", "name", "stretch", "rowstretch", "columnstretch",
                     "rowminimumheight", "columnminimumwidth"}
ITEM_ATTRIBUTES = {"row", "column", "rowspan", "colspan", "alignment"}
ITEM_CONTENT = {"widget", "layout", "spacer"}
VALUE_TAGS = {"bool", "string", "number", "enum", "set", "rect", "size", "double",
              "color", "font", "pointsize", "cstring", "stringlist", "url"}


def validate(root):
    """Проверка структуры .ui по правилам Qt Designer (то, что проверяет uic)."""
    errors = []
    parents = {child: parent for parent in root.iter() for child in parent}
    if {c.tag for c in root} - UI_CHILDREN:
        errors.append(f"в ui недопустимы элементы: {sorted({c.tag for c in root} - UI_CHILDREN)}")
    for el in root.iter():
        name = el.get("name", el.tag)
        if el.tag == "widget":
            bad = {c.tag for c in el} - WIDGET_CHILDREN
            if bad:
                errors.append(f"widget {name}: недопустимые элементы {sorted(bad)}")
        elif el.tag == "layout":
            bad = {c.tag for c in el} - LAYOUT_CHILDREN
            if bad:
                errors.append(f"layout {name}: недопустимые элементы {sorted(bad)}")
            bad_attrs = set(el.attrib) - LAYOUT_ATTRIBUTES
            if bad_attrs:
                errors.append(f"layout {name}: недопустимые атрибуты {sorted(bad_attrs)}")
            stretch = el.get("stretch")
            if stretch and len(stretch.split(",")) != len(el.findall("item")):
                errors.append(f"layout {name}: число значений stretch не равно числу элементов")
        elif el.tag == "item" and parents.get(el) is not None and parents[el].tag == "layout":
            if {c.tag for c in el} - ITEM_CONTENT or len(el) != 1:
                errors.append(f"item в layout {parents[el].get('name')}: нужен ровно один widget, layout или spacer")
            if set(el.attrib) - ITEM_ATTRIBUTES:
                errors.append(f"item в layout {parents[el].get('name')}: недопустимые атрибуты")
        elif el.tag == "property":
            if len(el) != 1 or el[0].tag not in VALUE_TAGS:
                errors.append(f"property {name}: нужно ровно одно значение")
        elif el.tag == "action":
            owner = parents.get(el)
            if owner is None or owner.tag != "widget" or owner.get("class") != "QMainWindow":
                errors.append(f"action {name}: должен лежать внутри QMainWindow")
        elif el.tag == "spacer":
            if {c.tag for c in el} - {"property"}:
                errors.append(f"spacer {name}: недопустимые элементы")
    return errors


def test_ui_structure_follows_qt_designer_format():
    assert validate(ui_tree()) == []


def test_validator_catches_known_mistakes():
    root = ui_tree()
    layout = next(el for el in root.iter("layout") if el.get("stretch"))
    layout.append(ET.Element("layoutstretch"))
    assert any("layoutstretch" in e for e in validate(root))

    root = ui_tree()
    window = next(el for el in root.iter("widget") if el.get("class") == "QMainWindow")
    action = window.find("action")
    window.remove(action)
    root.append(action)
    errors = validate(root)
    assert any("action" in e for e in errors)
