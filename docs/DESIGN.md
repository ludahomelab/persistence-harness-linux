# Design: Persistence Harness inside one Debian 13 VM

This is the short design of the Linux version. The choices behind it, with their reasons, are in
[DECISIONS.md](DECISIONS.md). What differs from the Windows version is in
[FROM-WINDOWS.md](FROM-WINDOWS.md).

## The question

On Windows the harness runs on the PC, and the AI's computer is a virtual machine that the PC starts
with QEMU. The PC sees the screen, presses the keys and holds the disk from *outside*. The AI is root
on its own computer, and that is safe, because nothing of the harness is on it.

Here there is one virtual machine, on Proxmox, with both in it, and no virtual machine inside it. Three
things then have to be shown to work, or the answer is "no":

1. Taking pictures of the screen and working the mouse and the keyboard from inside the VM.
2. Keeping the AI from changing the harness, its archive, the stop controls and the network block.
3. Letting the AI use the internet, but not the home network, Proxmox or the model server.

## The answer: a closed box in the VM

```
Proxmox  (caps memory, processors and disk; shows the screen by SPICE or noVNC, and the serial console)
└── one Debian 13 VM
    ├── the owner's own account ............ serial console (ttyS0), normal console, sudo
    ├── account "persistence" .............. the harness: web page, runs, archive, web filter
    ├── root, as little as possible ........ ph-root: switches the box on and off, freezes it
    ├── Xorg on the VM's screen ............ shows the desktop; the harness works it from here
    └── the box (systemd-nspawn) ........... the AI's computer: its own Debian 13, its own users
        └── account "user" ................. the AI: Xfce, Firefox, sudo inside the box only
```

The AI's computer is a **system container**: a second, complete Debian 13 with its own file system, its
own programs, its own list of users and its own services, but on the kernel of the VM. It is made with
`systemd-nspawn`, which is a part of Debian. It is **unprivileged**: number 0 (root) inside the box is
number 720896000 outside, an account that owns nothing and may do nothing in the VM.

The harness itself is almost unchanged. It believes that it has a virtual machine, as on Windows. Only
the layer under it was swapped:

| On Windows | Here |
|---|---|
| `qemu-system-x86_64.exe` | `linux/guest.py`. It answers on the same sockets, in QEMU's own language (QMP). |
| QEMU's picture of the screen | `linux/x11.py` reads the VM's own X server. |
| QEMU's keys and mouse | The same file, by the X server's own test extension (XTEST). |
| QEMU's disk and its snapshots | `qemu-storage-daemon` holds the same kind of file (qcow2). |
| Pausing the machine | The kernel freezes every process of the box (cgroup freezer). |
| The network of QEMU | None. The box has no network card at all, only itself. |

## The parts, and who they run as

| Service | Account | What it does | What it may reach |
|---|---|---|---|
| `ph-app` | persistence | The web page, the runs, the archive, the model | Home network and internet |
| `ph-machine` | persistence | Looks after the box: disk, screen, web filter | Internet only. The kernel refuses it private addresses. |
| `ph-root` | root | Eight fixed orders: on, off, button, freeze, thaw, hold, release, state | No network |
| `ph-update` | root | Runs only after "Update now": puts a new version in, or the old one back | Internet, for that time |
| `ph-screen` | ph-screen | The X server on the VM's screen | No network |
| `ph-box` | numbers that own nothing | The AI's computer | Nothing, see below |

`ph-box-2`, `ph-machine-2` and `ph-screen-2` are the same again for the second model of a pair, and run only while such a run does. Its
screen is drawn in memory (Xvfb) and is seen on the page only.

`ph-root` is the only part with root's rights that is always there. It is about 400 lines, takes no path, no name and no
command from anybody, and talks only to the account `persistence` (the kernel tells it who is calling). `ph-update` is not there
until that account connects to its socket, which is all that can be asked of it.

## Screen, mouse and keyboard

The desktop runs *in* the box and draws on the X server *outside* it, through a socket. The harness is
the X server's other client. So the AI cannot turn the harness's eyes off, except by turning off its own
screen, and Proxmox shows the same screen to the owner. The size is fixed: 1280 x 800.

## Keeping the AI out

- The harness, its archive, its settings, its keys, the stop controls and the web filter are files and
  processes of the VM. The box does not have them: they are in no folder that it sees, and in no list of
  processes that it can read.
- Root in the box is nobody outside it. A process that breaks out of the box's folders is still an
  account without rights.
