# Report

## Does it work?

**Yes, in one VM, as far as it could be tested without your Proxmox.** The harness, its page and the AI's computer run in one Debian 13 VM, with
no VM inside it. In a real Debian 13 VM with KVM, the harness saw the screen, used the mouse and the keyboard, ran the AI, and kept it away from
itself, from the home network and from the model server. It was never tried on Proxmox, nor with a real model.

## What was tested, and where

There are four kinds of proof here, and they are not worth the same:

| Kind | What it is |
|---|---|
| **In a real VM** | A Debian 13 VM made with Debian's own installer, under KVM, with the same screen card (qxl with SPICE), VNC, serial port and disk controller that Proxmox gives a VM. It ran on GitHub's test machines, by `.github/workflows/linux-vm.yml`. The model was made up, on another machine than the VM. |
| **As a unit** | One part by itself, with made-up data (`tests/linux_vm/units.py`). |
| **Read, not tried** | Taken from the current official pages of Proxmox, Debian, Tailscale and the makers of the viewers. |
| **Never tested** | Says so below. |

@RESULTS@

## What the AI loses against a VM of its own

It keeps: its own Debian 13, its own files, `sudo`, installing programs with `apt`, the shell, the Xfce desktop, Firefox, the internet through the
filter, its own services and its own snapshots.

It loses:

- **Its own kernel.** No other kernel, no kernel modules, no kernel settings.
- **Its network settings.** No VPN, no firewall, no network cards of its own. (On Windows it could change them, and still got out only through the filter.)
- **Docker, Podman and virtual machines** in its computer. Expect them not to work.
- **Devices.** No disks to format, no USB, no FUSE, no graphics card.
- **Its clock.** It has the VM's time and cannot change it.
- **Its boot.** There is no GRUB and no console to watch it start. A restart of its computer takes seconds.

And you lose one thing: **a kernel between it and the harness.** They share the VM's kernel. A serious fault in that kernel, used on purpose, could let the
AI into the VM and so to the archive and the stops. Proxmox would still be around all of it. [DECISIONS.md](DECISIONS.md#one-vm-or-two) compares
this with two VMs. My advice: one VM is right for you if you update Debian at least monthly. If the wall between the AI and its archive matters more than
snapshots, simple stops and memory, choose two.

## The choices I made

All of them, with reasons, are in [DECISIONS.md](DECISIONS.md). The ones you would notice:

- The AI's computer is a closed box (`systemd-nspawn`), and the AI keeps `sudo` in it.
- A run that was at work goes on by itself after a restart. There is a switch.
- The page is reached only through Tailscale.
- Training data and lessons can be made and downloaded on your own devices, because nobody sits at the VM.
- The VM should have 8 GB of memory, 4 cores and a 40 GB disk.

## Never tested

- **Proxmox itself:** making the VM, its web page, xterm.js, noVNC and SPICE through it, snapshots, going back, backups to your backup server, restoring.
- **aSPICE on a Mac and virt-viewer on Windows.** The same SPICE screen was read by another SPICE program.
- **The real Tailscale.** A made-up one stood in its place, so the address, its certificate and the sign-in were not seen.
- **A real model.** Not one on your network and not one in the cloud. No key was used and nothing was paid.
- **Long runs.** The longest test run took minutes, not days.
- **An attack on the kernel.** The walls were tried with the means that an administrator in the box has, not with known or unknown holes.
- **Moving the VM** to another node while it runs.

[CHECKLIST.md](CHECKLIST.md) goes through the first five on your own machine.
