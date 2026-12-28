# Report

## Does it work?

**Yes, in one VM, as far as it could be tested without your Proxmox.** The harness, its page and the AI's computer run in one Debian 13 VM, with
no VM inside it. In a real Debian 13 VM with KVM, the harness saw the screen, used the mouse and the keyboard, ran the AI, and kept it away from
itself, from the home network and from the model server. It was never tried on Proxmox, nor with a real model.

## What was tested, and where

There are four kinds of proof here, and they are not worth the same:

| Kind | What it is |
|---|---|
| **In a real VM** | A Debian 13 VM made with Debian's own installer, under KVM, with the same screen card (qxl with SPICE), VNC, serial port and disk controller that Proxmox gives a VM. It ran on GitHub's test machines, by `.github/workflows/linux-vm.yml`. The model server was a made-up one, outside the VM, at a private address over plain http. |
| **As a unit** | One part by itself, with made-up data (`tests/linux_vm/units.py`). |
| **Read, not tried** | Taken from the current official pages of Proxmox, Debian, Tailscale and the makers of the viewers. |
| **Never tested** | Says so below. |

### What passed in the real VM

162 checks, all passed in the last round ([the workflow's page](https://github.com/ludahomelab/persistence-harness-linux/actions/workflows/linux-vm.yml)).

| Part | What was shown |
|---|---|
| **Screen control** | Pictures of the 1280 x 800 desktop. Every sign typed arrives as meant. Clicks. Firefox opens and draws a page. The AI's keys cannot switch to your consoles. |
| **A whole run** | Made and started on the page. The first request reached the model after 12 seconds. The AI used its shell with `sudo`, its desktop, the web and its notes, and paused. |
| **Stop and start** | Stop with its computer, and on again with its files. Emergency stop in 3.8 seconds, with the AI's computer frozen, and on again. The second emergency program by itself. All of it on the page and on the console. |
| **The model server goes away** | The run waited, and went on by itself when the server was back. |
| **Its computer** | The AI installed a program with `apt` and restarted its computer, and its files were still there. A checkpoint was saved while it worked, and later the run and its computer went back to it. |
| **Off and on** | A shutdown stops the run gently first, and took 5 seconds. After the start it goes on by itself. After a cut of the power too, with its files. A run that you stopped stays stopped. |
| **An update** | The installer once more over an existing run (the same version again): the run was still there and went on. |
| **The walls** | 20 attempts by the administrator of the box, all refused: the serial port, the disk, the kernel's modules, settings, log, clock and firewall, a network card, a `/proc` of its own, new accounts, and more. No file, program or folder of the harness is visible from the box. |
| **The network** | The AI reached debian.org. It did not reach the model server, the VM, the router or the VM's own services, neither through the filter nor around it. The filter's own service could not reach them either. |
| **A greedy AI** | A program that took all memory was ended in the box. 9,000 programs started in a row did not hold up the VM. The harness went on. |
| **The consoles** | You sign in on `ttyS0` with your password while SPICE and VNC both show the desktop. The AI's account does not exist there. No clipboard program is in the VM. |
| **A backup** | The guest agent brought both file systems to rest in 0.2 seconds while a run worked, and let them go on. This is what Proxmox asks for in snapshot mode. |
| **Your other computers** | With a made-up Tailscale: the code works once, a wrong one is refused, another account, the public internet and other websites are refused. Training data is made and downloaded from the laptop. |
| **The page** | Opened in a real Firefox: every part of it that has words or settings of its own here, with no fault. |

**As a unit:** 117 tests on Debian's own Python, among them the cloud path: over https with a made-up certificate, the key kept private, plain http to the
internet refused, and a pause at the daily limit. Finding and approving lessons was tested this way only.

**What it needs, as measured:** the VM's disk held 3.6 GB after the installation. While a run works, the harness takes about 2.3 GB of memory (its search model is
most of it), and the AI's idle desktop 0.25 GB. The installation took about 2 minutes there, on a very fast line.

### What the tests found, and what was repaired

- The AI's disk lost its last files while it was made. It is now made apart and read back.
- The box could not reach its own web door, so a run waited for ever.
- After an emergency stop by force, the box did not begin again.
- A shutdown of the VM ended the run hard. Then, once it was gentle, it took four minutes, because two parts waited for each other.
- Saving a checkpoint of a run at work ended the run (one line was missing).
- One greedy program slowed the whole box for minutes.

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
this with two VMs. The advice: one VM is right for you if you update Debian at least monthly. If the wall between the AI and its archive matters more than
snapshots, simple stops and memory, choose two.

## The choices that were made

All of them, with reasons, are in [DECISIONS.md](DECISIONS.md). The ones you would notice:

- The AI's computer is a closed box (`systemd-nspawn`), and the AI keeps `sudo` in it.
- A run that was at work goes on by itself after a restart. There is a switch.
- The page is reached only through Tailscale.
- Training data and lessons can be made and downloaded on your own devices, because nobody sits at the VM.
- The VM should have 8 GB of memory, 4 cores and a 40 GB disk.

Nothing was left for Claude Code to do, so it was not used.

## Never tested

- **Proxmox itself:** making the VM, its web page, xterm.js, noVNC and SPICE through it, snapshots, going back, backups to your backup server, restoring.
- **aSPICE on a Mac and virt-viewer on Windows.** The same SPICE screen was read by another SPICE program.
- **The real Tailscale.** A made-up one stood in its place, so the address, its certificate and the sign-in were not seen.
- **A real model.** Not one on your network and not one in the cloud. No key was used and nothing was paid.
- **Long runs.** The longest test run took minutes, not days.
- **An attack on the kernel.** The walls were tried with the means that an administrator in the box has, not with known or unknown holes.
- **Moving the VM** to another node while it runs.

[CHECKLIST.md](CHECKLIST.md) goes through the first five on your own machine.