- The box may not load kernel parts, mount disks, reach devices, set the clock or change the network
  (dropped capabilities, a short list of devices, a filter on kernel calls).
- The box has a ceiling on memory, processes and disk.
- The owner's serial console is a device that the box does not have. It cannot open it, read it or write
  to it.

**What remains.** The box and the harness share one kernel. A bug in that kernel, used on purpose, could
lead from the box into the VM. Then the AI could reach the harness and its archive. It would still be in
a VM: Proxmox stays the outer wall. With two VMs this step would not exist.

Two programs outside the box also read what the AI sends: the X server, which runs as an account without rights and
without a network, and the web filter, which is ordinary Python and runs as the harness's own account. A fault in one of
them would be a way out of the box too. See
[DECISIONS.md](DECISIONS.md#one-vm-or-two).

## The network

The box has no way to any network. Its only door is `127.0.0.1:3128` inside the box: a tunnel that the
harness opens *into* the box, and that ends at the harness's web filter. The filter is the one of the
Windows version. It looks a name up at a public name server, refuses every private, local and reserved
address, and opens the connection itself. So the AI cannot reach the home network, Proxmox, the router,
the model server or the VM's own services by a name, by an address, or by changing its own settings.

Behind the filter there is a second wall: `ph-machine`, where the filter runs, is refused all private
addresses by the kernel (`IPAddressDeny` of systemd). If the filter had a mistake, the packet would
still not leave.

Only `ph-app` may reach the home network, because the model is there.

## Two models in one run

    the first AI's box ──> its door, its screen, its web filter ──┐
                                                                  ├── the harness (ph-app)
    the second AI's box ─> its door, its screen, its web filter ──┘

There is no way between the two boxes. Neither has a network card, neither sees the other's files, programs or screen, and the accounts
of the one have no rights over what belongs to the other. Each has its own disk in the run, its own notes, files and archive. They only
have the harness's tool for writing to each other, which marks the text as the other's words. `linux/computers.py` makes the second one ready,
`linux/paths.py` says what it has of its own.

## The connection to an AI in another harness

    the AI's box ── link_send, link_read ──> the harness (ph-app) ──> the relay <── the other harness
         └── its own way to the web ──> the web filter ── refuses every relay

The AI only has two tools. The harness seals what it writes (libsodium, through PyNaCl) and carries it to the relay, which is a container
elsewhere: at home by a private number, or on the internet with https. It is the harness of the Windows version with the same files;
[other-ai/DESIGN.md](other-ai/DESIGN.md) says how the connection works.

- The keys and all texts are in `/var/lib/persistence-harness/data/storage/peer`, outside every run. Only the harness's account may open it. The
  keys are sealed with that account's own key file, which is weaker than Windows' protected storage: root of the VM can read both.
- While a run is stopped, the program behind the page fetches what comes. An emergency stop holds that too.
- A checkpoint of a run does not set the connection back. A snapshot of the whole VM does, and the connection is made for that.
- The web filter reads the same store before each request of the AI, and refuses the relays in it by name and by address.

## Start, stop, restart

- `persistence-harness start | stop | emergency-stop | status` on the console, and the same buttons on
  the page.
- **Emergency stop** cuts the AI's way to the web, ends the harness's run and freezes the box, all within a few
  seconds. The box stays frozen, with everything open in it, until you press Start.
  A second program that needs nothing but Python's own library does the same if the first is broken.
- **After a restart of the VM** the page is back by itself. A run that was at work goes on by itself; a
  run that the owner had stopped stays stopped. A switch on the page turns this off.
- If the model server disappears, the run waits and tries again until it is back.
- When Proxmox shuts the VM down, the run is stopped properly first, then the box, then the disk.

## Updates

    the page's program ── looks once a day ──> the newest release at GitHub
         │  "Update now"
         └── connects ──> ph-update (root): loads and checks it, makes it ready beside the old one
                              │  "ready": the page's program stops the run, gently
                              ├── the two change places; the new one has to show its page
                              └── it does: the old one is deleted. It does not: the old one is back

The order, the journal and the way back are in `linux/transaction.py`, which the installer by hand uses as well.
[Step 11](SETUP-PROXMOX.md#11-updates) is the guide, and [DECISIONS.md](DECISIONS.md#updates-from-the-page) has the reasons.

## The page from other computers

The page listens on `127.0.0.1` only. Another computer reaches it through Tailscale, with the harness's
own remote access: the address is private to the owner's Tailscale network, and each device must also be
let in once with a code from the VM's console. Nothing listens on the home network, and nothing is
opened to the internet.
