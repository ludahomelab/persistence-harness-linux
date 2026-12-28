#!/bin/sh
# Runs once, inside the new system of the AI's box, as root, after vm/build/setup.sh (BOX=1).
# What a virtual machine gets from its hardware and its boot loader, a box gets here.
set -eux

# ---- language and clock, as vm/build/preseed.cfg has them -----------------------------------
echo 'en_US.UTF-8 UTF-8' > /etc/locale.gen
locale-gen
update-locale LANG=en_US.UTF-8
echo debian > /etc/hostname
printf '127.0.0.1\tlocalhost\n127.0.1.1\tdebian\n::1\tlocalhost\n' > /etc/hosts
systemd-machine-id-setup
rm -f /etc/fstab && : > /etc/fstab

# ---- the one way in: the same sshd and the same rules, on a socket file ----------------------
# /run/harness/door is the only folder that the box shares with the outside.
cat > /etc/systemd/system/harness-door.socket <<'EOF'
[Unit]
Description=The harness's way in

[Socket]
ListenStream=/run/harness/door/ssh.sock
SocketMode=0666
Accept=yes
MaxConnections=64

[Install]
WantedBy=sockets.target
EOF
cat > /etc/systemd/system/harness-door@.service <<'EOF'
[Unit]
Description=The harness's way in, one connection

[Service]
ExecStart=-/usr/sbin/sshd -i
StandardInput=socket
RuntimeDirectory=sshd
RuntimeDirectoryPreserve=yes
KillMode=process
EOF
systemctl enable harness-door.socket
systemctl disable ssh.service ssh.socket 2>/dev/null || true
mkdir -p /etc/systemd/system-generators
ln -sf /dev/null /etc/systemd/system-generators/systemd-ssh-generator

# ---- the desktop: the VM's own screen, logged in from the start -------------------------------
cat > /etc/tmpfiles.d/harness-screen.conf <<'EOF'
d /tmp/.X11-unix 1777 root root -
L+ /tmp/.X11-unix/X0 - - - - /run/harness/x11/X0
EOF
cat > /etc/systemd/system/desktop.service <<'EOF'
[Unit]
Description=The desktop of the account user
After=systemd-user-sessions.service systemd-logind.service dbus.service

[Service]
User=user
PAMName=login
WorkingDirectory=~
Environment=DISPLAY=:0 XDG_SESSION_TYPE=x11 XDG_SESSION_CLASS=user
Environment=XDG_SESSION_DESKTOP=xfce XDG_CURRENT_DESKTOP=XFCE DESKTOP_SESSION=xfce
ExecStartPre=/bin/sh -c 'install -m 600 /run/harness/door/xauthority "$HOME/.Xauthority"'
ExecStart=/usr/bin/startxfce4
Restart=always
RestartSec=2

[Install]
WantedBy=graphical.target
EOF
systemctl enable desktop.service
systemctl set-default graphical.target
# There is no text console in the box, and nobody could type at one.
systemctl mask console-getty.service getty@.service serial-getty@.service container-getty@.service \
  getty.target systemd-networkd.service systemd-networkd.socket systemd-resolved.service \
  systemd-timesyncd.service

# ---- what the box cannot have ------------------------------------------------------------------
# These need the kernel's own network or hardware rights. Without them they would only fail at boot.
systemctl mask networking.service ifupdown-pre.service sys-kernel-debug.mount sys-kernel-tracing.mount \
  sys-kernel-config.mount sys-fs-fuse-connections.mount systemd-modules-load.service \
  systemd-udevd.service systemd-udevd-kernel.socket systemd-udevd-control.socket \
  systemd-udev-trigger.service

if [ "${ADMIN:-yes}" != yes ]; then
  rm -f /etc/sudoers.d/user
  gpasswd -d user sudo 2>/dev/null || true
fi

apt-get clean
rm -rf /var/lib/apt/lists/* /var/cache/apt/*.bin /var/log/apt/* /root/.bash_history
# (the check of the harness's account reads this one)
find /var/log -maxdepth 1 -name '*.log' ! -name harness-account.log -delete
echo finish-done
