#!/bin/sh
# link_bench.sh -- OpenProLink's cdj3000-sim (MIT, ~/Downloads/ref/OpenProLink,
# built with `go build -o bin/ ./cmd/...`) as the SECOND deck for LINK tests:
# mods on a linked deck with no stick (ld_link), the orange phase-meter row,
# instant doubles, RGB over LINK. It shares a rekordbox stick over NFS +
# dbserver, the way a real player does.
#
#   sh tools/link_bench.sh deck DECK_IP [STICK_DIR]
#       REAL XDJ-700: Mac on the deck's LAN port (USB-Ethernet adapter or a
#       switch). Uses this Mac's address on that network. No sudo needed.
#   sh tools/link_bench.sh local [STICK_DIR]
#       Simulator alone on this Mac (web UI only): adds 127.0.0.2 to lo0
#       (asks for your password once; gone after a reboot).
#
# STICK_DIR = a rekordbox stick root (PIONEER/rekordbox/export.pdb); for the
# no-stick loader test put XDJMODS/PACK.BIN on it. Default: the simulator's
# own synthetic export. Web UI: http://127.0.0.1:18300
set -e
SIM=${SIM:-$HOME/Downloads/ref/OpenProLink/bin/cdj3000-sim}
[ -x "$SIM" ] || { echo "build it first: cd ~/Downloads/ref/OpenProLink && go build -o bin/ ./cmd/..."; exit 1; }
mode=$1; shift || true
case "$mode" in
  deck)
    DECK=$1; STICK=$2
    [ -n "$DECK" ] || { echo "usage: $0 deck DECK_IP [STICK_DIR]"; exit 1; }
    IF=$(route -n get "$DECK" 2>/dev/null | awk '/interface:/{print $2}')
    ME=$(ipconfig getifaddr "$IF" 2>/dev/null || true)
    [ -n "$ME" ] || { echo "no address towards $DECK (interface ${IF:-?}); is the Mac on the deck's network?"; exit 1; }
    echo "deck $DECK via $IF, this Mac $ME"
    exec "$SIM" -sim-ip "$ME" -deck "$DECK" ${STICK:+-usb "$STICK"} ;;
  local)
    STICK=$1
    ifconfig lo0 | grep -q "127.0.0.2" || sudo ifconfig lo0 alias 127.0.0.2 up
    exec "$SIM" -sim-ip 127.0.0.2 ${STICK:+-usb "$STICK"} ;;
  *) sed -n 2,20p "$0"; exit 1 ;;
esac
