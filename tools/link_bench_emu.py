#!/usr/bin/env python3
"""link_bench_emu.py -- the EMULATED XDJ-700 on a real host network with
OpenProLink's cdj3000-sim as the other LINK player. Run it with sudo (macOS
vmnet needs root; the simulator itself runs as you):

    sudo .venv/bin/python tools/link_bench_emu.py [STICK_DIR] [--secs N]

Network: vmnet-host 192.168.77.0/24, this Mac = 192.168.77.1 (macOS hands
the deck a DHCP address). The deck boots with NO stick, the simulator
serves STICK_DIR (default: its synthetic export) as its USB. Screenshots
every 10 s and after each step go to build/linkbench/; simulator output to
build/linkbench/sim.log; its web UI is http://127.0.0.1:18300 . Steps: boot,
LINK source button, browse the other player's stick. Ctrl-C stops all.
"""
import os, sys, time, threading, subprocess, signal
sys.path[:0] = [".", "tools"]
NET = "192.168.77"
os.environ["XDJ_QEMU_NETDEV"] = (f"vmnet-host,id=djlink,start-address={NET}.1,"
                                 f"end-address={NET}.254,subnet-mask=255.255.255.0")
os.environ.setdefault("CDJ_ETHER_MAC", "02:58:44:4a:37:01")    # locally administered
os.environ.setdefault("XDJ_QEMU_AUDIO", "none")
# under sudo HOME may be root's: pin the paths the app finds in YOUR home
_uh = os.path.expanduser("~" + os.environ.get("SUDO_USER", ""))
os.environ.setdefault("XDJ_QEMU_BIN", _uh + "/qemu-build-fast/qemu-system-sh4")
os.environ.setdefault("XDJ_QEMU_DSP", _uh + "/c14gen/curated-xdj700/m.so")
os.environ.setdefault("XDJ_FW_DIR", _uh + "/Library/Application Support/XDJ Mod Studio/firmware")
# --kernel FILE: boot another decoded image, e.g. build/kernel_loader.bin
# (stock + the stick loader, as the loader update carries it)
if "--kernel" in sys.argv:
    os.environ["XDJ_QEMU_KERNEL"] = os.path.abspath(sys.argv[sys.argv.index("--kernel") + 1])
from emu import qemu_app            # noqa: E402
from PIL import Image               # noqa: E402

argv1 = sys.argv[1:]
for opt in ("--secs", "--kernel"):
    if opt in argv1:
        k = argv1.index(opt); del argv1[k:k + 2]
args = [a for a in argv1 if not a.startswith("--")]
SECS = int(sys.argv[sys.argv.index("--secs") + 1]) if "--secs" in sys.argv else 3600
STICK = args[0] if args else None
OUT = "build/linkbench"
os.makedirs(OUT, exist_ok=True)
user = os.environ.get("SUDO_USER")
if os.geteuid() != 0:
    sys.exit("run with sudo (vmnet needs root): sudo .venv/bin/python tools/link_bench_emu.py")

app = qemu_app.QemuApp(headless=True); app.view = "screen"
alive = True


def ticker():
    t = time.time()
    while alive:
        now = time.time()
        try:
            app.tick(now - t)
        except Exception as e:      # noqa: BLE001
            print("tick:", e, flush=True)
        t = now; time.sleep(1 / 60)


def shot(name):
    r = app.rfb
    if r is None:
        return
    with r.lock:
        img = r.fb[:480, :800].copy()
    p = os.path.join(OUT, name + ".png")
    Image.fromarray(img).save(p)
    if user:
        os.system(f"chown {user} '{p}'")


def tap(x, y, wait=2.0):
    app._touch_px = (x, y); time.sleep(0.2); app._touch_px = None; time.sleep(wait)


def host_ip(timeout=120):
    t0 = time.time()
    while time.time() - t0 < timeout:
        out = subprocess.run(["ifconfig"], capture_output=True, text=True).stdout
        for blk in out.split("\n\n") + out.split("\nbridge"):
            if f"inet {NET}.1 " in blk:
                return f"{NET}.1"
        time.sleep(1)
    return None


threading.Thread(target=ticker, daemon=True).start()
print("booting the emulated deck on vmnet-host ...", flush=True)
app._boot("Original", "qemu", None)
ip = host_ip()
print("host side of the deck network:", ip, flush=True)
PCAP = os.path.abspath(os.path.join(OUT, "link.pcap"))
for _ in range(60):                       # every frame the deck sends/gets
    try:
        r = app.monitor(f"object_add filter-dump,id=fd0,netdev=djlink,file={PCAP}")
        print("traffic recording:", PCAP, (r or "").strip()[-80:], flush=True)
        break
    except Exception:                     # noqa: BLE001 -- monitor not up yet
        time.sleep(1)


