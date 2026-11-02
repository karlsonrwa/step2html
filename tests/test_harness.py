"""The harness's own rules - for now, the desktop the GUI suites draw on.

test_editing and test_gui map real windows, and harness.keep_windows_off_screen
puts them on a desktop nobody looks at. tools/mutate.py runs the suites on
several copies of the tree at once, so several of those suites ask for a
desktop at the same moment - and until 02.11.2026 they all asked for one
name, "step2html-tests". In session 0 (a job over ssh on the 4090) a second
process could neither create nor open the desktop the first one held: error
5, and of eight processes at once one got it (Simple 3D's round 132), so
every copy but one showed its windows on the desktop it was started on. In
an interactive session all eight got the same desktop instead
(work/desk/desk_probe.py). So the rule has two halves, and a check of only
the first passes in the owner's session with the shared name back: every
suite gets a desktop, and no two get the same one.

Four stubs, started at once, each take a desktop the way a GUI suite does,
map a window there and hold both until all four have said what they got.

Runs without OCCT, in a few seconds.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
from pathlib import Path

from harness import TESTS, check, run, scratch

STUB = """\
import ctypes, json, os, sys
from ctypes import wintypes
sys.path.insert(0, sys.argv[1])
from harness import keep_windows_off_screen
why = keep_windows_off_screen()
u = ctypes.windll.user32
u.GetThreadDesktop.restype = wintypes.HANDLE
u.GetThreadDesktop.argtypes = [wintypes.DWORD]
u.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                        wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
name = ctypes.create_unicode_buffer(256)
needed = wintypes.DWORD()
u.GetUserObjectInformationW(u.GetThreadDesktop(ctypes.windll.kernel32.GetCurrentThreadId()),
                            2, name, ctypes.sizeof(name), ctypes.byref(needed))    # UOI_NAME
root = None
# A window only where nobody looks, told by the desktop's name: a broken
# helper can say "" and have done nothing.
if name.value not in ("", "Default"):
    import tkinter
    root = tkinter.Tk()
    root.update()
print(json.dumps({"pid": os.getpid(), "why": why, "desktop": name.value}), flush=True)
sys.stdin.readline()         # the desktop and its window held until all four have said
if root is not None:
    root.destroy()
"""


def answer(proc):
    """What a stub said it got, once it had asked: (report, "") - or (None,
    the tail of what it printed instead) when it ended without a report."""
    seen = []
    while True:
        line = proc.stdout.readline()
        if not line:
            return None, "".join(seen).strip()[-300:]
        if line.startswith("{"):
            return json.loads(line), ""
        seen.append(line)


def main():
    print("[1] GUI suites at once each get a desktop of their own (02.11.2026)")
    if sys.platform != "win32":
        check(True, "not Windows: there is no user's desktop to keep the windows off")
        return
    with scratch("harness-") as tmp:
        stub = Path(tmp) / "gui_suite_stub.py"
        stub.write_text(STUB, encoding="utf-8")
        # No console of their own either: started from a process without one,
        # a console child gets a console window, on the user's desktop.
        four = [subprocess.Popen([sys.executable, "-B", str(stub), str(TESTS)],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True,
                                 encoding="utf-8", errors="replace",
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                for _ in range(4)]
        # A stub that never answers must not hang the suite: after 60 s all
        # four are ended, and the one that said nothing fails below.
        timer = threading.Timer(60.0, lambda: [p.kill() for p in four])
        timer.start()
        try:
            said = [answer(p) for p in four]    # all four have asked, and each holds what it got
            for p in four:
                p.communicate("go\n", timeout=60)
        finally:
            timer.cancel()
    got = [report for report, _rest in said if report]
    check(len(got) == 4, "four stubs started at once each say what they got",
          "; ".join(rest for report, rest in said if not report))
    refused = [report["why"] for report in got if report["why"]]
    check(not refused, "each got a desktop: none was left on the desktop it was started on",
          "; ".join(refused))
    names = [report["desktop"] for report in got]
    check(len(set(names)) == len(names) and "Default" not in names,
          "and each its own: no two the same, none the user's", ", ".join(names))


if __name__ == "__main__":
    sys.exit(run(main, "the test harness"))
