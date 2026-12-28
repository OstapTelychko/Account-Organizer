from __future__ import annotations
from typing import TYPE_CHECKING
from datetime import date
from PySide6.QtCore import QTimer

from tests.tests_toolkit import DBTestCase, OutOfScopeTestCase, qsleep

from languages import LanguageStructure
from backend.models import Category
from DesktopQtToolkit.default_label import WrappingLabel
from GUI.category import load_category
from GUI.gui_constants import app
from AppManagement.category import show_change_category_position
from AppManagement.shortcuts.shortcuts_actions import move_category_focus
from project_configuration import CategoryType

from AppObjects.app_core import AppCore
from AppObjects.windows_registry import WindowsRegistry
from AppObjects.logger import get_logger

if TYPE_CHECKING:
    from typing import Callable
    from PySide6.QtWidgets import QScrollArea
    from AppObjects.category import Category as GUICategory
    from DesktopQtToolkit.message_window import MessageWindow
    from GUI.windows.category import ChangeCategoryPositionWindow


logger = get_logger(__name__)

class TestCategory(DBTestCase, OutOfScopeTestCase):
    """Test category management in the application."""


    def open_category_settings(self, category:GUICategory, func:Callable[[], None]) -> None:
        """Open category settings window."""

        QTimer.singleShot(100, self.catch_failure(func))
        self.click_on_widget(category.settings)


    def test_1_category_creation(self) -> None:
        """Test adding category to the application."""

        app_core = AppCore.instance()
        def _add_category(name:str) -> None:
            """Set category name and click add button."""
            
            WindowsRegistry.AddCategoryWindow.category_name.setText(name)
            self.click_on_widget(WindowsRegistry.AddCategoryWindow.button)

        QTimer.singleShot(100, self.catch_failure(lambda: _add_category("Test incomes creation category")))
        self.click_on_widget(WindowsRegistry.MainWindow.add_incomes_category)
        self.assertTrue(
            app_core.db.category_query.category_exists("Test incomes creation category", CategoryType.Income),
            "Incomes category hasn't been created"
        )

        QTimer.singleShot(100, self.catch_failure(lambda: _add_category("Test expenses creation category")))
        WindowsRegistry.MainWindow.Incomes_and_expenses.setCurrentIndex(1)
        self.click_on_widget(WindowsRegistry.MainWindow.add_expenses_category)
        self.assertTrue(
            app_core.db.category_query.category_exists("Test expenses creation category", CategoryType.Expense),
            "Expenses category hasn't been created"
        )
        
        qsleep(500)
    

    def test_2_category_deletion(self) -> None:
        """Test deleting category from the application."""

        app_core = AppCore.instance()
        income_category_name = self.income_category.name
        expenses_category_name = self.expenses_category.name

        for category in app_core.categories.copy().values():
            self.select_correct_tab(category)

            def _delete_category() -> None:
                """Click delete button and confirm deletion."""

                QTimer.singleShot(
                    100,
                    lambda:self.click_on_widget(WindowsRegistry.Messages.delete_category_confirmation.ok_button)
                )
                self.click_on_widget(WindowsRegistry.CategorySettingsWindow.delete_category)

            QTimer.singleShot(100, self.catch_failure(_delete_category))
            self.click_on_widget(category.settings)

        self.assertFalse(
            app_core.db.category_query.category_exists(income_category_name, CategoryType.Income),
            "Income category hasn't been deleted"
        )
        self.assertFalse(
            app_core.db.category_query.category_exists(expenses_category_name, CategoryType.Expense),
            "Expense category hasn't been deleted"
        )

        qsleep(500)
    

    def test_3_category_rename(self) -> None:
        """Test renaming category in the application."""

        app_core = AppCore.instance()
        income_category_name = self.income_category.name
        expenses_category_name = self.expenses_category.name

        for category in app_core.categories.copy().values():
            self.select_correct_tab(category)

            def _open_settings() -> None:
                """Click button that show rename category window."""

                def _rename_category() -> None:
                    """Set new category name and click rename button."""

                    WindowsRegistry.RenameCategoryWindow.new_category_name.setText(f"{category.name} rename test")
                    self.click_on_widget(WindowsRegistry.RenameCategoryWindow.button)

                QTimer.singleShot(100, self.catch_failure(_rename_category))
                self.click_on_widget(WindowsRegistry.CategorySettingsWindow.rename_category)

            QTimer.singleShot(100, self.catch_failure(_open_settings))
            self.click_on_widget(category.settings)

        with app_core.db.session_factory() as session:
            with session.begin():
                income_category_exists = bool(session.query(Category).filter_by(name=income_category_name+" rename test").first())
                expense_category_exists = bool(session.query(Category).filter_by(name=expenses_category_name+" rename test").first())
                
        self.assertTrue(income_category_exists, "Income category hasn't been renamed")
        self.assertTrue(expense_category_exists, "Expense category hasn't been renamed")

        qsleep(500)
    

    def test_4_category_position_change(self) -> None:
        """Test changing category position in the application."""

        app_core = AppCore.instance()
        app_core.db.category_query.create_category("Second "+self.income_category.name, CategoryType.Income, 1)
        app_core.db.category_query.create_category("Second "+self.expenses_category.name, CategoryType.Expense, 1)

        for category in app_core.categories.copy().values():
            self.select_correct_tab(category)

            def _open_settings() -> None:
                """Click button that show change category position window."""

                def _change_position() -> None:
                    """Set new category position and click change button."""

                    WindowsRegistry.ChangeCategoryPositionWindow.new_position.setText("1")
                    self.click_on_widget(WindowsRegistry.ChangeCategoryPositionWindow.enter_new_position)

                QTimer.singleShot(100, self.catch_failure(_change_position))
                self.click_on_widget(WindowsRegistry.CategorySettingsWindow.change_category_position)

            QTimer.singleShot(100, self.catch_failure(_open_settings))
            self.click_on_widget(category.settings)
        
        income_category = app_core.db.category_query.get_category(self.income_category.name, CategoryType.Income)
        second_income_category = app_core.db.category_query.get_category("Second "+self.income_category.name, CategoryType.Income)
        expenses_category = app_core.db.category_query.get_category(self.expenses_category.name, CategoryType.Expense)
        second_expenses_category = app_core.db.category_query.get_category("Second "+self.expenses_category.name, CategoryType.Expense)

        if income_category is None or second_income_category is None or expenses_category is None or second_expenses_category is None:
            logger.error("Just created categories not found in the database")
            raise ValueError("Just created categories not found in the database")

        self.assertEqual(income_category.position, 1, "Income category hasn't changed position to 1")
        self.assertEqual(second_income_category.position, 0, "Income category hasn't changed position to 0")
        self.assertEqual(expenses_category.position, 1, "Expenses category hasn't changed position to 1")
        self.assertEqual(second_expenses_category.position, 0, "Expenses category hasn't changed position to 1")

        qsleep(500)
    

    def test_long_name_in_position_window(self) -> None:
        """Wrap a long category in the list, then move it by its raw name."""

        core: AppCore = AppCore.instance()
        self.select_correct_tab(core.categories[self.income_category.id])
        name: str = "<b>" + "W" * 43 + "</b>"
        core.db.category_query.create_category(name, CategoryType.Income, 1)
        category: Category = core.db.category_query.get_category(
            name, CategoryType.Income
        )
        core.categories[category.id] = load_category(
            category, core.db, core.current_year, core.current_month
        )
        window: ChangeCategoryPositionWindow = (
            WindowsRegistry.ChangeCategoryPositionWindow
        )

        def check_list() -> None:
            """Check the visible name in the list of other categories."""

            try:
                labels: list[WrappingLabel] = (
                    window.categories_list_window.findChildren(WrappingLabel)
                )
                self.assertEqual(len(labels), 1)
                self.assert_wrapped_name(labels[0], name)
                scroll: QScrollArea = window.categories_list_scroll
                self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
            finally:
                window.done(1)

        QTimer.singleShot(100, self.catch_failure(check_list))
        show_change_category_position(self.income_category.name)

        def move_category() -> None:
            """Check the updated preview and title before saving."""

            try:
                for label in (
                    window.preview_category_name, window.sub_window_title
                ):
                    self.assertEqual(label.text(), name)
                    self.assertGreaterEqual(
                        label.height(), label.heightForWidth(label.width())
                    )
                window.new_position.setText("0")
                self.click_on_widget(window.enter_new_position)
            finally:
                if window.isVisible():
                    window.done(1)

        QTimer.singleShot(100, self.catch_failure(move_category))
        show_change_category_position(name)
        moved: Category = core.db.category_query.get_category_by_id(
            category.id
        )
        self.assertEqual(moved.position, 0)
        self.assertEqual(moved.name, name)
        self.assertEqual(core.categories[category.id].name_label.text(), name)


    def test_5_copy_month_transactions(self) -> None:
        """Test copying monthly transactions to the clipboard."""

        def check_single_category() -> None:
            """Check copying monthly transactions for single category."""

            def _copy_transactions() -> None:
                """Click copy transactions button and check if transactions are copied to the clipboard."""

                def _check_copied_transactions() -> None:
                    """Check if transactions are copied to the clipboard."""

                    if category.type == CategoryType.Income:
                        transaction_type = "income"
                    else:
                        transaction_type = "expenses"

                    expected_transactions = f"\t{LanguageStructure.Transactions.get_translation(2)}\t{LanguageStructure.Transactions.get_translation(1)}\t{LanguageStructure.Transactions.get_translation(0)}\t\t{LanguageStructure.Months.get_translation(app_core.current_month)}\t{app_core.current_year}\n"
                    expected_transactions += f"0\t1000.0\t\t{date.today().day}\tTest {transaction_type} transaction\n"

                    self.assertEqual(
                        expected_transactions, app.clipboard().text(),
                        f"Monthly transaction hasn't been copied. Clipboard text {app.clipboard().text()}"
                    )
                    WindowsRegistry.CategorySettingsWindow.done(1)

                QTimer.singleShot(1000, self.catch_failure(_check_copied_transactions))
                self.click_on_widget(WindowsRegistry.CategorySettingsWindow.copy_transactions)

            QTimer.singleShot(500, self.catch_failure(_copy_transactions))
            self.click_on_widget(category.settings)

        app_core = AppCore.instance()
        income_categories, expense_categories = self.get_incomes_and_expenses_categories()

        WindowsRegistry.MainWindow.Incomes_and_expenses.setCurrentIndex(0)
        for category in income_categories:
            check_single_category()
            move_category_focus(1)
            qsleep(500)
        
        WindowsRegistry.MainWindow.Incomes_and_expenses.setCurrentIndex(1)
        for category in expense_categories:
            check_single_category()
            move_category_focus(1)
            qsleep(500)

        qsleep(1700)
    

    def test_6_save_category_anomalous_transactions_settings(self) -> None:
        """Test category anomalous transactions settings saving."""
        app_core = AppCore.instance()
        category = app_core.categories[self.income_category.id]
        self.select_correct_tab(category)
        
        # min value; max value; gui message; assertion error message
        params: list[tuple[int|None, int|None, MessageWindow|None, str]] = [
            (100, 1000, None, "Anomalous transaction values haven't been saved (min: 100, max: 10000)"),
            (1000, 100, WindowsRegistry.Messages.min_validation_value_bigger_than_max,
             "Message about min value bigger than max value hasn't been shown (min: 1000, max: 100)"
            ),
            (1000, 1000, WindowsRegistry.Messages.min_validation_value_bigger_than_max,
             "Message about min value bigger than max value hasn't been shown (min: 1000, max: 1000)"
            ),
            (100, None, None, "Anomalous transaction values haven't been saved (min: 100, max: empty)"),
            (None, 1000, None, "Anomalous transaction values haven't been saved (min: empty, max: 1000)"),
            (None, None, None, "Anomalous transaction values haven't been saved (min: empty, max: empty)")
        ]

        for min_value, max_value, expected_message, error_message in params:
            with self.subTest(
                min_value=min_value, max_value=max_value, expected_message=expected_message, error_message=error_message
                ):
                
                    def set_values() -> None:
                        """Set min and max anomalous transaction values."""

                        if not min_value:
                            WindowsRegistry.AnomalousTransactionValuesWindow.min_value.clear()
                        else:
                            WindowsRegistry.AnomalousTransactionValuesWindow.min_value.setText(str(min_value))
                        if not max_value:
                            WindowsRegistry.AnomalousTransactionValuesWindow.max_value.clear()
                        else:
                            WindowsRegistry.AnomalousTransactionValuesWindow.max_value.setText(str(max_value))

                        def check_message() -> None:
                            """Check if expected message is shown."""

                            if expected_message:
                                message_was_visible = expected_message.isVisible()
                                expected_message.ok_button.click()
                                self.assertTrue(message_was_visible, error_message)
                                WindowsRegistry.AnomalousTransactionValuesWindow.done(1)
                                WindowsRegistry.CategorySettingsWindow.done(1)
                            else:
                                category_from_db = app_core.db.category_query.get_category_by_id(category.id)

                                self.assertEqual(
                                    (min_value, max_value),
                                    (category_from_db.transaction_min_value, category_from_db.transaction_max_value),
                                    error_message
                                )
                                
                                self.assertTrue(
                                    WindowsRegistry.AnomalousTransactionValuesWindow.isHidden(),
                                    "Anomalous transaction values window hasn't been closed after saving valid values"
                                )
                        QTimer.singleShot(100, self.catch_failure(check_message))
                        self.click_on_widget(WindowsRegistry.AnomalousTransactionValuesWindow.save_button)

                    QTimer.singleShot(200, self.catch_failure(set_values))
                    self.open_category_settings(category, lambda: self.click_on_widget(WindowsRegistry.CategorySettingsWindow.transactions_anomalous_values))
                    qsleep(500)



