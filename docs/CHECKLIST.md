# Checklist for your real Proxmox

Go through it once, from top to bottom, after [SETUP-PROXMOX.md](SETUP-PROXMOX.md). It takes about an hour. Write down
the number of every step whose result is different. Commands go into the text console (xterm.js), one line at a time.

## The VM

1. **Click the VM, then Hardware.** Expected: Display says **SPICE (qxl)**, there is a **Serial Port (serial0)** with "socket",
   the Hard Disk line contains **discard=on**, Memory says 8.00 GiB.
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

## If one fails

In xterm.js type `sudo persistence-harness logs` and copy what it shows, with the number of the step.
