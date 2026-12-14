#!/usr/bin/env python3
"""viewengine_nav_test.py LOOK... -- the top buttons by TOUCH, from every page
(the pages test presses keys instead). Prints page x button -> deck screen.
1 player, 2 browse, 3 tag list, 4 info, 6 utility, 7 PERFORM."""
import os, sys
sys.path[:0] = [".", "tools", "tools/viewengine"]
os.environ.setdefault("XDJ_DECK_SOUND", "0")
from emu.machine import Machine              # noqa: E402
from emu import panl                         # noqa: E402
from ghosttap_emu import fb_png              # noqa: E402
import emuinst, listview, viewstyles as VS, repro_freeze as RF   # noqa: E402
NAV = {"browse": 2, "tag list": 3, "info": 4, "perform": 7}
KEY = {"browse": "Browse", "taglist": "Taglist", "info": "Information"}
allbad = []


def one(look):
    m = Machine.load(os.environ.get("SNAP", "cache/user_icbto_playing.pkl")); mem = m.mem
    run = lambda n: m.cpu.run(limit=int(n))  # noqa: E731
    if not os.environ.get("BARE"): RF.install(m, {"core", "pads", "hc", "stems", "touchfx"})
    s = emuinst.install(mem, look); run(80e6)
    mode = lambda: mem.r32(0x0BA371D4)       # noqa: E731
    mn = next((r for r in VS.layout(look).rec if r['kind'] == 'menu'), None)
    hid, burger = (mn['items'], mn['burger']) if mn else ((), None)
    boxes = {1: VS.layout(look).have, 7: VS.layout(look, True).have}
    R_ = next(r for r in (listview.build(look) if isinstance(listview.build(look), tuple) else (listview.build(look),)) if hasattr(r, "have")); page = R_.have
    for k in (2, 3, 4, 6): boxes[k] = page

    def tap(r, hold):
        x, y = (r[0] + r[2]) // 2, (r[1] + r[3]) // 2
        mem.dev.panel_frame = panl.build_frame(touch=(x, y)); run(hold)
        mem.dev.panel_frame = panl.build_frame(); run(150e6)

    def key(k, hold=14e6):
        mem.dev.panel_frame = panl.build_frame(keys=[k]); run(hold); mem.dev.panel_frame = panl.build_frame(); run(150e6)

    def go(want):
        for _ in range(5):
            if mode() == want: return True
            if mode() == 1:
                if want == 7: tap(boxes[1]["perform"], 14e6)
                elif want == 6: key("MenuUtility", 700e6)
                elif want != 1: key({2: "Browse", 3: "Taglist", 4: "Information"}[want])
            elif mode() == 7: tap(boxes[7]["perform"], 14e6)
            else: key({2: "Browse", 3: "Taglist", 4: "Information", 6: "MenuUtility"}.get(mode(), "Back"))
        return mode() == want

    for hold in [float(h) for h in os.environ.get("HOLD", "14e6").split(",")]:
        for start in (1, 7, 2, 3, 4, 6):
            for b, want in NAV.items():
                if not go(start): print(look, "could not reach", start, "at", mode()); allbad.append((look, start, "reach")); break
                if b not in boxes[start]: print(look, start, b, "NOT DRAWN"); continue
                if start == 1 and b in hid: tap(burger, 14e6)   # this look keeps it in the drop-down
                tap(boxes[start][b], hold); got = mode()
                exp = want if want != start else (1, )
                ok = got in (exp if isinstance(exp, tuple) else (exp,))
                if start in (2, 3) and b == "info": exp = start; ok = got == start
                print(f"{'ok ' if ok else 'BAD'} {look} screen {start}: tap {b} -> {got} (want {exp}) hold {hold:g}", flush=True)
                if not ok: allbad.append((look, start, b, got)); fb_png(m, f"{os.environ.get('OUT', 'screenshots/viewengine')}/nav_{look}_{start}_{b.replace(' ', '')}.png")

    # MENU from PERFORM: PERFORM closes, then the pop-up (held: UTILITY)
    go(7); a = mem.r32(s["ve_pgmap"]); tap(boxes[7]["menu"], 14e6); fb_png(m, f"{os.environ.get('OUT', 'screenshots/viewengine')}/nav_{look}_7_menu.png")
    ok = mode() == 1 and mem.r32(s["ve_pgmap"]) > a; print("ok " if ok else "BAD", look, "PERFORM: tap menu -> screen", mode(), "pop-up", mem.r32(s["ve_pgmap"]) - a, flush=True)
    if not ok: allbad.append((look, 7, "menu", mode()))
    key("MenuUtility"); go(7); tap(boxes[7]["menu"], 900e6); ok = mode() == 6
    print("ok " if ok else "BAD", look, "PERFORM: hold menu -> screen", mode(), flush=True)
    if not ok: allbad.append((look, 7, "menu held", mode()))
    go(7); tap(boxes[7]["info"], 14e6); tap(boxes[4]["browse"], 14e6); ok = mode() == 2; fb_png(m, f"{os.environ.get('OUT', 'screenshots/viewengine')}/nav_{look}_7_info_browse.png")
    print("ok " if ok else "BAD", look, "PERFORM: info, then browse -> screen", mode(), flush=True)
    if not ok: allbad.append((look, 7, "info, browse", mode()))


for v in sys.argv[1:]: one(v)
print("RESULT:", "FAIL " + str(allbad) if allbad else "PASS")
