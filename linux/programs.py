"""The two programs of the machine that carry a name of their own.

The harness knows each process by its program file and the moment it began, never by a name in a
list. So the AI's computer (guest.py) and the web filter (vm/egress_proxy.py) each run from their own
copy of Python: <machine>/box-linux/ai-computer and <machine>/egress-python/python3. The copies are
made anew before the services start, so that an update of Debian's Python reaches them."""

import filecmp
import os
import pwd
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from linux import paths  # noqa: E402

COPIES = (("box-linux", "ai-computer"), ("egress-python", "python3"))
CERTIFICATES = Path("/etc/ssl/certs/ca-certificates.crt")


def fresh(source: Path, target: Path) -> None:
    if target.is_file() and not target.is_symlink() and filecmp.cmp(source, target, shallow=False):
        return
    part = target.with_name(target.name + ".new")
    part.unlink(missing_ok=True)
    shutil.copyfile(source, part)
    os.chmod(part, 0o755)
    os.replace(part, target)


def into(machine: Path, python: Path) -> None:
    for folder, name in COPIES:
        (machine / folder).mkdir(parents=True, exist_ok=True)
        fresh(python, machine / folder / name)
    fresh(CERTIFICATES, machine / "egress-python" / "cacert.pem")


def main() -> int:
    python = Path(os.path.realpath("/usr/bin/python3"))
    account = pwd.getpwnam(paths.HARNESS)
    # The folder is the harness's own, so its rights are taken on before anything is written there.
    os.setgroups([])
    os.setgid(account.pw_gid)
    os.setuid(account.pw_uid)
    os.umask(0o077)
    for machine in (paths.FIRST.machine, paths.SECOND.machine):
        if machine == paths.FIRST.machine or machine.is_dir():
            into(machine, python)
    return 0


if __name__ == "__main__":
    sys.exit(main())
