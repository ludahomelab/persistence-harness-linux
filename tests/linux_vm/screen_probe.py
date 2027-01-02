"""How often the screen does not come up, and where it stands then."""
import subprocess, sys, time
def sh(c): return subprocess.run(c, shell=True, capture_output=True, text=True, errors="replace").stdout.strip()
UP = "systemctl start ph-screen.service"
def tell():
    for c in ("systemctl status ph-screen --no-pager -l | head -30", "pgrep -a Xorg; for p in $(pgrep Xorg); do cat /proc/$p/wchan; echo; cat /proc/$p/stack; grep State /proc/$p/status; ls -l /proc/$p/fd; done",
              "cat /var/lib/persistence-screen/xorg.log | tail -60", "fgconsole; cat /sys/class/tty/tty0/active; who; loginctl list-sessions --no-pager; ls -la /tmp/.X11-unix /tmp/.X*-lock", "dmesg | tail -25", "journalctl -b --no-pager | tail -40 | cut -c1-220", "ps -eo pid,tty,stat,wchan:30,args | grep -v '\\]$' | cut -c1-160 | tail -60"):
        print("$", c[:60]); print(sh(c))
def once(n, wait=8):
    subprocess.Popen(UP, shell=True)
    if "pair" in sys.argv: subprocess.Popen("systemctl start ph-screen-2.service", shell=True)
    began = time.monotonic()
    while time.monotonic() - began < wait:
        if sh("systemctl is-active ph-screen") == "active": return time.monotonic() - began
        time.sleep(.05)
    print(f"--- {n}: NOT UP after {wait} s", sh("systemctl status ph-screen --no-pager -l | grep 'Main PID'")); return None
def main():
    sh("mkdir -p /run/persistence-harness-screen /run/persistence-harness-screen-2; for s in ph-screen ph-screen-2; do mkdir -p /run/systemd/system/$s.service.d; printf '[Unit]\\nStopWhenUnneeded=no\\n' > /run/systemd/system/$s.service.d/x.conf; done; systemctl daemon-reload")
    code = "import sys; sys.path.insert(0,'/opt/persistence-harness'); from linux import x11, paths; import pwd, os\nfor o in paths.COMPUTERS:\n p=o.screen/'auth'; p.write_bytes(x11.xauthority(x11.new_cookie())); u=pwd.getpwnam(paths.SCREEN_USER); os.chown(p,u.pw_uid,u.pw_gid); os.chmod(p,0o400)"
    print(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stderr)
    if sys.argv[1] == "boot":
        t = once("boot"); print("boot", t, sh("cat /proc/uptime")); return
    times = []
    for n in range(int(sys.argv[1])):
        times.append(once(n)); sh("systemctl stop ph-screen ph-screen-2; systemctl reset-failed")
        if times.count(None) >= 12: break
    good = sorted(t for t in times if t)
    print("tries", len(times), "not up", times.count(None), "median", good and good[len(good)//2], "longest", good[-3:])
main()
