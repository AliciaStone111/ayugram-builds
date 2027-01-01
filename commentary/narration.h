#pragma once

#include "ui/integration.h"
#include "ui/widgets/fields/input_field.h"
#include <QtCore/QRegularExpression>
#include <QtGui/QSyntaxHighlighter>
#include <QtGui/QTextBlock>
#include <QtGui/QTextCursor>
#include <QtGui/QTextDocument>
#include <QtWidgets/QColorDialog>
#include <QtWidgets/QInputDialog>
#include <QtWidgets/QMenu>
#include <QtWidgets/QTextEdit>
#include <algorithm>
#include <vector>

namespace OfflineNarration {

// Layout-only decoration. The editor keeps its original tag handling,
// geometry, theme, placeholder, undo stack and IME behavior.
class Styles final : public QSyntaxHighlighter {
public:
    explicit Styles(Ui::InputField *field)
    : QSyntaxHighlighter(field->rawTextEdit()->document())
    , _edit(field->rawTextEdit().get()) {
        field->addContextMenuHook([this](Ui::InputField::ContextMenuRequest request) {
            extend(request.menu.get());
        });
    }

    void reset() {
        _ranges.clear();
        _base = QTextCharFormat();
        rehighlight();
    }

private:
    struct Range {
        QTextCursor cursor;
        QTextCharFormat style;
    };

    void decorate(QTextCursor cursor, const QTextCharFormat &style) {
        if (!cursor.hasSelection()) {
            _base.merge(style);
            for (auto &range : _ranges) range.style.merge(style);
        } else {
            const auto start = cursor.selectionStart();
            const auto end = cursor.selectionEnd();
            cursor.setPosition(start);
            cursor.setPosition(end, QTextCursor::KeepAnchor);
            cursor.setKeepPositionOnInsert(true);
            _ranges.erase(std::remove_if(_ranges.begin(), _ranges.end(),
                [](const Range &r) { return !r.cursor.hasSelection(); }), _ranges.end());
            _ranges.push_back({cursor, style});
        }
        rehighlight();
    }

    void extend(QMenu *root) {
        const auto title = Ui::Integration::Instance().phraseFormattingTitle();
        QMenu *menu = nullptr;
        for (auto action : root->actions()) {
            if (action->menu() && action->text() == title) {
                menu = action->menu();
                action->setEnabled(true);
                break;
            }
        }
        if (!menu) menu = root->addMenu(title);
        if (!menu->isEmpty()) menu->addSeparator();
        const auto selected = _edit->textCursor();
        const auto generation = _generation;
        auto size = menu->addAction(QStringLiteral("字号…"));
        connect(size, &QAction::triggered, this, [=] {
            auto box = new QInputDialog(_edit);
            box->setAttribute(Qt::WA_DeleteOnClose);
            box->setWindowTitle(QStringLiteral("字号"));
            box->setLabelText(QStringLiteral("字号（像素）"));
            box->setInputMode(QInputDialog::IntInput);
            box->setIntRange(12, 64);
            box->setIntValue(_pixels ? _pixels : _edit->fontMetrics().height());
            connect(box, &QInputDialog::intValueSelected, this, [=](int value) {
                if (generation != _generation) return;
                _pixels = value;
                QTextCharFormat style;
                style.setProperty(QTextFormat::FontPixelSize, value);
                decorate(selected, style);
            });
            box->setWindowModality(Qt::WindowModal);
            box->show();
        });
        auto color = menu->addAction(QStringLiteral("文字颜色…"));
        connect(color, &QAction::triggered, this, [=] {
            auto box = new QColorDialog(_ink.isValid() ? _ink
                : _edit->palette().color(QPalette::Text), _edit);
            box->setAttribute(Qt::WA_DeleteOnClose);
            connect(box, &QColorDialog::colorSelected, this, [=](QColor value) {
                if (generation != _generation || !value.isValid()) return;
                _ink = value;
                QTextCharFormat style;
                style.setForeground(value);
                decorate(selected, style);
            });
            box->setWindowModality(Qt::WindowModal);
            box->show();
        });
        menu->addSeparator();
        const auto links = menu->addAction((_links ? QStringLiteral("✓ ") : QString())
            + QStringLiteral("自动识别链接"));
        connect(links, &QAction::triggered, this, [this] {
            _links = !_links;
            rehighlight();
        });
        connect(menu->addAction(QStringLiteral("恢复默认样式")), &QAction::triggered,
            this, [this] { _pixels = 0; _ink = QColor(); reset(); });
    }

    void highlightBlock(const QString &line) override {
        const auto length = int(line.size());
        const auto offset = currentBlock().position();
        if (!_base.isEmpty()) setFormat(0, length, _base);
        for (const auto &range : _ranges) {
            const auto first = qMax(0, range.cursor.selectionStart() - offset);
            const auto end = qMin(length, range.cursor.selectionEnd() - offset);
            for (auto i = first; i < end; ++i) {
                auto style = format(i);
                style.merge(range.style);
                setFormat(i, 1, style);
            }
        }
        if (!_links) return;
        static const QRegularExpression url(QStringLiteral(
            R"rx((?i)(?:https?://|www\.|t\.me/)[^\s<>"，。！？；、（）]+)rx"));
        auto matches = url.globalMatch(line);
        while (matches.hasNext()) {
            const auto match = matches.next();
            for (auto i = int(match.capturedStart()); i < match.capturedEnd(); ++i) {
                auto style = format(i);
                style.setFontUnderline(true);
                style.setUnderlineColor(_edit->palette().color(QPalette::Link));
                setFormat(i, 1, style);
            }
        }
    }

public:
    void changeChat() {
        ++_generation;
        _ranges.clear();
        _edit->clear();
        _edit->document()->clearUndoRedoStacks();
    }

private:
    QTextEdit *_edit = nullptr;
    QTextCharFormat _base;
    std::vector<Range> _ranges;
    QColor _ink;
    int _pixels = 0;
    int _generation = 0;
    bool _links = true;
};

} // namespace OfflineNarration
