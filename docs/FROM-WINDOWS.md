# From the Windows version to this one

What was kept, what was changed and what was left out, and why.

It is built on two histories, both kept whole in this repository: the live Windows version (`38155dc`, pull request
21) and the Mac port (`f58552c`). They were merged in `c890cec`. The connection to AIs in other harnesses, "Link", came later from the
Windows version (`8384ff3`, pull requests 22 and 23), merged with its history and without a conflict. Everything else is the Linux
version.

## In one look

| Part | Windows | Here |
|---|---|---|
| The model | on the PC, or another machine, or the cloud | another machine or the cloud |
| The AI's computer | a virtual machine with its own kernel | a closed box in the same VM, with its own Debian |
| The AI's admin rights | full | `sudo` inside the box, but no kernel, network or device control |
| Screen, mouse, keyboard | through QEMU, 1280 x 800 | through the VM's own screen, 1280 x 800 |
| Seeing the AI's desktop | on the page | on the page, and in Proxmox (SPICE, noVNC) |
| The page | a window on the PC | from your other computers, through Tailscale |
| Starting | you, by the icon | with the VM; a run that was at work goes on |
| Keys | Windows' protected storage | sealed files that only the harness's account can read |

## Kept as it is

These are the same files, so their repairs and tests hold here too:

- The run itself: contexts, notes, memory, archive, recall, journal, messages, files, checkpoints, statistics, health, alerts.
- The page: every page but those named under "Left out".
- The web filter with its limits and its list of what it refuses.
- The supervisor of the AI's computer, its log and its checks, and the way the desktop is used.
- The connection to a model by its address and key, with the test of its context size (pull requests 14 and 17).
- The cloud path, with prices, the daily limit of 5 dollars and the pause at the limit.
- **Training data and lessons** (18 to 21), with the last repair of the Approve button.
- Remote access through Tailscale, with codes, "Allow", and one more account (16).
- The recipe of the AI's desktop, `vm/build/setup.sh`: the same Xfce, Firefox, fonts and account.
- **The connection to an AI in another harness** (22 and 23): the page, the tools, the encryption, the relay and its files. A Linux and a
  Windows version speak with each other as two Windows ones do.

## Changed

- **The hardware layer.** `linux/guest.py` stands where QEMU stood and speaks its language. `linux/rootd.py` is the one small part
  with root's rights. [DESIGN.md](DESIGN.md) has the picture.
- **Who is who.** Windows asks "is this program of the same Windows user?" in many places. Linux asks the kernel for the account
  of a connection (`linux/neighbours.py`) and of a folder (`linux/private.py`).
- **Training data and lessons on your other computers.** On Windows they are for the PC only. Nobody sits at this VM: its screen is
  the AI's. So here the devices that you let in may make and download them. View-only links still may not.
