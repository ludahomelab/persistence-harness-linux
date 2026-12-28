# Decisions

Every choice that was made while building the Linux version, and why. Nobody was asked on the way; this
is the place to disagree with one.

## One VM or two

**Built: one VM, with the AI's computer as a closed box in it.** The first idea, to run the AI as just
another account on the same Debian, was tested on paper and dropped. An account without `sudo` cannot
have "a computer of its own" (it could not install a program), and an account with `sudo` could simply
stop the harness. A box with its own list of accounts solves both: the AI is root in there and nobody
out here.

**Two VMs would be the stronger wall**, and this is the honest difference:

| | One VM (built) | Two VMs |
|---|---|---|
| Between the AI and the harness | One shared Linux kernel, with a box around the AI | Two kernels, with Proxmox between them |
| A bug in the kernel, used on purpose | Could reach the harness, its archive and the stop buttons | Stays in the AI's own VM |
| What the AI may do on its computer | sudo, but no kernel, no network settings, no Docker | Everything |
| Emergency stop | From the page, the console, or by stopping the VM in Proxmox | The same, but the harness would need a key to Proxmox to do it itself |
| Snapshots of the AI's computer | The harness makes them itself, with the run's own state | They belong to Proxmox, and would need the same key |
| Memory and disk | One Debian and a small second file system | Two whole machines |

The last three rows decide it for normal use. With two VMs the harness could only switch, freeze, look at
and take back the AI's computer through Proxmox, with a password for Proxmox stored next to the AI. That
is a new risk that one VM does not have. If the wall between the AI and the archive matters more to you
than all of that, two VMs are better.

## The box

- **systemd-nspawn, not Docker, LXC or Podman.** The AI's computer must start like a computer, with its
  own services and logins. nspawn is made for that, is part of Debian and needs no daemon of its own.
- **Unprivileged, with a fixed range of account numbers** (720896000 to 720961535). systemd's own
  automatic choice could change between starts, and files would belong to the wrong account.
- **The AI keeps `sudo` in its box.** On Windows it has it, and most of what it does with a computer
  (installing programs) needs it. `install.sh --ai-without-admin` makes a box without it, for a smaller
  surface towards the kernel.
- **No network card in the box**, not even a filtered one. A firewall that is right today can be undone by
  the next rule somebody adds. A card that is not there cannot be misconfigured. This also means that no
  firewall rule is needed on the VM, and none is made.
- **Kernel calls that are not needed are off** (`bpf`, `io_uring`, `perf`, `userfaultfd`, keyrings). They
  are where many of the kernel's past holes were. Making new user namespaces stays allowed, because
  Firefox's own sandbox needs it.
- **The disk of the AI is a qcow2 file with snapshots in it**, as on Windows. So checkpoints, "back to
  this point" and "from a clean machine" work with the harness's own code.
- **24 GB is the most that the AI's disk can grow to.** The file only takes what is really used.

- **The box's memory has one hard limit and no "slow down first" limit.** With the second one
  (`MemoryHigh`), one greedy program made the whole box crawl for minutes in the test. With the hard limit
  the kernel ends that one program and the rest goes on.
- **The AI's disk is made in a private corner of the installer** (a mount namespace of its own), and read
  back afterwards. In the test, another service held on to the half-made disk, and its last files were
  lost without an error.

## The harness

- **The layer under the harness was swapped, not the harness.** `linux/guest.py` speaks QEMU's language on
  QEMU's sockets. More than 95 % of the program is the code that runs on the PC today, so its fixes and
  its tests stay valid.
- **The Mac port's way (an account in a sandbox, without a machine) was not used** for the AI's commands.
  It has no desktop and no admin rights, and its wall is thinner. Its idea of one file per system
  (`unix_runtime`, `sys.platform` seams) was used.
- **Python 3.13 from Debian**, not 3.14 as in the Windows installer. It comes with Debian's security
  updates. One file needed a line for it.
- **One small program with root's rights** (`linux/rootd.py`) instead of `sudo` rules. It knows eight
  orders without free text. A `sudo` rule for `systemd-nspawn` would have been the same as giving root
  away.
- **Two services for one harness.** The web filter may not reach the home network, the model connection
  must. Splitting them lets the kernel enforce it.
- **The search memory is downloaded by the installer** (1.3 GB, the same model and the same check of its
  content as on Windows). A run cannot start without it.
- **After a restart, a run that was at work goes on by itself.** On a PC the owner is there to press
  Start; a VM restarts at night, after a backup or a power cut. What was stopped on purpose stays
  stopped. There is a switch for it.

## Screen and consoles

- **Xorg runs in the VM, not in the box**, and without root. The harness keeps its eyes and hands even if
  the AI breaks its desktop, and the owner sees the screen in Proxmox.
- **1280 x 800, fixed.** It is the size of the Windows version, and the models were prompted for it.
- **No `spice-vdagent`**, no clipboard, no shared folder. Asked for. Debian's installer can add
  that package by itself when it sees a SPICE screen, so the installer of the harness takes it out again.
- **The AI's desktop cannot switch to the text consoles** (`-novtswitch`). Otherwise its keys could.
- **The owner's account is the one made in Debian's own installer.** The installer of the harness makes
  no account and asks for no password; it only checks that there is one with `sudo` and a password.

## The network

- **Public name servers (1.1.1.1 and 9.9.9.9) for the AI**, asked by the filter. The home's name server
  would tell the AI the names of the machines at home.
- **Remote access is Tailscale only**, the harness's existing way. Opening a port at home, even with a
  password, would be a second way with its own mistakes.

## Left out

Night mode (asked for), models that run in the VM itself (the model runs elsewhere), dictation (it is a
Windows program), signing in with a ChatGPT plan or Claude Code (they need a browser on the same
machine; a cloud model with a key works), looking for updates (it would offer the Windows version).

## The tests

- **A real Debian 13 VM on GitHub's test machines**, made with Debian's own installer, with the same
  screen card (qxl), serial port and disk controller that Proxmox gives. They have KVM. My own work place
  has not, and there is no Proxmox to test on.
- **A made-up model server** that speaks the same language as the real ones, on *another* machine than the
  VM, so that "the model is in the network" is tested too.
