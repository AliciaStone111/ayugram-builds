#pragma once
#include <QtCore/QRegularExpression>
#include <QtGui/QSyntaxHighlighter>
#include <QtGui/QTextDocument>
#include <QtGui/QKeyEvent>
#include <QtWidgets/QColorDialog>
#include <QtWidgets/QHBoxLayout>
#include <QtWidgets/QToolButton>
#include <QtWidgets/QSpinBox>
#include <QtWidgets/QTextEdit>
#include <QtWidgets/QVBoxLayout>
#include <functional>
#include <utility>
#include <QtGui/QTextCursor>

namespace OfflineNarration {
class Links final : public QSyntaxHighlighter {
public:
    explicit Links(QTextDocument *doc) : QSyntaxHighlighter(doc) {}
    bool enabled = true;
    void highlightBlock(const QString &line) override {
        if (!enabled) return;
        static const QRegularExpression url(QStringLiteral(
            R"rx((?i)(?:https?://|www\.|t\.me/)[^\s<>"，。！？；、（）]+)rx"));
        auto matches = url.globalMatch(line);
        QTextCharFormat style;
        style.setFontUnderline(true);
        style.setUnderlineColor(QColor(84, 204, 255));
        while (matches.hasNext()) {
            const auto m = matches.next();
            setFormat(int(m.capturedStart()), int(m.capturedLength()), style);
        }
    }
};

class Panel final : public QWidget {
public:
    explicit Panel(QWidget *parent, std::function<void()> changed)
    : QWidget(parent), relayout(std::move(changed)) {
        hide();
        setObjectName(QStringLiteral("localNarration"));
        setAttribute(Qt::WA_StyledBackground);
        setStyleSheet(QStringLiteral(
            "QWidget#localNarration{background:#17212b;border-top:1px solid #354556;}"
            "QToolButton,QSpinBox{background:#243647;color:#e3effa;border:0;border-radius:4px;padding:4px;}"
            "QToolButton:checked{background:#196b91;color:white;}QToolButton:hover{background:#38607c;}"));
        auto stack = new QVBoxLayout(this);
        stack->setContentsMargins(6,4,6,4);
        stack->setSpacing(2);
        bar = new QWidget(this);
        auto row = new QHBoxLayout(bar);
        row->setContentsMargins(0,0,0,0);
        row->setSpacing(3);
        auto button = [=](QString title, bool toggle = false) {
            auto b = new QToolButton(bar);
            b->setText(title);
            b->setCheckable(toggle);
            b->setFocusPolicy(Qt::NoFocus);
            row->addWidget(b);
            return b;
        };
        auto sizeBox = new QSpinBox(bar);
        sizeBox->setRange(12,64);
        sizeBox->setValue(22);
        sizeBox->setToolTip(QStringLiteral("字号（像素）"));
        row->addWidget(sizeBox);
        auto color = button(QStringLiteral("颜色"));
        auto bold = button(QStringLiteral("粗"), true);
        auto italic = button(QStringLiteral("斜"), true);
        auto links = button(QStringLiteral("链接"), true);
        links->setChecked(true);
        links->setToolTip(QStringLiteral("网址加下划线，不联网"));
        row->addStretch();
        auto clear = button(QStringLiteral("清空"));
        auto preview = button(QStringLiteral("预览"));
        preview->setToolTip(QStringLiteral("隐藏工具栏，双击解说区返回编辑"));
        stack->addWidget(bar);
        edit = new QTextEdit(this);
        edit->setAcceptRichText(false);
        edit->setAcceptDrops(false);
        edit->setTabChangesFocus(true);
        edit->installEventFilter(this);
        edit->viewport()->installEventFilter(this);
        edit->setAccessibleName(QStringLiteral("本地录屏解说"));
        auto marker = new Links(edit->document());
        stack->addWidget(edit,1);
        connect(sizeBox, qOverload<int>(&QSpinBox::valueChanged), this, [this](int n) {
            pixels = n;
            apply();
            relayout();
        });
        connect(color, &QToolButton::clicked, this, [this] {
            auto dialog = new QColorDialog(ink,this);
            dialog->setAttribute(Qt::WA_DeleteOnClose);
            connect(dialog, &QColorDialog::colorSelected, this, [this](QColor c) {
                ink = c;
                apply();
            });
            dialog->setWindowModality(Qt::WindowModal);
            dialog->show();
        });
        connect(bold, &QToolButton::toggled, this, [this](bool on) { heavy = on; apply(); });
        connect(italic, &QToolButton::toggled, this, [this](bool on) { slant = on; apply(); });
        connect(links, &QToolButton::toggled, this, [marker](bool on) {
            marker->enabled = on;
            marker->rehighlight();
        });
        connect(clear, &QToolButton::clicked, this, [this] {
            edit->selectAll();
            edit->textCursor().removeSelectedText();
            edit->setFocus();
        });
        connect(preview, &QToolButton::clicked, this, [this] {
            previewing = true;
            sync();
        });
        apply();
        sync();
    }
    void resetForChat() {
        hide();
        edit->clear();
        previewing = exporting = false;
        sync();
    }
    void film(bool on) {
        if (exporting == on) return;
        exporting = on;
        sync();
        raise();
    }
    int extent(int available) const {
        return qMin(qMax(80, available / 2), 50 + 2 * edit->fontMetrics().lineSpacing());
    }
private:
    bool eventFilter(QObject *watched, QEvent *event) override {
        if (!exporting && previewing && event->type() == QEvent::MouseButtonDblClick) {
            previewing = false;
            sync();
            edit->setFocus();
            return true;
        }
        if (event->type() == QEvent::KeyPress) {
            const auto k = static_cast<QKeyEvent*>(event);
            if (k->key() == Qt::Key_Return || k->key() == Qt::Key_Enter) {
                if (!edit->isReadOnly()) edit->insertPlainText(QStringLiteral("\n"));
                return true;
            }
        }
        return QWidget::eventFilter(watched,event);
    }
    void apply() {
        edit->setStyleSheet(QStringLiteral(
            "QTextEdit{border:0;background:#17212b;color:%1;font-size:%2px;font-weight:%3;font-style:%4;}")
            .arg(ink.name()).arg(pixels)
            .arg(heavy ? QStringLiteral("bold") : QStringLiteral("normal"))
            .arg(slant ? QStringLiteral("italic") : QStringLiteral("normal")));
    }
    void sync() {
        const auto clean = previewing || exporting;
        bar->setVisible(!clean);
        edit->setReadOnly(clean);
        edit->setVerticalScrollBarPolicy(clean ? Qt::ScrollBarAlwaysOff : Qt::ScrollBarAsNeeded);
        edit->setPlaceholderText(clean ? QString() : QStringLiteral("输入录屏解说 · 仅本地显示，回车换行"));
        if (clean) {
            auto cursor = edit->textCursor();
            cursor.clearSelection();
            edit->setTextCursor(cursor);
            edit->clearFocus();
        }
    }
    std::function<void()> relayout;
    QWidget *bar = nullptr;
    QTextEdit *edit = nullptr;
    QColor ink = QColor(245,248,255);
    int pixels = 22;
    bool heavy = false, slant = false, previewing = false, exporting = false;
};
} // namespace OfflineNarration
