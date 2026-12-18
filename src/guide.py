"""The user guide, in a window of its own. The text is docs/guide.md and its pictures are in docs/guide/:
written once, for this window, for GitHub and for the web page. The window adds the list of chapters.

Each picture is made twice as wide as it is shown, so it is sharp on the Mac's screen."""
from PyQt6.QtCore import QEvent, Qt, QUrl
from PyQt6.QtGui import QFont, QImage, QPalette, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QListWidget, QTextBrowser, QWidget

from folders import GUIDE

PICTURE_WIDTH = 600   # as shown
MARGIN = 28


class GuideText(QTextBrowser):
    def loadResource(self, kind, url):
        if kind == QTextDocument.ResourceType.ImageResource.value:
            im = QImage(str(GUIDE.parent / url.path()))
            im.setDevicePixelRatio(max(im.width() / PICTURE_WIDTH, 1))
            return im
        return super().loadResource(kind, url)


class GuideWindow(QWidget):
    def __init__(self, parent):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("Blur Sharpen User Guide")
        self.chapters = QListWidget()
        self.chapters.setFixedWidth(190)
        self.chapters.setWordWrap(True)
        self.chapters.setSpacing(3)
        self.text = GuideText()
        self.text.setOpenExternalLinks(True)
        self.chapters.viewport().setBackgroundRole(QPalette.ColorRole.Window)   # grayer than the text's page
        for w in (self.chapters, self.text):
            w.setFrameShape(QFrame.Shape.NoFrame)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.chapters)
        lay.addWidget(self.text)
        self.setMinimumWidth(190 + PICTURE_WIDTH + 2 * MARGIN + 24)   # so no picture is cut off
        self.resize(self.minimumWidth(), 800)
        self.starts = []   # the block each chapter starts at
        self.fill()
        self.chapters.currentRowChanged.connect(self.show_current)
        self.show_current(0)
        self.chapters.itemClicked.connect(lambda _item: self.go_to(self.chapters.currentRow()))
        self.text.verticalScrollBar().valueChanged.connect(self.mark_chapter)

    def fill(self):
        """Read the guide and give it its look: sizes and space for headings, pictures and captions."""
        doc = self.text.document()
        doc.setDocumentMargin(MARGIN)
        self.text.setMarkdown(GUIDE.read_text(encoding="utf-8"))
        self.chapters.clear()
        self.starts = []
        size = self.font().pointSizeF()
        b = doc.begin()
        after_picture = False
        while b.isValid():
            level, f = b.blockFormat().headingLevel(), QTextBlockFormat()
            chars = QTextCharFormat()
            if level:
                chars.setFontPointSize(size * {1: 1.9, 2: 1.6}.get(level, 1.15))
                chars.setFontWeight(QFont.Weight.Bold)
                f.setTopMargin({1: 0, 2: 34}.get(level, 20))
                f.setBottomMargin(6)
                if level == 2:
                    self.chapters.addItem(b.text())
                    self.starts.append(b.blockNumber())
            elif b.textList():
                f.setBottomMargin(4)
            else:
                f.setBottomMargin(14 if after_picture else 9)
            if not level:
                f.setLineHeight(118, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
            after_picture = "￼" in b.text()   # how Qt marks a picture in the text
            if after_picture:
                f.setLineHeight(100, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
                f.setTopMargin(6)
                f.setBottomMargin(4)
            c = QTextCursor(b)
            c.mergeBlockFormat(f)
            if level:
                c.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
                c.mergeCharFormat(chars)
            b = b.next()
        self.text.moveCursor(QTextCursor.MoveOperation.Start)
        self.chapters.setCurrentRow(0)

    def top_of(self, i):
        doc = self.text.document()
        return int(doc.documentLayout().blockBoundingRect(doc.findBlockByNumber(self.starts[i])).top())

    def go_to(self, i):
        self.text.verticalScrollBar().setValue(self.top_of(i) - 12)
        self.chapters.setCurrentRow(i)   # also when the last chapter is too short to reach the top

    def show_current(self, row):
        """The current chapter in bold: the Mac's gray highlight alone is hard to see when it is dark."""
        for i in range(self.chapters.count()):
            f = self.chapters.font()
            f.setBold(i == row)
            self.chapters.item(i).setFont(f)

    def mark_chapter(self, y):
        """The list follows the text as it scrolls."""
        here = [i for i in range(len(self.starts)) if self.top_of(i) <= y + 60]
        self.chapters.setCurrentRow(here[-1] if here else 0)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.PaletteChange and self.starts:   # light to dark: the links' color is in the text
            y = self.text.verticalScrollBar().value()
            self.fill()
            self.text.verticalScrollBar().setValue(y)
