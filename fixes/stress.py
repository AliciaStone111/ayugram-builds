"""Extend the pinned upstream fixture with the actual group window and send guards."""
import sys
from pathlib import Path
src, target = map(Path, sys.argv[1:])
s=src.read_text(encoding="utf-8")
def change(a,b):
    global s
    if s.count(a)!=1: raise RuntimeError(a)
    s=s.replace(a,b)
change("'bool History::prepareAyuGroupOpen('", "'bool History::keepAyuGroupPositionOnSend(', 'bool History::prepareAyuGroupOpen('")
change("    bool prepareAyuGroupOpen(MsgId);", """    bool prepareAyuGroupOpen(MsgId);
    bool keepAyuGroupPositionOnSend() const;""")
change("struct View {","""struct View {
    int index=0;
    void setIndexInBlock(int i){ index=i; }
    void previousInBlocksChanged(){}
    void nextInBlocksRemoved(){}""")
change("struct HistoryBlock {","""struct HistoryBlock {
    int index=0;
    void setIndexInHistory(int i){ index=i; }""")
change("    void removeMainView(Data::ViewRemovalReason);","""    void clearMainView(){ view=nullptr; }
    void removeMainView(Data::ViewRemovalReason);""")
change("    void notifyHistoryChangeDelayed(History*) {}", """    void notifyHistoryChangeDelayed(History*) {}
    void notifyViewAboutToBeRemoved(View*, Data::ViewRemovalReason) {}""")
change("    item->removeMainView(Data::ViewRemovalReason::Detached);", "    if(item->view) item->removeMainView(Data::ViewRemovalReason::Detached);")
change("int main() {", """#include <chrono>
struct Scroll { int pos; int scrollTop(){return pos;} int scrollTopMax(){return 1000;} };
struct Action { History *history; };
struct Sender {
    PeerData *_peer; Scroll *_scroll; int jumps=0;
    void fastShowAtEnd(History*){ ++jumps; }
    void dispatch(Action action){
__API__
__UI__
    }
};
int main() {
    for(int count : {10000,50000,100000}) {
        History h; h.fill(count);
        auto old=h.items.at(500)->view;
        h.scrollTopItem=old; h._inboxReadBefore=501; h._unreadCount=count-500;
        const auto start=std::chrono::steady_clock::now();
        assert(h.prepareAyuGroupOpen(ShowAtUnreadMsgId));
        assert(h.views()==200 && h.scrollTopItem==old && !h.loadedAtBottom());
        assert(h.items.size()==size_t(count) && h.last->view==nullptr);
        int index=0;
        for(auto &b:h.blocks) assert(b->index==index++);
        Scroll scroll{10}; Sender sender{h.peer,&scroll};
        for(int i=0;i<1000;++i) sender.dispatch({&h});
        assert(!sender.jumps && !h.loads && h.scrollTopItem==old && h.views()==200);
        const auto elapsed=std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::steady_clock::now()-start).count();
        std::cout << "open + 1000 send decisions: " << count << " rows, " << elapsed << "ms" << std::endl;
        History tail; tail.fill(count); assert(tail.prepareAyuGroupOpen(ShowAtTheEndMsgId));
        sender._peer=tail.peer; sender.dispatch({&tail});
        assert(!sender.jumps && tail.loads==1);
        scroll.pos=1000; sender.dispatch({&tail}); assert(sender.jumps==1);
        h.peerValue.group=false; sender._peer=h.peer; scroll.pos=1; sender.dispatch({&h});
        assert(sender.jumps==2 && h.loads==1);
    }""")
change("    bool prepareAyuGroupOpen(MsgId);", """    std::shared_ptr<int> ayuPage; int loads=0; void getReadyFor(MsgId){++loads;}
    bool prepareAyuGroupOpen(MsgId);""")
change("program = fixture.replace", """api=(src/'apiwrap.cpp').read_text(encoding='utf-8')
guard=extract(api,'if (!action.history->keepAyuGroupPositionOnSend())')
start=widget.index('const auto keepScroll = _peer && (_peer->isChat()')
end=widget.index('if (!_justMarkingAsRead',start)
fixture=fixture.replace('__API__',guard).replace('__UI__',widget[start:end])
program = fixture.replace""")
target.write_text(s,encoding="utf-8")
