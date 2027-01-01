"""Extend the pinned native composer without replacing its editor or layout."""
from pathlib import Path
import os
import shutil

source = Path(os.environ["BUILD_ROOT"]) / "tdesktop/Telegram/SourceFiles"
history = source / "history"
shutil.copyfile(Path(__file__).with_name("narration.h"), history / "narration.h")


def replace(file, anchor, updated):
    data = file.read_text(encoding="utf-8")
    if data.count(anchor) != 1:
        raise RuntimeError(f"Unexpected source in {file.name}: {anchor!r}")
    file.write_bytes(data.replace(anchor, updated).encode("utf-8"))


header = history / "history_widget.h"
cpp = history / "history_widget.cpp"
original = cpp.read_text(encoding="utf-8")
replace(header, "class HistoryWidget final",
        "namespace OfflineNarration { class Styles; }\nclass HistoryWidget final")
member = "object_ptr<Ui::InputField> _field;"
replace(header, member, member + "\n\tOfflineNarration::Styles *_localStyles = nullptr;")
include = '#include "history/history_widget.h"'
replace(cpp, include, include + '\n#include "history/narration.h"')
init = "_field->rawTextEdit()->setReadOnly(true);"
replace(cpp, init, init + """
    _localStyles = new OfflineNarration::Styles(_field.get());
    _send->setAttribute(Qt::WA_TransparentForMouseEvents);""")
switch = "_pullToNext->setHistory(history);"
replace(cpp, switch, switch + """
#ifdef AYU_OFFLINE_VIEWER
    if (_localStyles) {
        _localStyles->changeChat();
        _field->rawTextEdit()->setReadOnly(history == nullptr);
    }
#endif""")
film = "moveTo, [=](bool recording) {"
replace(cpp, film, film + """
#ifdef AYU_OFFLINE_VIEWER
            const auto editor = _field->rawTextEdit();
            editor->setReadOnly(recording || !_history);
            if (recording && editor->hasFocus()) editor->clearFocus();
            if (recording && editor->textCursor().hasSelection()) {
                auto cursor = editor->textCursor();
                cursor.clearSelection();
                editor->setTextCursor(cursor);
            }
#endif""")
anchor = "_field->setSubmitSettings(settings);"
replace(cpp, anchor, """_field->setSubmitSettings(_localStyles
        ? Ui::InputField::SubmitSettings::None
        : settings);""")
anchor = "void HistoryWidget::fieldChanged() {"
replace(cpp, anchor, anchor + """
    if (_localStyles) {
        if (_peer && _history) updateSendButtonType();
        return;
    }""")
anchor = "bool HistoryWidget::bypassNormalDraftHandling() const {"
replace(cpp, anchor, anchor + "\n    if (_localStyles) return true;")
for fn in ["registerDraftSource", "unregisterDraftSources", "writeDraftTexts",
           "writeDraftCursors", "sendScheduled", "sendWithModifiers",
           "sendTextWithTags", "sendTextAsFile", "setupSendMenu"]:
    start = original.index("void HistoryWidget::" + fn + "(")
    signature = original[start:original.index("{", start) + 1]
    replace(cpp, signature, signature + "\n    if (_localStyles) return;")
anchor = "_preview = std::make_unique<WebpageProcessor>(_history, _field);"
replace(cpp, anchor, anchor + "\n    if (_localStyles) _preview->setDisabled(true);")
text = cpp.read_text(encoding="utf-8")
assert text.count("_preview->setDisabled(false);") == 2
assert text.count("_preview->setDisabled(_editMsgId") == 2
text = text.replace("_preview->setDisabled(false);", "_preview->setDisabled(_localStyles != nullptr);")
text = text.replace("_preview->setDisabled(_editMsgId", "_preview->setDisabled(_localStyles ? true : _editMsgId")
cpp.write_bytes(text.encode("utf-8"))
anchor = "&& tryRecallGroupText())"
replace(cpp, anchor, "&& !_localStyles && tryRecallGroupText())")
replace(source / "core/version.h", "offline-original-v3-9-r3", "offline-original-v3-9-r4")
data = cpp.read_text(encoding="utf-8")
for anchor in (
    "_field->rawTextEdit()->setReadOnly(true);",
    "void HistoryWidget::send(Api::SendOptions options) {\n#ifdef AYU_OFFLINE_VIEWER\n\treturn;",
    "void HistoryWidget::sendButtonClicked() {\n#ifdef AYU_OFFLINE_VIEWER\n\treturn;",
    "st::historyComposeField,\n\tUi::InputField::Mode::MultiLine,",
):
    assert anchor in data, anchor
for name in ("updateHistoryGeometry", "updateFieldSize", "moveFieldControls"):
    def body(text):
        start = text.index("void HistoryWidget::" + name + "(")
        return text[start:text.index("\n}", start)]
    assert body(data) == body(original), name
assert "QWidget::DrawChildren" in (history / "chat_film.h").read_text(encoding="utf-8")
print("Native composer geometry preserved. Local formatting installed. Sending guarded.")
