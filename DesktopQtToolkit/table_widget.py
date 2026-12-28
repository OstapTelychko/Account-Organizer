"""Table widgets, item delegates and sortable cells."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast, overload

from PySide6.QtCore import QRegularExpression, QSize, Qt
from PySide6.QtWidgets import (
    QApplication, QStyle, QStyledItemDelegate, QTableWidget, QTableWidgetItem,
)

from DesktopQtToolkit.Utils import get_table_widget_item

if TYPE_CHECKING:
    from typing import Protocol
    from PySide6.QtCore import (
        QModelIndex, QPersistentModelIndex, QRect,
        QRegularExpressionMatchIterator,
    )
    from PySide6.QtGui import QKeyEvent, QWheelEvent, QPixmap, QIcon
    from PySide6.QtWidgets import QStyleOptionViewItem, QWidget

    class _ItemFields(Protocol):
        """View-item fields missing from the PySide6 style option stubs."""

        rect: QRect
        text: str
        widget: QWidget | None


class WrappingItemDelegate(QStyledItemDelegate):
    """Let Qt wrap oversized words without modifying the table item."""

    _grapheme: QRegularExpression = QRegularExpression(r"\X")

    def initStyleOption(
        self,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        """Use the same display-only breaks for sizing and painting."""

        super().initStyleOption(option, index)
        cell: _ItemFields = cast("_ItemFields", option)
        width: int = cell.rect.width()
        if cell.widget is None or width <= 0:
            return

        style: QStyle = cell.widget.style()
        words: list[str] = cell.text.split(" ")
        for position, word in enumerate(words):
            # Measure with the same padding and font as the painted cell.
            cell.text = word
            hint: QSize = style.sizeFromContents(
                QStyle.ContentsType.CT_ItemViewItem,
                option,
                QSize(),
                cell.widget,
            )
            if hint.width() <= width:
                continue

            matches: QRegularExpressionMatchIterator = (
                self._grapheme.globalMatch(word)
            )
            graphemes: list[str] = []
            while matches.hasNext():
                graphemes.append(matches.next().captured())
            words[position] = "\u200b".join(graphemes)
        cell.text = " ".join(words)


# pyright: reportIncompatibleMethodOverride=false
class CustomTableWidget(QTableWidget):
    """
    This class is used to create a custom table widget
    that allows for copying multiple cells to the clipboard
    and prevents scrolling out of widget when the table widget runs out of rows.
    """

    @overload
    def __init__(self, parent:QWidget|None = ...) -> None: ...
    @overload
    def __init__(self, rows: int, columns: int, parent: QWidget|None = ...) -> None: ...
    def __init__(self, *args:Any, **kwargs:Any) -> None:
        super().__init__(*args, **kwargs)
    

    def keyPressEvent(self, event:QKeyEvent) -> None:
        "Allows copy multiple cell's text to the clipboard"

        super().keyPressEvent(event)
        if event.key() == Qt.Key.Key_C and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            copied_cells = self.selectedIndexes()

            copy_text = ''
            max_column = copied_cells[-1].column()
            for cell in copied_cells:
                copy_text = get_table_widget_item(self, cell.row(), cell.column()).text()
                if cell.column() == max_column:
                    copy_text += '\n'
                else:
                    copy_text += '\t'
                    
            QApplication.clipboard().setText(copy_text)
    

    def wheelEvent(self, event:QWheelEvent) -> None:
        "Prevents scrolling out of widget when TableWidget run out of rows and is nested into a ScrollArea"

        vertical_scrollbar = self.verticalScrollBar()
        if vertical_scrollbar.isVisible() and vertical_scrollbar.minimum() < vertical_scrollbar.maximum():
            super().wheelEvent(event)
            event.accept()
        else:
            event.ignore()
            


class CustomTableWidgetItem(QTableWidgetItem):
    """This class is used to create a custom table widget item that allows for sorting by string or float values.
    It overrides the less than operator to compare the values of the items.
    """

    @overload
    def __init__(self, icon:QIcon|QPixmap, text: str, type: int = ...) -> None: ...
    @overload
    def __init__(self, other:QTableWidgetItem) -> None: ...
    @overload
    def __init__(self, text: str, type: int = ...) -> None: ...
    @overload
    def __init__(self, type: int = ...) -> None: ...
    def __init__(self, *args:Any, **kwargs:Any) -> None:
        super().__init__(*args, **kwargs)
    

    def __lt__(self, other:object) -> bool:
        if not isinstance(other, QTableWidgetItem):
            raise TypeError(f"Cannot compare CustomTableWidgetItem with {type(other)}")
        
        try:
            return float(self.data(Qt.ItemDataRole.EditRole)) < float(other.data(Qt.ItemDataRole.EditRole))
        except ValueError:
            # If conversion to float fails, fallback to string comparison
            return self.text() < other.text()

            