- **The second computer of a pair** is a second box in the same VM, made ready without a question. On Windows it is a second virtual machine
  that you have to agree to. [DECISIONS.md](DECISIONS.md#two-models-in-one-run) says why.
- **After a restart** a run goes on by itself (`linux/again.py`). On Windows you press Start.
- **Quit** became **Restart the program**, because the page has to be there again without you.
- **Emergency stop** goes in the same order as on Windows: marks, the way to the web, the run, the AI's computer. The kernel freezes
  the whole box in one step (4 thousandths of a second in the test). There is a second one, `linux/emergency.py`, that needs nothing of
  the harness.
- **What the AI is told about its computer** (`descriptions/`): that it is a Debian in a container that shares the kernel, and what
  does not work there. Telling it that it had a whole virtual machine would not be true.
- **The page's words.** "PC", "Windows", "icon beside the clock" are put right as the page is handed out (`linux/words.py`). The files
  stay the same as on Windows, so a later repair there can be merged here.
- **Python 3.13** from Debian instead of 3.14.
- **Its folders** follow Linux: the program in `/opt/persistence-harness`, everything of yours in `/var/lib/persistence-harness`.

- **The way to the relay.** The web filter refuses the AI's computer every relay that the harness knows (`vm/relay_wall.py`), because one on
  the internet would otherwise be a public address like any other.
- **An update that breaks off** leaves the version from before whole and starts it again (`linux/transaction.py`).
- **Updates.** On Windows the program's window looks, loads and proves a signed installer. Here the page's program looks and root's own
  service does the rest (`linux/updates_here.py`, `linux/updater.py`). The page and its button are the same files. The run goes
  on by itself afterwards.
- **The number of the version** is the Linux version's own: `1.2.1-1` is the first one made from Windows version 1.2.1
  (`linux/release.json`). Raise it for each release. After a merge of a newer Windows version it begins with that number and `-1`.

## For Windows and Mac: what was found in Link here

The first four are commits that touch only shared files and their tests, so they can be taken over as they are (`git cherry-pick -x`). For the
last, take `vm/relay_wall.py` and the lines about relays in `vm/egress_proxy.py` as they are now. That wall was tried on Linux only.

| What was wrong | Repaired in |
|---|---|
| After a backup or a snapshot of the whole PC or VM was put back, the numbers of the messages started again where the backup stood. The other side threw the new texts away as known ones and confirmed them, so the page said "Delivered" for texts that nobody got. | `d250c2e` |
| When the connection was ended right after a text was sent, the sender's page said "Not delivered" although it could have arrived, and on the other side a text that the AI had not got went on "waiting" for ever. | `a756ea6` |
| When both owners disconnected before either side had heard of the other, the second one never gave its place at the relay back. It stayed for 90 days and counted among the 50 connections that a relay takes. | `2744b99` |
| When one owner disconnected while the other harness had something to send, even only a confirmation, the relay refused that, and the harness stopped before it looked for the other side's last word. Its page showed the connection with an error for up to seven days, and no new one could be made for that run without ending it by hand. | `9f8697b` |
| The AI's computer could open a relay that is on the internet. It could do nothing there without a key, but only the harness is meant to reach it. The filter finds the store of the connections by itself, through the place file, so nothing else has to change. | `6a27e7d` |

## Five faults that the Mac version found, and how they stood here

The Mac version listed them in its own `docs/FROM-WINDOWS.md`. **All five were real here too.** Each has a test that failed before its
repair (`tests/test_shared_faults.py`).

| What was wrong | Here | For Windows and Mac |
|---|---|---|
| Deleting a run gave a file write permission where that failed. This followed a link, so it could change a file outside the run. | `ffb95b8`, the Mac's repair | Nothing: on Windows it stays as it was. |
| A folder for backups could not be chosen, and the backups of a lost run were not found, because a path with a drive letter was asked for. | `1ef4582`, the Mac's repair and the words for a VM | Nothing. |
| A connection that must be cut hard ended softly, because its two numbers were in Windows' form. | `1227eff`, the Mac's repair | Nothing. |
| The AI's commands could open the server of their own model when that stands on the internet. | `f3a04a4`. Stop and Start know the web filter by its exact arguments (`_serving_proxy` in `harness/power.py`), so the Mac's `--model-host` would break them. The filter reads the address itself: from the record of the machine's last start, and from that run's `life.toml`. | Nothing. Windows repaired it in `b74396b` in nearly the same way: there the record itself holds the address. When that version is merged here, one of the two is enough. |
| The page's server asked for the computer's own name before it answered. | `cf00cd3`, the Mac's repair | Nothing. Windows has it since `b74396b`. |

Found beside them:

| What was wrong | Repaired in | For whom |
|---|---|---|
| A run could be deleted for good while another run still used a file in its folder. The look for that counted only paths with a drive letter. | `ffb95b8`, `refusal()` in `harness/run_removal.py` | **The Mac has it too.** Windows does not. |
| A website with several addresses was closed to the AI when the first one did not answer: only that one was tried, for 15 seconds. Now up to three are tried, each one checked, logged and counted like a connection of its own, and the one that answers comes first from then on. The tests found it with www.debian.org, one of whose machines was down. | `7b9765d`, `open()` in `vm/egress_proxy.py` with `tests/test_web_filter.py` | **Windows has it too,** and the Mac where it uses this filter. |
| After going back to a checkpoint, and after saving one of a stopped run, the page could show old or mixed entries, or "database disk image is malformed". Both opened the run's archive as a plain file while the page had it open, and closing that takes away SQLite's locks. | `9084d2e`. Going back: the Mac's repair (`a4be2b4`) with its second guard in `ui/db.py`. Saving: `_copy_apart()` in `scripts/checkpoint.py`, with `tests/test_open_archive.py` | **The Mac needs the second half.** Windows has other locks and is not touched. |
| After a restart with other numbers for the disks the page opened no run ("The registered storage roots have changed"). The runs were whole. | In the commit "Runs are known again when the disks get other numbers": the Mac's repair (`46ad5b9`, `ea20ea7`), with more to it. On Linux the moment a file was made is asked from the system, because Python does not tell it. The old numbers are found for Linux's kinds of disks, also for a run whose disk is connected only later. `tests/test_after_a_restart.py`, `tests/linux_vm/restart.py`. | **For the Mac one half is missing:** planned messages and the plan of backup checks (`_key()` in `harness/owner_automation.py`) and the record of commands (`harness/world/runs.py`) are bound to the old form too, so they count as another run's after the repair. `_renew()` and `_own_before()` here bring them along. Windows needs nothing. |

## Taken over since then, one by one

| Windows commit | What it brings |
|---|---|
| `243b257` | While a connection to another AI is open and no text waits, the time line of the AI says so, and its tool says that a text only ever comes as the tool's result. |
| `8a422fd` (1.3.0, with Brice Hoehn's `bd4df46`) | Two models in one run, the clock and the messages of 1.3.0, and Link beside a pair. Merged with its history. New for Linux: the second computer (`linux/computers.py`), because the Windows way loads and builds a second virtual machine. |
| `478e07b` | The page of the other AI says what to change when it refuses something. A name may hold the word "harness" beside another word. A relay's address without its port gets the hint that the port is missing. |

## Left out

| What | Why |
|---|---|
| Night mode (4) | You asked for it. It is about sharing one graphics card with games. |
| Engines and model files on this machine (3, 6, 7, 12, 13): llama.cpp, Strata, NemoChonk, "Add your own model" | The model runs elsewhere. The VM has no graphics card. |
| "Add from Strata" on the same PC | Use "Add by address" with the other computer's address. |
| ChatGPT plan and Claude Code sign-in | Both open a browser on the program's own computer. Use a key. |
| Dictation | Its speech program is made for Windows, so the page has no microphone here. Your own keyboard's dictation works in the page. |
| The window, the taskbar button, the icon (8 to 11, 15) | There is no desktop of yours in the VM. |
| "Keep the PC awake" | A VM does not go to sleep. |
| The installers for Windows and Mac with their signatures, and their workflows | This version has its own way for updates. |
| The setup pages | `install.sh` does all of it. |
| The checks for QEMU crashes under Windows (parts of 1 and 5) | There is no QEMU inside. |

## What had to be repaired on Windows, and how it stands here

Every merged change was read for what it says about real use:

- **Windows' hypervisor crashed the AI's machine** (part of 1). Cannot happen here in that form: nothing is virtualised inside the VM.
- **Night mode stopped its own run** (4). Left out.
- **Servers that name their context size differently, such as oMLX and vLLM** (17). The repair is in, and the made-up server of the
  tests names its size.
- **A model server on another PC** (14). This is the normal case here, and it is tested with a made-up server outside the VM.
- **A blank page for another Tailscale account** (16). The repair is in, and tested. The account is named on the console here.
- **Lost clicks on Approve** (21), **Details closing by themselves** (7). In the page's own files, which are the same.
- **Copies of Strata that vanished with its updates** (13). Does not apply.

## From the Mac port

Used: `harness/unix_runtime.py` (files, locks, sealed keys, processes, time since start), and the many places where the Mac port already
asked "is this Windows?". **Not used:** its sandbox for commands (`harness/sandbox_*.py`). It gives the AI no desktop, no admin rights and no
computer of its own, and it rests on a Mac program. **Not used:** its scripts in `macos/`. They stay in the repository, untouched.

## The tests that came along

Thirteen of the nineteen test files apply and pass, on Debian's own Python, among them all seven of Link. The other six are for parts that are left out: the crash detection of
QEMU under Windows, the choice of a local engine, NemoChonk, Windows' folder dialog, and night mode (two files). They stay in the repository,
unchanged, and are not counted here. `python3 tests/linux_vm/units.py` runs those that apply, with the new ones.

Two tests said "training data is refused to every other device". They still do, for Windows. A new test beside each says what holds here.
