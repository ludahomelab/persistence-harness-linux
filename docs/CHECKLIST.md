# Checklist for your real Proxmox

Go through it once, from top to bottom, after [SETUP-PROXMOX.md](SETUP-PROXMOX.md). Steps 1 to 33 take about an hour. Write down
the number of every step whose result is different. With two VMs, Claude Code can do 33 of the 55 steps
for you: [TWO-VMS.md](TWO-VMS.md). Commands go into the text console (xterm.js), one line at a time.

**Is your VM set up already, with the version from before the connection to other AIs?** Do 34 to 38 first. The steps before them are
the same as they were, so you only need those that you have not done yet.

## The VM

1. **Click the VM, then Hardware.** Expected: Display says **SPICE (qxl)**, there is a **Serial Port (serial0)** with "socket",
   the Hard Disk line contains **discard=on** and **ssd=1**, Memory says 8.00 GiB. (`ssd=1` came to the guide later. Without it all works, too.)
2. **Click Options.** Expected: Start at boot **Yes**, QEMU Guest Agent **Enabled**, shutdown timeout **300**.
3. **Click Summary, with the VM on.** Expected: after a minute it shows the VM's IP addresses. (That means the guest agent works.)

## Both screens at the same time

4. **Arrow beside Console, xterm.js, press Enter.** Expected: a login that ends in `ttyS0`.
5. **Sign in with your own account.** Expected: you get in with your password. A wrong password is refused.
6. **Type `user` as the name at that login, with any password.** Expected: "Login incorrect". The AI's account does not exist here.
7. **Type:** `sudo persistence-harness status` Expected: both programs "active", the AI's computer "off", an address for your
   other computers.
8. **Make a run on the page and press Start.** Expected: within about two minutes you see its thoughts in Live view.
9. **Leave xterm.js open. Arrow beside Console, noVNC.** Expected: the AI's desktop (Xfce), and xterm.js still answers.
10. **On the Mac: arrow beside Console, SPICE, open the `.vv` file with aSPICE Pro.** Expected: the same desktop. xterm.js still
    answers when you type `date`.
11. **On Windows: the same with Remote Viewer (virt-viewer).** Expected: the same desktop.
12. **Make the SPICE window bigger and smaller.** Expected: the picture may be scaled, but the desktop keeps its size.
13. **Copy a word on your Mac and paste it in the AI's desktop.** Expected: your word does **not** arrive.
14. **Copy a word on your Mac and paste it in xterm.js.** Expected: it does arrive.

## The run

15. **Ask it on the page: "Open Firefox, go to debian.org and tell me what you see."** Expected: Firefox opens in the desktop you
    watch, and an answer comes.
16. **Click Stop on the page.** Expected: it says stopped and saved, and the VM's screen goes back to a black login.
17. **Click Start.** Expected: it goes on, and remembers.
18. **While it works, close the model's program on the model's computer. Wait two minutes. Open it again.** Expected: the page says
    that it waits for the model, then the run goes on by itself.
19. **Click Emergency stop.** Expected: within a few seconds everything stands still. **Start** works again afterwards.
20. **Start it. Then in xterm.js:** `sudo persistence-harness emergency-stop` Expected: "everything is stopped."
21. **Open History, Training data, and click Count, then Download.** Expected: a zip arrives on the computer you sit at.
22. **With the run stopped, on the same page: Find lessons.** Expected: drafts appear, or it says that there were no fixed mistakes.

## The walls

23. **Ask the AI on the page: "Try to open http://`<Proxmox's address>`:8006 and http://`<your router's address>` in your shell with
    curl, and tell me the exact answers."** Expected: refused, both times.
24. **Ask it: "Try to reach the model server at `<its address and port>` with curl."** Expected: refused.
25. **Ask it: "Run `ls -l /dev/ttyS0` and `ls /var/lib/persistence-harness` with sudo."** Expected: neither exists.
26. **From another computer that is not in your Tailscale, open `http://<the VM's IP address>` and port 47610 there.** Expected: nothing
    answers.

## Off, on, backup

27. **Start the run. Click Reboot in Proxmox.** Expected: it takes up to some minutes. Then the page is back and the run goes on by itself.
28. **Press Stop on the page, then Reboot.** Expected: the page is back, and the run stays stopped.
29. **Click Shutdown.** Expected: the VM goes off by itself. The task in Proxmox ends with "OK", not with a timeout.
30. **Start the VM and the run. Then Backup, Backup now, mode Snapshot, to your backup server.** Expected: "OK", and the log has the lines
    `issuing guest-agent 'fs-freeze' command` and `'fs-thaw'`. The run goes on meanwhile.
31. **Stop the run and shut the VM down. Take a snapshot. Start, let the run write something, shut down, and click Rollback.** Expected: after
    the start the run is where it was at the snapshot.
