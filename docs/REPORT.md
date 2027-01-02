# Report

## Does it work?

**Yes, in one VM, as far as it could be tested without your Proxmox.** The harness, its page and the AI's computer run in one Debian 13 VM, with
no VM inside it. In a real Debian 13 VM with KVM, the harness saw the screen, used the mouse and the keyboard, ran the AI, and kept it away from
itself, from the home network and from the model server. On a real Proxmox it was installed once, by its owner and
by hand: the installation, Tailscale, letting in a second Tailscale account and an update to a newer version worked there. A first run is at
work there. How it goes over days is not known yet.

**Its AI can write to an AI in another harness ("Link"), also to the Windows version.** The feature came from there with its whole history
(`8384ff3`). A VM that was set up before can be updated, and keeps its runs.

**Since version 1.3.0 a run can have two models that write to each other,** each with a computer of its own in the same VM. That comes from Brice Hoehn's
version 1.3.0, by way of the Windows version (`243b257`). The second computer was made for this version.

## What was tested, and where

There are four kinds of proof here, and they are not worth the same:

| Kind | What it is |
|---|---|
| **In a real VM** | A Debian 13 VM made with Debian's own installer, under KVM, with the same screen card (qxl with SPICE), VNC, serial port and disk controller that Proxmox gives a VM. It ran on GitHub's test machines, by `.github/workflows/linux-vm.yml`. The model server was a made-up one, outside the VM, at a private address over plain http. |
| **As a unit** | One part by itself, with made-up data (`tests/linux_vm/units.py`). |
| **Read, not tried** | Taken from the current official pages of Proxmox, Debian, Tailscale and the makers of the viewers. |
| **Never tested** | Says so below. |

### What passed in the real VM

