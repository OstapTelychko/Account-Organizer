from functools import partial
from html import escape
from typing import NamedTuple

from PySide6.QtCore import QRegularExpression, QRegularExpressionMatchIterator, Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from AppObjects.category import Category
from DesktopQtToolkit.create_button import create_button
from DesktopQtToolkit.create_wrapper_widget import create_wrapper_widget
from DesktopQtToolkit.default_drop_shadow_effect import DefaultDropShadowEffect
from DesktopQtToolkit.list_widget import CustomListWidget
from GUI.gui_constants import ALIGN_H_CENTER, ALIGNMENT, ALIGN_V_CENTER
from languages import LanguageStructure
from project_configuration import CategoryType


class SelectedCategories(NamedTuple):
    """Selected categories grouped by type."""

    incomes: list[Category]
    expenses: list[Category]
    investments: list[Category]


class CategoriesSelectionByType(QWidget):
    """Select categories by type using a compact tabbed category picker."""

    class CategoryItem(QWidget):
        """Display a category and its add/remove selection actions."""

        def __init__(
            self,
            category: Category,
            category_type_translate: str,
            remove_category_label: str,
            add_category_label: str,
        ) -> None:
            """Build the category's display label and translated selection buttons."""

            super().__init__()

            self.category = category
            self.category_type_translate = category_type_translate
            self.category_name: QLabel = QLabel()
            self.category_name.setProperty("class", "light-text")
            self.category_name.setTextFormat(Qt.TextFormat.PlainText)
            self.category_name.setAlignment(ALIGNMENT.AlignCenter)
            self.category_name.setWordWrap(True)
            self.category_name.setMinimumWidth(200)

            # Give QLabel break points inside oversized words without splitting graphemes.
            metrics: QFontMetrics = self.category_name.fontMetrics()
            words: list[str] = category.name.split(" ")
            for index, word in enumerate(words):
                if metrics.horizontalAdvance(word) <= self.category_name.minimumWidth():
                    continue
                matches: QRegularExpressionMatchIterator = (
                    QRegularExpression(r"\X").globalMatch(word)
                )
                graphemes: list[str] = []
                while matches.hasNext():
                    graphemes.append(matches.next().captured())
                words[index] = "\u200b".join(graphemes)
            self.category_name.setText(" ".join(words))

            self.remove_category_button = create_button(remove_category_label, (100, 40))
            self.add_category_button = create_button(add_category_label, (100, 40))

            self.category_layout = QHBoxLayout()
            self.category_layout.addWidget(self.category_name, stretch=1)
            self.category_layout.addWidget(self.add_category_button, alignment=ALIGNMENT.AlignRight)
            self.category_layout.addWidget(self.remove_category_button, alignment=ALIGNMENT.AlignRight)

            self.category_wrapper = create_wrapper_widget(self.category_layout, "category_list_item")

    def __init__(self) -> None:
        super().__init__()

        self.selected_categories_data: dict[int, tuple[Category, str]] = {}
        self.categories: dict[int, CategoriesSelectionByType.CategoryItem] = {}

        self.selected_categories_list = CustomListWidget()
        self.selected_categories_list.setMinimumWidth(400)
        self.selected_categories_list.setMinimumHeight(120)
        self.selected_categories_list.setMaximumHeight(150)

        self.category_tabs = QTabWidget()

        self.category_list_layouts: dict[str, QVBoxLayout] = {}
        self.add_all_buttons: dict[str, QPushButton] = {}
        self.remove_all_buttons: dict[str, QPushButton] = {}

        category_types = (
            (CategoryType.Income, "Income"),
            (CategoryType.Expense, "Expenses"),
            (CategoryType.Investment, "Investments"),
        )
        for category_type, translated_type in category_types:
            add_all_button = create_button("Add all", (150, 40))
            remove_all_button = create_button("Remove all", (150, 40))
            buttons_layout = QHBoxLayout()
            buttons_layout.addWidget(add_all_button, alignment=ALIGN_H_CENTER)
            buttons_layout.addWidget(remove_all_button, alignment=ALIGN_H_CENTER)

            category_list_layout = QVBoxLayout()
            category_list_layout.setSpacing(15)
            category_list_layout.setContentsMargins(10, 10, 20, 10)

            category_list_window = QWidget()
            category_list_window.setLayout(category_list_layout)
            category_list_window.setProperty("class", "wrapper")

            category_list_scroll = QScrollArea()
            category_list_scroll.setWidget(category_list_window)
            category_list_scroll.setWidgetResizable(True)
            category_list_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            # Leave room for three full rows; Qt sizes the tabs and bulk controls separately.
            category_list_scroll.setMinimumSize(500, 225)
            category_list_scroll.setStyleSheet("QScrollArea{border:none;}")
            category_list_scroll.setProperty("class", "wrapper")
            category_list_scroll.setGraphicsEffect(DefaultDropShadowEffect(category_list_scroll))

            page_layout = QVBoxLayout()
            page_layout.addLayout(buttons_layout)
            page_layout.addWidget(category_list_scroll)
            category_page = QWidget()
            category_page.setLayout(page_layout)
            self.category_tabs.addTab(category_page, translated_type)
            self.category_list_layouts[category_type] = category_list_layout
            self.add_all_buttons[category_type] = add_all_button
            self.remove_all_buttons[category_type] = remove_all_button

            add_all_button.clicked.connect(
                partial(self.add_all_categories_to_statistics_list, category_type)
            )
            remove_all_button.clicked.connect(
                partial(self.remove_all_categories_from_statistics_list, category_type)
            )

        self.main_layout = QVBoxLayout()
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.addWidget(
            self.selected_categories_list, alignment=ALIGN_H_CENTER | ALIGN_V_CENTER
        )
        self.main_layout.addWidget(self.category_tabs)
        self.setLayout(self.main_layout)

    def update_selected_categories(
        self,
        selected_categories: dict[int, tuple[Category, str]],
    ) -> None:
        """Refresh the visible summary and the selection controls."""

        self.selected_categories_list.clear()
        for iteration, (category, category_type) in enumerate(selected_categories.values(), start=1):
            self.selected_categories_list.addItem(
                f"{iteration}. {escape(category.name)} ({category_type})"
            )

        for category_id, category_item in self.categories.items():
            is_selected = category_id in selected_categories
            category_item.remove_category_button.setDisabled(not is_selected)
            category_item.add_category_button.setDisabled(is_selected)

        for category_type, add_button in self.add_all_buttons.items():
            category_items = (
                item for item in self.categories.values()
                if item.category.type == category_type
            )
            items = list(category_items)
            all_selected = bool(items) and all(
                item.category.id in selected_categories for item in items
            )
            add_button.setDisabled(not items or all_selected)
            self.remove_all_buttons[category_type].setDisabled(
                not any(item.category.id in selected_categories for item in items)
            )

    def add_category_to_statistics_list(self, category: Category) -> None:
        """Add one category to the selected categories."""

        category_type_translate = self.categories[category.id].category_type_translate
        self.selected_categories_data[category.id] = (category, category_type_translate)
        self.update_selected_categories(self.selected_categories_data)

    def add_all_categories_to_statistics_list(self, categories_type: str) -> None:
        """Add every category belonging to the specified type."""

        for category_item in self.categories.values():
            if category_item.category.type == categories_type:
                self.selected_categories_data[category_item.category.id] = (
                    category_item.category,
                    category_item.category_type_translate,
                )
        self.update_selected_categories(self.selected_categories_data)

    def remove_category_from_statistics_list(self, category: Category) -> None:
        """Remove one category from the selected categories."""

        self.selected_categories_data.pop(category.id, None)
        self.update_selected_categories(self.selected_categories_data)

    def remove_all_categories_from_statistics_list(self, categories_type: str) -> None:
        """Remove all selected categories belonging to the specified type."""

        remaining_categories = {
            category_id: category_data
            for category_id, category_data in self.selected_categories_data.items()
            if category_data[0].type != categories_type
        }
        self.selected_categories_data.clear()
        self.selected_categories_data.update(remaining_categories)
        self.update_selected_categories(self.selected_categories_data)

    def clear_categories_selection(self) -> None:
        """Remove all category rows and clear the current selection."""

        for category_list_layout in self.category_list_layouts.values():
            while category_list_layout.count():
                layout_item = category_list_layout.takeAt(0)
                category_widget = layout_item.widget()
                if category_widget is not None:
                    category_widget.setParent(None)
                    category_widget.deleteLater()

        self.categories.clear()
        self.selected_categories_data.clear()
        self.update_selected_categories(self.selected_categories_data)

    def add_categories_to_selection(
        self,
        categories: list[Category],
        *,
        select_all: bool = False,
    ) -> None:
        """Populate the picker and optionally select all supplied categories."""

        self.clear_categories_selection()
        translated_types = {
            CategoryType.Income: LanguageStructure.MainWindow.get_translation(1),
            CategoryType.Expense: LanguageStructure.MainWindow.get_translation(2),
            CategoryType.Investment: LanguageStructure.Investments.get_translation(0),
        }
        for category in categories:
            category_type_translate = translated_types.get(category.type)
            if category_type_translate is None:
                continue

            category_item = self.CategoryItem(
                category,
                category_type_translate,
                LanguageStructure.GeneralManagement.get_translation(0),
                LanguageStructure.GeneralManagement.get_translation(1),
            )
            self.categories[category.id] = category_item
            self.category_list_layouts[category.type].addWidget(
                category_item.category_wrapper,
                alignment=ALIGN_V_CENTER,
            )
            category_item.add_category_button.clicked.connect(
                partial(self.add_category_to_statistics_list, category)
            )
            category_item.remove_category_button.clicked.connect(
                partial(self.remove_category_from_statistics_list, category)
            )

        if select_all:
            for category_id, category_item in self.categories.items():
                self.selected_categories_data[category_id] = (
                    category_item.category,
                    category_item.category_type_translate,
                )
        self.update_selected_categories(self.selected_categories_data)

    def set_translation_to_add_and_remove_all_categories_buttons(
        self,
        add_text: str,
        remove_text: str,
    ) -> None:
        """Set the translated labels for every tab's bulk-selection buttons."""

        for add_button in self.add_all_buttons.values():
            add_button.setText(add_text)
        for remove_button in self.remove_all_buttons.values():
            remove_button.setText(remove_text)

    def set_category_type_translations(
        self,
        income_text: str,
        expense_text: str,
        investment_text: str,
    ) -> None:
        """Translate the tabs and selected-category summaries."""

        translated_types = {
            CategoryType.Income: income_text,
            CategoryType.Expense: expense_text,
            CategoryType.Investment: investment_text,
        }
        for index, category_type in enumerate(translated_types):
            self.category_tabs.setTabText(index, translated_types[category_type])
        for category_item in self.categories.values():
            category_item.category_type_translate = translated_types[category_item.category.type]
            if category_item.category.id in self.selected_categories_data:
                self.selected_categories_data[category_item.category.id] = (
                    category_item.category,
                    category_item.category_type_translate,
                )
        self.update_selected_categories(self.selected_categories_data)

    def get_selected_categories(self) -> SelectedCategories:
        """Return the selected categories grouped by type."""

        selected_categories = list(self.selected_categories_data.values())
        return SelectedCategories(
            incomes=[
                category for category, _ in selected_categories
                if category.type == CategoryType.Income
            ],
            expenses=[
                category for category, _ in selected_categories
                if category.type == CategoryType.Expense
            ],
            investments=[
                category for category, _ in selected_categories
                if category.type == CategoryType.Investment
            ],
        )