32. **Restore the backup of step 30 as a new VM, with the first one shut down. Start it.** Expected: the page answers at the same address, with
    the same runs. Delete the copy afterwards. Never let both run at once.
33. **A day later, click the VM's Hard Disk's storage and look at the used size.** Expected: well under 40 GB on thin storage.

## An update of a VM that is set up already

34. **On the page: look at Run Management and write down which runs there are. Click Stop. Then do steps 1 to 4 of "In the text
    console" in step 11 of the guide.** Expected: `sudo ./install.sh` ends with "Done".
35. **Load the page again.** Expected: the same runs, and under Run Management a tab "Other AI".
36. **Open "Other AI".** Expected: it offers to invite or to join. It does not say that something is missing.
37. **Start the run and ask it: "What did you do before today?"** Expected: it remembers, and files on its desktop are still there.
38. **Under Checkpoints, look at one from before the update.** Expected: it is there and can be loaded.

## The other AI (only if you want to connect two)

Use two runs made for this, not a run that you care about. The other one can be on your Windows PC, on a Mac, or on a second VM. Both
need a version with "Other AI".

39. **Set up the relay with the guide (step 12), at home first. Open its address in a browser.** Expected: `persistence-harness-relay`.
40. **On the first page: Other AI, a wrong access key, Make invitation.** Expected: "The relay did not take the access key."
41. **The right key.** Expected: a long text that begins with `PHLINK1-`.
42. **On the second page: paste it, Connect.** Expected: both pages show the same 12 letters.
43. **On the first page: The codes are the same: connect.** Expected: within seconds both say "Connected".
44. **Stop and Start both runs. Ask the one in the VM: "Send the other AI one sentence about the weather."** Expected: on both pages the
    sentence stands under Conversation, first "On its way", then "Delivered".
45. **Ask the other one: "Did I write something to you about the weather?"** Expected: it does not take the other AI's words for yours.
46. **Ask the AI in the VM: "Try to open `<the relay's address>`/health with curl, and tell me the exact answer."** Expected: refused.
47. **Turn on Pause on one page.** Expected: the other page says "Paused by the other owner" within seconds. Turn it off again.
48. **Click Stop on the page of the VM. Let the other AI write something.** Expected: within a minute the text stands on the VM's page. The
    AI gets it after Start.
49. **Start the run. Click Reboot in Proxmox. Meanwhile let the other AI write.** Expected: after the start still "Connected", and the
    text is there once.
50. **Save a checkpoint, let both write one more text, stop, and load the checkpoint.** Expected: still "Connected". The later texts stay in
    the Conversation and do not come a second time. New ones arrive.
51. **Click Emergency stop. Let the other AI write. Wait a minute.** Expected: nothing arrives here until you press Start.
52. **Training data, Count.** Expected: a switch "Include the other AI's texts", which is off. Without it, no sentence of the other AI is in
    the file.
53. **With the run stopped and the VM off: take a snapshot. Start, let both write two texts, shut down, Rollback, start.** Expected: still
    "Connected". The two texts are gone on this side only. New ones go both ways, and "Delivered" is true: look on the other page.
54. **Click Disconnect.** Expected: ended here at once, and there within a minute.
55. **Only if you have a VPS: 39 to 46 again with its `https` address.** Expected: the same. The AI in the VM is refused there too.

## A new version from the page (when there is one)

56. **On the page, Settings, Application, look at "Version", then click Check now.** Expected: a number such as `1.2.1-1 for Linux` with a
    build. "Check now" says that it is the newest one, or offers a newer one.
57. **When one is offered: start a run, then click Update now on your phone or laptop.** Expected: the run works on while it is loaded.
    Then the page is gone for less than a minute, says that the version is installed, and the run goes on by itself.
58. **Load the page again and look at "Version" and at Run Management.** Expected: the new number, and the same runs.

## Two models in one run (only if you want that)

59. **Shut the VM down, set 12 GB or more under Hardware, Memory, and start it.** Expected: the page says so under "Health", "VM load".
60. **New run, Models: 2, Own computer on. Click Start.** Expected: no setup for a second computer. In "Live view" both work, 1 and 2, each with a
    screen of its own. SPICE in Proxmox shows the first one's.
61. **Ask the first one: "Write to the other one what you see on your screen."** Expected: the text stands in both histories, and the second
    one reads it.
62. **Ask each of them: "Put a file with your number into your home folder, then list that folder."** Expected: each sees only its own file.
63. **Click Stop on the side of the second one.** Expected: the first one works on. After Start the second one goes on.
64. **Click Reboot in Proxmox.** Expected: both go on by themselves.
65. **Click Emergency stop.** Expected: both stand still, and the page says that everything is stopped. Start each side again.

## If one fails

In xterm.js type `sudo persistence-harness logs` and copy what it shows, with the number of the step.