More than 750 checks, all passed in the last round ([the workflow's page](https://github.com/ludahomelab/persistence-harness-linux/actions/workflows/linux-vm.yml)).

| Part | What was shown |
|---|---|
| **Screen control** | Pictures of the 1280 x 800 desktop. Every sign typed arrives as meant. Clicks. Firefox opens and draws a page. The AI's keys cannot switch to your consoles. |
| **A whole run** | Made and started on the page. The first request reached the model after 12 seconds. The AI used its shell with `sudo`, its desktop, the web and its notes, and paused. |
| **Stop and start** | Stop with its computer, and on again with its files. Emergency stop in 3.8 seconds, with the AI's computer frozen, and on again. The second emergency program by itself. All of it on the page and on the console. |
| **The model server goes away** | The run waited, and went on by itself when the server was back. |
| **Its computer** | The AI installed a program with `apt` and restarted its computer, and its files were still there. A checkpoint was saved while it worked, and later the run and its computer went back to it. Three more were saved of the stopped run, and the page went on reading the archive as it is. No program of the harness opened a database of a run as a plain file while it had it open, a power cut included. |
| **Off and on** | A shutdown stops the run gently first, and took 5 seconds. After the start it goes on by itself. After a cut of the power too, with its files. A run that you stopped stays stopped. |
| **Backups on a second disk** | A new disk was refused with the line that opens it to the harness, and could be chosen after that line. The run made its backup there. The disk was taken away, and the page said so. The run was then deleted for good with its folder, found in the backups, brought back, and still knew what the AI had noted. |
| **The model's server on the internet** | A public website stood in for it: open to the AI before, closed by name while the run's settings named it as its model's server, open again after. Other websites stayed open. |
| **An update** | The version from before Link (`9882947`) was installed, and made a run, a file in the AI's computer and a checkpoint. This version was installed over it. All of the run was there, it went on in the same computer, and the old checkpoint could be loaded. While a run was at work the installer refused, and changed nothing. |
| **An update from the page** | From `9dfa407` by hand to this version, then with "Update now" to made-up newer ones, from a made-up GitHub. The page of a second computer offered it, one click there loaded it, stopped the run, installed it, and the run went on by itself with its files: 21 seconds, 4 of them without a page. |
| **An update that goes wrong** | A damaged download, a lost connection and a full disk: the page said so, and the run never noticed. A run that did not end was not cut. A new version that broke off, one that changed a database and then never showed its page, and a power cut in the middle: each time the version from before was back, byte for byte, with its databases, and the run went on. |
| **The disks get other numbers** | Runs made by `9dfa407`, `1.2.1-1` and `1.2.1-2`, each with a checkpoint, a planned message and backups on a second disk. Then that disk was put in front of the first one, and the version from before opened no run any more (`1.2.1-2` did). This version was put in, by hand and with "Update now", and opened them, with everything. So it did after the disks changed places again, and after the whole VM was restored from a copy and its disk connected in another way. The same with the harness's folder on Btrfs. A run whose folder or archive was a copy was refused. A new version that had opened the runs was taken back, and the one from before opened them. |
| **Who can start an update** | The AI found neither the updater nor the page, and a notice that it made up was only text. Another account of the VM and a device that was not let in were refused. The harness's own account can only ask: an address, a version and options that it sent along were ignored, an older version too. |
| **The walls** | 20 attempts by the administrator of the box, all refused: the serial port, the disk, the kernel's modules, settings, log, clock and firewall, a network card, a `/proc` of its own, new accounts, and more. No file, program or folder of the harness is visible from the box. |
| **The network** | The AI reached debian.org. It did not reach the model server, the VM, the router or the VM's own services, neither through the filter nor around it. The filter's own service could not reach them either. |
| **A greedy AI** | A program that took all memory was ended in the box. 9,000 programs started in a row did not hold up the VM. The harness went on. |
| **The consoles** | You sign in on `ttyS0` with your password while SPICE and VNC both show the desktop. The AI's account does not exist there. No clipboard program is in the VM. |
| **A backup** | The guest agent brought both file systems to rest in 0.2 seconds while a run worked, and let them go on. This is what Proxmox asks for in snapshot mode. |
| **Your other computers** | With a made-up Tailscale: the code works once, a wrong one is refused, another account, the public internet and other websites are refused. Training data is made and downloaded from the laptop. |
| **The page** | Opened in a real Firefox: every part of it that has words or settings of its own here, with no fault. |

### Link: what passed, and where

**In the real VM,** with the two relays of this repository in containers beside it, one with plain http and a private number, one with https
and a name. Its certificate was made up and trusted for the test. The other side was the same program's own parts, without a run:

| Part | What was shown |
|---|---|
| **The page** | A wrong access key and a certificate that nobody vouches for are refused in words. Inviting and being invited, the same 12 letters on both sides, nothing open before the yes, an invitation that works once. Looked at in a real Firefox, before and while connected. |
| **Both ways, through a run** | The AI writes with its tool, and the text arrives once. A text that comes ends its pause, and it reads it marked as somebody else's words. While none waits, its time line says so. |
| **The walls** | The harness reaches both relays. The AI's computer reaches neither, in five ways each: through its web filter, around it, by SOCKS, by a tunnel, and straight. For a relay on the internet a public website stood in: open to the AI before it was named as a relay, closed after that by name and by number, while other websites stayed open. |
| **The keys** | Only the harness's account may open their folder, the access key does not stand there as it is, and no answer of the page holds one. |
| **Pause, limits, end** | Known on both sides, and the AI is told. After Disconnect the keys are gone. |
| **Stop, restart, power** | While the run is stopped the page fetches what comes. Still connected after a restart of the program and of the VM. What was sent while the VM was off came once. |
| **Checkpoints** | After loading an older one: still connected, nothing came twice, new texts went both ways. |
| **A snapshot of the whole VM put back** | Still connected, and all new texts really arrived. This failed before a repair, see below. |
| **Emergency stop** | Nothing was fetched or sent while it was in force, and it came after the next start. |
| **Training data** | Without the switch no word of the other AI is in the files, with it they are. |

**With the Windows version:** the Windows version as it is in its own repository (`243b257`, and the older `8384ff3`; and the newer one with this version's `1.2.1-1`) ran on a Windows PC of GitHub's, with its own Python, its page, a run and
the protected storage of Windows. This version ran beside it in a Debian 13 VM on the same PC, and the relay was reached by a private number
([the workflow's page](https://github.com/ludahomelab/persistence-harness-linux/actions/workflows/linux-windows.yml)). Each side invited the
other once. The codes were the same, texts went both ways through a run on each side, one came while the VM's run was stopped, a pause on
Windows was known in the VM, each side ended one connection, and a used invitation was refused. It was one PC and one home network, so it
shows nothing about two homes, the internet or https between the two, and no real model wrote. 33 checks passed there, for each of these three pairs of versions.

**As a unit:** more than 500 tests on Debian's own Python, among them all of Link's own, with relays that lie, copies, changed messages, wrong clocks and floods, and the cloud path: over https with a made-up certificate, the key kept private, plain http to the
internet refused, and a pause at the daily limit. Finding and approving lessons was tested this way only.

**What it needs, as measured:** the VM's disk held 3.6 GB after the installation. While a run works, the harness takes about 2.3 GB of memory (its search model is
most of it), and the AI's idle desktop 0.25 GB. The installation took about 2 minutes there, on a very fast line.

### Two models in one run: what passed in the real VM

With 12 GB of memory in the VM, two made-up models, and a computer for each:

| Part | What was shown |
|---|---|
| **Making it** | One press on the page, no setup for the second computer. Both at work after 18 seconds, each with 4 GB, held to it by the kernel. |
| **Apart** | As administrator in its own computer, neither found a door, a screen, a file or a program of the other or of the harness. Their accounts are different ones outside, and one of the first box may neither stop nor read anything of the second. |
| **Writing to each other** | Both ways, marked as the other's words. It ends a pause. What was written while one side was stopped came after its start. |
| **Two screens** | Keys for the one arrive in its computer only. The page shows both. |
| **Stopping** | One side alone while the other works on, both, and both again on. The emergency stop takes both, cuts both off and freezes both computers. So does the second emergency program. |
| **Off and on** | After three shutdowns in a row and after a power cut both go on by themselves, each with its files. |
| **A checkpoint** | One side was saved while both worked, and went back to it while the other one worked on. |
| **Updates** | A new version that is no good was taken back and a good one went in, by a click on the page while both worked. Each time both went on by themselves. |
| **Beside other runs** | A run with one model works as before. The pair, deleted for good, left nothing of the second computer's disk. |

Not tried: a pair with real models, for days, or with a connection to an AI in another harness for both at the same time in the VM (that is tested as a unit).

### What the tests found, and what was repaired

- The AI's disk lost its last files while it was made. It is now made apart and read back.
- The box could not reach its own web door, so a run waited for ever.
- After an emergency stop by force, the box did not begin again.
- A shutdown of the VM ended the run hard. Then, once it was gentle, it took four minutes, because two parts waited for each other.
- Saving a checkpoint of a run at work ended the run (one line was missing).
- One greedy program slowed the whole box for minutes.

Five more faults were found by the Mac version, and all five were real here: a hard cut of a connection that was soft, a model's server on the
internet that the AI's commands could open, backups in a folder of your choice, the rights of a file outside a run that was deleted, and a start that waited
for the computer's own name. A sixth was found beside them. Then three more: the page could
show old or mixed entries after a checkpoint was loaded, or saved of a stopped run (the archive itself stayed whole in every try), a website of several
machines was closed to the AI when one of them was down, and once in many rounds the AI's screen was not ready in ten seconds after a power cut, so the run did not go on
by itself. The cause was found with 1.3.0, see there. Then one more: after a restart with other numbers for the disks the page opened no run. [FROM-WINDOWS.md](FROM-WINDOWS.md#five-faults-that-the-mac-version-found-and-how-they-stood-here)
lists them with their commits.

With 1.3.0: the tunnel of an AI's computer lived on when its web filter was ended by force, so with two of them the emergency stop said that not everything had
stopped. (Nothing could pass through it any more.) And the page's program did not take up the list of models again after a start.
When the VM went off, the second computer could end before the gentle stop of its run. And once in many starts the AI's screen did not come up at all: systemd
hung up its console for the line that waits for it, in the first moment of the X server, which ended by that. After a restart of the VM the run then did not go on by itself.
Older versions have that too, and there Start on the page helps. It is not done any more (7,500 starts in a row without that fault; with that moment made longer on purpose, the old way failed in 12 of 12 starts and the new one in none), and a screen that does not come up is tried again.

With Link, four faults in Link itself, which came with it from the Windows version, and one gap in the walls around it.
[FROM-WINDOWS.md](FROM-WINDOWS.md#for-windows-and-mac-what-was-found-in-link-here) lists each with its commit.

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
- The VM should have 8 GB of memory, 4 cores and a 40 GB disk. For runs with two models: 12 GB and 64 GB.

Nothing was left for Claude Code to do, so it was not used.

## The installer for Proxmox

[proxmox/harness-vm.sh](../proxmox/harness-vm.sh) was tried on a **real Proxmox VE 9.3**, installed from Proxmox's own ISO, by typing its one line and
answering its boxes as a person does ([the tests](https://github.com/ludahomelab/persistence-harness-linux/actions/workflows/proxmox.yml)). That Proxmox was itself
a VM on GitHub's machines, not a computer of its own.

| Tried there | What was shown |
|---|---|
| **The whole harness** | From one line to a VM with everything in it, in 15 minutes on that slow Proxmox, with about 4 GB of real space. In it a whole run through the page with a made-up model: the AI's own computer, its web access through the filter, Stop, Start, both ways of the emergency stop. The AI's desktop is on the SPICE screen in 1280 x 800. The VM shuts down from Proxmox in seconds, and a disk that was made bigger there is used after a restart. |
| **Empty VMs, one after the other** | Five in a row, on LVM, ZFS (thin and not), Btrfs and a folder, one of them in a VLAN. Each had its own ID, name, network card and machine id. The text console took the chosen name and password, and `sudo` asked for it. The snapshot `clean` was there, and going back to it worked. LVM without thin disks has no snapshots, and the script said so. |
| **The settings** | Those of the guide, SSD emulation too. Debian sees an SSD, and one that takes deleted space back. |
| **The password** | In no file, no log and no command line of Proxmox, neither as typed nor scrambled. In the VM only where Debian keeps it. |
| **Wrong answers** | Hostnames, IDs, VLAN tags, account names and passwords that cannot work are refused with the reason. So are the ID of another VM, and an ID that has an old disk lying somewhere. |
| **Stopped and failed** | Cancelled at each box, stopped with Ctrl+C at each step, the window closed, no address in the VLAN, a wrong image, Proxmox refusing in the middle, the VM switched off under its hands, two at once with the same ID. Nothing stayed, and the VMs, programs, settings and network of that Proxmox were as before. |
| **While the harness installs** | Without internet it offers to go on where it was. When the window is closed, the installation goes on in the VM. |

**What the first use on a real Proxmox found.** It stopped after the Proxmox ID with "This Proxmox has no network bridge". The node's name there has
capitals, and the script had asked for it in small letters. The node of the tests was simply called `node`. Repaired on January 1, 2027, and
now the tests run on a node called `PVE-Node1`. Looking for more of that kind led to a test on a Proxmox that looks used, on 9.1 and on 9.3: a cluster whose other node is
off, VM IDs limited to a range, storages that are gone or belong to another node, a bridge made for one VLAN the older way, an SDN network, and an older VM with the same
name. The VMs came out right on both. With too few nodes of the cluster on, the script says so and stops.

**Crashes that belong to the test machines, most likely.** In three of about fifty new VMs, all three on Intel machines of GitHub, a program or Debian's kernel in the
new VM crashed at random. The script stopped and said so each time. A load test of processor, memory and disk on three such machines then found memory that changed by itself on
one of them, and that was in a VM with none of the guide's settings in question (no balloon, no discard, no iothread, a plain processor type). With the guide's settings it found
nothing. So the settings are not the cause, and a VM in a VM in a VM probably is. If a VM on your own Proxmox ever crashes at random, that should be looked into.

**Not tried:** a Proxmox on a computer of its own, Ceph, a network share as the VM's storage, SDN networks over several nodes, a sign-in to Tailscale with a real account
(it was followed up to the address where you sign in), and Proxmox VE 8, which it refuses.

**Would community-scripts.org take it?** Not as it is. New scripts go to their repository for trying out first, have to use their shared parts,
and scripts that are plainly written by an AI and not revised by the one who sends them may be closed unread. It would mean writing it anew in their way, and the
result would install programs on Proxmox and depend on their servers. Nothing was sent to them.

## Never tested

- **Most of Proxmox.** Done there by hand, and it worked: making the VM, the installation, Tailscale, opening the page from a second
  Tailscale account, starting a run, and an update by hand (step 11 of the guide) from about `d49a8e8` to `9dfa407`. Not done there: SPICE, snapshots, going back, backups to your backup server, restoring.
- **"Update now" on the real Proxmox.** In a test VM one click took `1.2.1-2` from the real GitHub into a VM with `1.2.1-1`, in 13 seconds. The run at work was
  stopped for it, went on by itself, and everything was there after a restart of the VM.
- **aSPICE on a Mac and virt-viewer on Windows.** The same SPICE screen was read by another SPICE program.
- **The rest of the real Tailscale:** a phone, a device that is taken out again, a key that ends. In the test machines a made-up one stood in its place.
- **Link between two homes, over the internet, or with a real VPS** and a certificate from Let's Encrypt. And the pages of Unraid, Synology and
  Portainer for the relay.
- **Link with the Mac version.**
- **A backup folder on a network share** (SMB or NFS). Only a second disk of the VM was tried.
- **A real model, in these tests.** Not one on your network and not one in the cloud. No key was used and nothing was paid. The first run on the real Proxmox has one, but
  nothing was measured there.
- **Long runs.** The longest test run took minutes, not days.
- **An attack on the kernel.** The walls were tried with the means that an administrator in the box has, not with known or unknown holes.
- **Moving the VM** to another node while it runs.

[CHECKLIST.md](CHECKLIST.md) goes through most of these on your own machine.