def deck_ip(timeout=180):
    """the deck's DHCP lease from macOS's own server (newest entry)"""
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            txt = open("/var/db/dhcpd_leases").read()
        except OSError:
            txt = ""
        for blk in reversed(txt.split("}")):
            if f"ip_address={NET}." in blk:
                return blk.split("ip_address=")[1].split()[0]
        time.sleep(2)
    return None


SIM = os.path.expanduser(f"~{user}/Downloads/ref/OpenProLink/bin/cdj3000-sim")
sim = None
simlog = open(os.path.join(OUT, "sim.log"), "a")


def start_sim(extra=()):
    global sim
    if sim and sim.poll() is None:
        sim.terminate(); sim.wait(5)
    envs = [a for a in extra if "=" in a and not a.startswith("-")]
    extra = [a for a in extra if a not in envs]
    cmd = [SIM, "-sim-ip", ip or f"{NET}.1"] + (["-deck", DECK] if DECK else []) \
        + (["-usb", STICK] if STICK else []) + list(extra)
    cmd = ["env"] + envs + cmd
    if user:
        cmd = ["sudo", "-u", user] + cmd
    sim = subprocess.Popen(cmd, stdout=simlog, stderr=subprocess.STDOUT)
    print("simulator:", " ".join(cmd), flush=True)


DECK = deck_ip()
print("deck address:", DECK, flush=True)
start_sim(os.environ.get("BENCH_SIM", "SIM_NXS2=1").split())


def stop(*_):
    global alive
    alive = False
    if sim:
        sim.terminate()
    app.close()
    if user:
        os.system(f"chown -R {user} '{OUT}'")
    print("stopped", flush=True)
    sys.exit(0)


signal.signal(signal.SIGINT, stop); signal.signal(signal.SIGTERM, stop)
t0 = time.time()
while (app.rfb is None or app.rfb.seq < 3) and time.time() - t0 < 120:
    time.sleep(1)
time.sleep(30); shot("01_booted")
tap(52, 197, wait=8); shot("02_link_source")             # LINK source button
# Control file (writable by you): one command per line, consumed as read:
#   tap X Y | key NAME | rot N | push [SECS] | shot NAME | dump ADDR BYTES NAME |
#   sim [ENV=V..] [ARGS..] (restart simulator) | quit
CMD = os.path.join(OUT, "cmd")
open(CMD, "w").close()
if user:
    os.system(f"chown {user} '{CMD}'")
i = 0
last = time.time()
while time.time() - t0 < SECS:
    time.sleep(0.5)
    try:
        lines = open(CMD).read().splitlines()
        if lines:
            open(CMD, "w").close()
    except OSError:
        lines = []
    for ln in lines:
        w = ln.split()
        if not w:
            continue
        print("cmd:", ln, flush=True)
        if w[0] == "tap":
            tap(int(w[1]), int(w[2]), wait=float(w[3]) if len(w) > 3 else 2.0)
        elif w[0] == "key":
            app.st.held.add(w[1]); time.sleep(0.2); app.st.held.discard(w[1]); time.sleep(1.5)
        elif w[0] == "rot":                   # rot N: turn the browse knob N detents (+/-)
            n = int(w[1])
            for _ in range(abs(n)):
                app.st.rotary += 1 if n > 0 else -1
                time.sleep(0.25)
            time.sleep(1.0)
        elif w[0] == "push":                  # push [SECS]: knob push (long = load)
            app.st.held.add("RotaryPush"); time.sleep(float(w[1]) if len(w) > 1 else 0.25)
            app.st.held.discard("RotaryPush"); time.sleep(2.0)
        elif w[0] == "shot":
            shot(w[1])
        elif w[0] == "dump":                  # dump ADDR BYTES NAME -> OUT/NAME.txt
            a, n = int(w[1], 16), int(w[2], 0)
            with open(os.path.join(OUT, w[3] + ".txt"), "w") as fo:
                for o in range(0, n, 16):
                    try:
                        ws = [app.read32(a + o + k) for k in range(0, 16, 4)]
                    except Exception as e:      # noqa: BLE001
                        fo.write(f"{a + o:08x} ERR {e}\n"); break
                    fo.write(f"{a + o:08x} " + " ".join(f"{x:08x}" for x in ws) + "\n")
        elif w[0] == "mon":                   # mon QEMU-MONITOR-LINE -> OUT/mon.txt
            with open(os.path.join(OUT, "mon.txt"), "a") as fo:
                fo.write(f"> {ln[4:]}\n{app.monitor(ln[4:])}\n")
        elif w[0] == "sim":
            start_sim(w[1:])
        elif w[0] == "quit":
            stop()
    if time.time() - last > 10:
        last = time.time(); i += 1; shot(f"t{i:03d}")
stop()
