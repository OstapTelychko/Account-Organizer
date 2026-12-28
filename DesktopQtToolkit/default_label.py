"""Reusable labels for styled descriptions and plain user-entered text."""

from PySide6.QtCore import QMargins, QRect, QSize, Qt
from PySide6.QtGui import QPainter, QPaintEvent, QStaticText, QTextOption
from PySide6.QtWidgets import QLabel, QStyle

from GUI.gui_constants import BASIC_FONT


class DefaultLabel(QLabel):
    """A QLabel with default styling applied."""

    def __init__(self, text:str="", set_light_text: bool = False) -> None:
        super().__init__(text)
        self.setFont(BASIC_FONT)
        self.setWordWrap(True)

        if set_light_text:
            self.setProperty("class", "light-text")


class WrappingLabel(QLabel):
    """Show literal text, wrapping oversized words without modifying text()."""

    def __init__(self, text: str = "") -> None:
        """Display the initial text and later updates as wrapped plain text."""

        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setText(text)

    def minimumSizeHint(self) -> QSize:
        """Let layouts shrink the label below the width of its longest word."""

        hint: QSize = super().minimumSizeHint()
        hint.setWidth(self.minimumWidth())
        return hint

    def _wrapped_text(self, width: int) -> QStaticText | None:
        """Return a layout if the longest word exceeds the widget width."""

        if width >= super().minimumSizeHint().width():
            return None

        margins: QMargins = self.contentsMargins()
        options: QTextOption = QTextOption(self.alignment())
        options.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        # Plain QStaticText recognizes line separators, not newlines.
        text: QStaticText = QStaticText(self.text().replace("\n", "\u2028"))
        text.setTextFormat(Qt.TextFormat.PlainText)
        text.setTextOption(options)
        text.setTextWidth(max(1, width - margins.left() - margins.right()))
        text.prepare(font=self.font())
        return text

    def heightForWidth(self, width: int) -> int:
        """Return the pixel height needed for all lines at this width."""

        text: QStaticText | None = self._wrapped_text(width)
        if text is None:
            return super().heightForWidth(width)
        margins: QMargins = self.contentsMargins()
        return text.size().toSize().height() + margins.top() + margins.bottom()

    def paintEvent(self, event: QPaintEvent) -> None:
        """Paint oversized words using the layout used to measure them."""

        text: QStaticText | None = self._wrapped_text(self.width())
        if text is None:
            super().paintEvent(event)
            return

        bounds: QRect = QStyle.alignedRect(
            self.layoutDirection(),
            self.alignment(),
            text.size().toSize(),
            self.contentsRect(),
        )
        with QPainter(self) as painter:
            self.drawFrame(painter)
            painter.setPen(self.palette().color(self.foregroundRole()))
            painter.drawStaticText(bounds.topLeft(), text)
