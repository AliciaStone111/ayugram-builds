"""Install the local-only commentary panel after applying the pinned Offline patch."""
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
replace(header, "class HistoryWidget final",
        "namespace OfflineNarration { class Panel; }\nclass HistoryWidget final")
member = "std::unique_ptr<Ui::RpWidget> _sendRestriction;"
replace(header, member, member + "\n\tOfflineNarration::Panel *_narration = nullptr;")
include = '#include "history/history_widget.h"'
replace(cpp, include, include + '\n#include "history/narration.h"')
guard = "_field->rawTextEdit()->setReadOnly(true);"
replace(cpp, guard, guard + """
    _narration = new OfflineNarration::Panel(this, [this] {
        updateHistoryGeometry();
    });""")
switch = "_pullToNext->setHistory(history);"
replace(cpp, switch, "if (_narration) _narration->resetForChat();\n\t" + switch)
film = "moveTo, [=](bool recording) {"
replace(cpp, film, film + "\n\t\t\tif (_narration) _narration->film(recording);")
anchor = "if (isChoosingTheme()) {\n\t\tnewScrollHeight -= _chooseTheme->height();"
replace(cpp, anchor, """if (_narration && !isChoosingTheme() && !isSearching()) {
        const auto h = _narration->extent(newScrollHeight);
        newScrollHeight -= h;
        _narration->setGeometry(_scroll->x(), height() - h, newScrollWidth, h);
        _narration->show();
        _narration->raise();
    } else """ + anchor)
anchor = "if (newScrollHeight <= 0) {"
replace(cpp, anchor, """if (_narration && (isChoosingTheme() || isSearching())) {
        _narration->hide();
    }
    """ + anchor)
replace(source / "core/version.h", "offline-original-v3-9-r3", "offline-original-v3-9-r4")
assert guard in cpp.read_text(encoding="utf-8")
assert "QWidget::DrawChildren" in (history / "chat_film.h").read_text(encoding="utf-8")
print("Local narration installed, original composer remains read-only.")
