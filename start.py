"""Text the PC and a new Grok starts.

An allowed text that begins with the trigger opens a new Grok in the folder
from config. An already-open Grok is left alone. The text is not a shell
command. Numbers and addresses stay in config.json.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
STATE_DIR = APP_DIR / "state"
CONFIG_PATH = APP_DIR / "config.json"
SEEN_PATH = STATE_DIR / "seen.txt"
SEEDED_PATH = STATE_DIR / "seeded"
PID_PATH = STATE_DIR / "running.pid"
EXAMPLE_NUMBER = "15555550100"
EXAMPLE_WIFI = "192.0.2.20"
MAX_TASK = 500


def default_config() -> dict:
    return {
        "phone_wifi": "",
        "contacts": [],
        "trigger": "build",
        "project_dir": "",
        "grok_command": "grok",
        "poll_seconds": 20,
    }


def load_config() -> dict:
    cfg = default_config()
    if CONFIG_PATH.exists():
        import json

        stored = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if not isinstance(stored, dict):
            raise SystemExit("config.json must be an object")
        cfg.update(stored)
    if not isinstance(cfg.get("contacts"), list):
        cfg["contacts"] = []
    return cfg


def write_config_updates(path: Path, updates: dict) -> None:
    import json

    current = {}
    if path.exists():
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            current = loaded
    current.update(updates)
    path.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")


def digits_only(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())


def resolve_contact(contacts: list, raw: str) -> dict | None:
    import re

    key = re.sub(r"[^a-z]", "", (raw or "").lower())
    nums = digits_only(raw or "")
    for contact in contacts:
        if not isinstance(contact, dict):
            continue
        name = str(contact.get("name") or "")
        number = digits_only(str(contact.get("number") or ""))
        name_key = re.sub(r"[^a-z]", "", name.lower())
        if key and name_key and key == name_key:
            return contact
        if len(nums) >= 10 and len(number) >= 10 and nums[-10:] == number[-10:]:
            return contact
    return None


def task_from_body(body: str, trigger: str) -> str | None:
    text = " ".join((body or "").split())
    prefix = (trigger or "").strip().lower()
    if not text or not prefix:
        return None
    head, _, rest = text.partition(" ")
    word = head[:-1] if head.endswith(":") else head
    if word.lower() != prefix:
        return None
    task = rest.strip()
    if not task or len(task) > MAX_TASK:
        return None
    return task


def parse_sms_rows(text: str) -> list[dict]:
    rows = []
    for line in (text or "").splitlines():
        if "_id=" not in line or ", address=" not in line or ", body=" not in line:
            continue
        after_id = line.split("_id=", 1)[1]
        id_part, _, after_address = after_id.partition(", address=")
        address, sep, body = after_address.partition(", body=")
        if sep != ", body=" or not id_part.strip():
            continue
        rows.append({"id": id_part.strip(), "address": address.strip(), "body": body.strip()})
    return rows


def pick_starts(rows: list, seen_ids, contacts: list, trigger: str) -> list[dict]:
    seen = {str(item) for item in seen_ids}
    found = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        row_id = str(row.get("id") or "")
        if not row_id or row_id in seen:
            continue
        contact = resolve_contact(contacts, str(row.get("address") or ""))
        if contact is None:
            continue
        task = task_from_body(str(row.get("body") or ""), trigger)
        if task is None:
            continue
        found.append({"id": row_id, "task": task, "name": str(contact.get("name") or "")})
    return found


def plan_scan(rows: list, seen_ids, contacts: list, trigger: str, seeded: bool, busy: bool) -> dict:
    ids = [str(row.get("id")) for row in rows if isinstance(row, dict) and str(row.get("id") or "")]
    if not seeded:
        return {"status": "seed", "start": None, "remember": ids}
    starts = pick_starts(rows, seen_ids, contacts, trigger)
    seen = {str(item) for item in seen_ids}
    start_ids = {item["id"] for item in starts}
    remember = [row_id for row_id in ids if row_id not in seen and row_id not in start_ids]
    if not starts:
        return {"status": "idle", "start": None, "remember": remember}
    if busy:
        return {"status": "busy", "start": None, "remember": remember}
    return {"status": "start", "start": starts[0], "remember": remember}


def grok_argv(grok: str, project_dir: str, task: str) -> list[str]:
    return [grok, "--cwd", project_dir, "--no-alt-screen", task]


def setup_lines(facts: dict) -> list[str]:
    lines = ["STATUS python ok"]
    if not facts.get("adb"):
        return lines + [
            "STATUS adb missing",
            "NEED_USER adb",
            "ASK Platform tools did not install. Ask the user to approve the installer, then run py -3 start.py setup again.",
            "STOP",
        ]
    lines.append("STATUS adb ok")
    state = facts.get("device") or "none"
    lines.append("STATUS phone " + state)
    if state == "unauthorized":
        return lines + [
            "NEED_USER usb_allow",
            "ASK Tell the user to tap Allow on the phone's USB debugging prompt, then run py -3 start.py setup again.",
            "STOP",
        ]
    if state != "device":
        return lines + [
            "NEED_USER usb",
            "ASK Tell the user to plug the phone in, turn on Developer options, and turn on USB debugging. Then run py -3 start.py setup again.",
            "STOP",
        ]
    if not facts.get("phone_wifi"):
        return lines + [
            "NEED_USER phone_wifi",
            f"ASK Ask once for the phone's Wi-Fi address, like {EXAMPLE_WIFI}. Then run py -3 start.py setup --phone-wifi ADDRESS",
            "STOP",
        ]
    lines.append("STATUS phone_wifi ok")
    if int(facts.get("contacts") or 0) < 1:
        return lines + [
            "NEED_USER contact",
            f"ASK Ask for one person who may start a build: a name and a phone number. Then run py -3 start.py setup --contact Name={EXAMPLE_NUMBER}",
            "STOP",
        ]
    lines.append("STATUS contacts " + str(facts["contacts"]))
    if not facts.get("project_dir"):
        return lines + [
            "NEED_USER project_dir",
            "ASK Ask for the folder Grok should work in. Then run py -3 start.py setup --project-dir PATH",
            "STOP",
        ]
    lines.append("STATUS project_dir ok")
    if not facts.get("grok"):
        return lines + [
            "NEED_USER grok",
            "ASK Ask the user to install Grok Build, then open a new terminal and run py -3 start.py setup again.",
            "STOP",
        ]
    lines.append("STATUS grok ok")
    lines += [
        "NEXT py -3 start.py watch",
        'READY A text that starts with "build" from an allowed person opens a new Grok in the chosen folder. USB is needed again after the phone reboots.',
    ]
    return lines


def find_adb() -> str:
    found = shutil.which("adb")
    if found:
        return found
    local = Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Packages"
    if local.is_dir():
        matches = sorted(local.glob("Google.PlatformTools*/platform-tools/adb.exe"))
        if matches:
            return str(matches[0])
    return ""


def find_grok(command: str) -> str:
    command = (command or "grok").strip()
    path = Path(command)
    if path.is_file() and path.suffix.lower() not in {".cmd", ".bat"}:
        return str(path)
    found = shutil.which(command)
    if not found:
        return ""
    resolved = Path(found)
    if resolved.suffix.lower() in {".cmd", ".bat"}:
        exe = resolved.with_suffix(".exe")
        if exe.is_file():
            return str(exe)
        return ""
    return str(resolved)


def adb_devices(adb: str) -> list[tuple[str, str]]:
    proc = subprocess.run(
        [adb, "devices"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    rows = []
    for line in proc.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2:
            rows.append((parts[0], parts[1]))
    return rows


def parse_contact(raw: str) -> dict:
    import re

    if "=" not in (raw or ""):
        raise SystemExit(f"NEED_USER contact\nASK Use Name={EXAMPLE_NUMBER}\nSTOP")
    name, number = raw.split("=", 1)
    number = digits_only(number)
    if not name.strip() or len(number) < 10:
        raise SystemExit("NEED_USER contact\nASK The number needs at least 10 digits.\nSTOP")
    if not re.fullmatch(r"[A-Za-z][A-Za-z ]*", name.strip()):
        raise SystemExit("NEED_USER contact\nASK Use a name with letters, like Alex.\nSTOP")
    return {"name": name.strip(), "number": number}


def add_contact(raw: str) -> None:
    import re

    contact = parse_contact(raw)
    cfg = load_config()
    name_key = re.sub(r"[^a-z]", "", contact["name"].lower())
    contacts = []
    for item in cfg["contacts"]:
        if not isinstance(item, dict):
            continue
        if re.sub(r"[^a-z]", "", str(item.get("name", "")).lower()) == name_key:
            continue
        contacts.append({"name": item.get("name"), "number": digits_only(str(item.get("number") or ""))})
    contacts.append(contact)
    write_config_updates(CONFIG_PATH, {"contacts": contacts})


def save_phone_wifi(phone_wifi: str) -> str:
    import re

    if not re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?", phone_wifi or ""):
        raise SystemExit(f"NEED_USER phone_wifi\nASK Use an address like {EXAMPLE_WIFI}\nSTOP")
    if ":" not in phone_wifi:
        phone_wifi += ":5555"
    write_config_updates(CONFIG_PATH, {"phone_wifi": phone_wifi})
    return phone_wifi


def save_project_dir(raw: str) -> None:
    path = Path(raw or "")
    if not path.is_dir():
        raise SystemExit("NEED_USER project_dir\nASK That folder does not exist. Give the folder Grok should work in.\nSTOP")
    write_config_updates(CONFIG_PATH, {"project_dir": str(path)})


def save_trigger(raw: str) -> None:
    word = (raw or "").strip()
    if not word.isalpha() or len(word) > 20:
        raise SystemExit("NEED_USER trigger\nASK Use one word, like build.\nSTOP")
    write_config_updates(CONFIG_PATH, {"trigger": word.lower()})


def learn_wifi(adb: str, serial: str) -> str:
    import re

    subprocess.run([adb, "-s", serial, "tcpip", "5555"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    proc = subprocess.run(
        [adb, "-s", serial, "shell", "ip", "-4", "addr", "show", "wlan0"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    match = re.search(r"inet (\d{1,3}(?:\.\d{1,3}){3})/", proc.stdout)
    if not match:
        return ""
    target = match.group(1) + ":5555"
    subprocess.run([adb, "connect", target], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    return target


def connected_device(adb: str) -> tuple[str, str]:
    subprocess.run([adb, "start-server"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    rows = adb_devices(adb)
    device = "none"
    serial = ""
    for name, state in rows:
        if state == "device" and ":" not in name:
            return "device", name
        if state == "unauthorized":
            device = "unauthorized"
    if device != "device":
        for name, state in rows:
            if state == "device":
                return "device", name
    return device, serial


def run_setup(phone_wifi: str | None, contact: str | None, project_dir: str | None, trigger: str | None) -> int:
    if contact:
        add_contact(contact)
    if phone_wifi:
        save_phone_wifi(phone_wifi)
    if project_dir:
        save_project_dir(project_dir)
    if trigger:
        save_trigger(trigger)
    cfg = load_config()
    adb = find_adb()
    if not adb:
        subprocess.run(
            ["winget", "install", "--id", "Google.PlatformTools", "-e", "--accept-package-agreements", "--accept-source-agreements"],
            check=False,
        )
        adb = find_adb()
    device = "none"
    serial = ""
    if adb:
        device, serial = connected_device(adb)
    wifi = str(cfg.get("phone_wifi") or "")
    if adb and device == "device" and serial and not wifi:
        learned = learn_wifi(adb, serial)
        if learned:
            write_config_updates(CONFIG_PATH, {"phone_wifi": learned})
            wifi = learned
            cfg = load_config()
    project = str(cfg.get("project_dir") or "")
    if project and not Path(project).is_dir():
        project = ""
    facts = {
        "adb": bool(adb),
        "device": device,
        "phone_wifi": wifi,
        "contacts": len(cfg.get("contacts") or []),
        "project_dir": project,
        "grok": bool(find_grok(str(cfg.get("grok_command") or "grok"))),
    }
    lines = setup_lines(facts)
    for line in lines:
        print(line, flush=True)
    return 0 if any(line.startswith("READY") for line in lines) else 2


def load_seen() -> set[str]:
    if not SEEN_PATH.exists():
        return set()
    return {line.strip() for line in SEEN_PATH.read_text(encoding="utf-8").splitlines() if line.strip()}


def remember(ids: list[str]) -> None:
    if not ids:
        return
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    existing = load_seen()
    with SEEN_PATH.open("a", encoding="utf-8") as handle:
        for row_id in ids:
            if row_id and row_id not in existing:
                handle.write(row_id + "\n")
                existing.add(row_id)


def process_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        return True
    proc = subprocess.run(
        ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return f'"{pid}"' in proc.stdout


def grok_busy() -> bool:
    if not PID_PATH.exists():
        return False
    raw = PID_PATH.read_text(encoding="utf-8").strip()
    if not raw.isdigit():
        return False
    return process_alive(int(raw))


def inbox_argv(adb: str, serial: str) -> list[str]:
    return [
        adb,
        "-s",
        serial,
        "shell",
        "content",
        "query",
        "--uri",
        "content://sms/inbox",
        "--projection",
        "_id:address:body",
        "--sort",
        "date DESC",
    ]


def choose_serial(adb: str, wifi: str) -> str:
    if wifi:
        subprocess.run([adb, "connect", wifi], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    rows = adb_devices(adb)
    for name, state in rows:
        if state == "device" and wifi and name == wifi:
            return name
    for name, state in rows:
        if state == "device":
            return name
    raise RuntimeError("the phone is not connected")


def read_inbox(adb: str, serial: str) -> str:
    proc = subprocess.run(
        inbox_argv(adb, serial),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError("the phone is not connected")
    return proc.stdout


def launch_grok(grok: str, project_dir: str, task: str) -> int:
    flags = 0
    if os.name == "nt":
        flags = subprocess.CREATE_NEW_CONSOLE | subprocess.CREATE_NEW_PROCESS_GROUP
    proc = subprocess.Popen(grok_argv(grok, project_dir, task), cwd=project_dir, creationflags=flags)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    PID_PATH.write_text(str(proc.pid) + "\n", encoding="utf-8")
    return proc.pid


def require_ready(cfg: dict) -> tuple[str, str, str]:
    adb = find_adb()
    if not adb:
        raise SystemExit("NEED_USER adb\nASK Run py -3 start.py setup\nSTOP")
    if len(cfg.get("contacts") or []) < 1:
        raise SystemExit(f"NEED_USER contact\nASK Run py -3 start.py setup --contact Name={EXAMPLE_NUMBER}\nSTOP")
    project = str(cfg.get("project_dir") or "")
    if not project or not Path(project).is_dir():
        raise SystemExit("NEED_USER project_dir\nASK Run py -3 start.py setup --project-dir PATH\nSTOP")
    grok = find_grok(str(cfg.get("grok_command") or "grok"))
    if not grok:
        raise SystemExit("NEED_USER grok\nASK Install Grok Build, then run py -3 start.py setup again.\nSTOP")
    return adb, project, grok


def handle_inbox(text: str, cfg: dict, grok: str, project: str) -> str:
    rows = parse_sms_rows(text)
    plan = plan_scan(
        rows,
        load_seen(),
        cfg.get("contacts") or [],
        str(cfg.get("trigger") or "build"),
        SEEDED_PATH.exists(),
        grok_busy(),
    )
    remember(plan["remember"])
    if plan["status"] == "seed":
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        SEEDED_PATH.write_text("ok\n", encoding="utf-8")
        print("watching for a new text", flush=True)
        return "seed"
    if plan["status"] == "busy":
        print("busy", flush=True)
        return "busy"
    if plan["status"] != "start" or not plan["start"]:
        return "idle"
    item = plan["start"]
    launch_grok(grok, project, item["task"])
    remember([item["id"]])
    print("started " + item["task"], flush=True)
    return "start"


def scan(cfg: dict, adb: str, project: str, grok: str) -> str:
    serial = choose_serial(adb, str(cfg.get("phone_wifi") or ""))
    return handle_inbox(read_inbox(adb, serial), cfg, grok, project)


def poll_seconds(cfg: dict) -> int:
    try:
        value = int(cfg.get("poll_seconds") or 20)
    except (TypeError, ValueError):
        return 20
    if value < 5 or value > 300:
        return 20
    return value


def once() -> int:
    cfg = load_config()
    adb, project, grok = require_ready(cfg)
    try:
        scan(cfg, adb, project, grok)
    except RuntimeError:
        print("the phone is not connected", flush=True)
        return 1
    return 0


def watch() -> int:
    cfg = load_config()
    adb, project, grok = require_ready(cfg)
    delay = poll_seconds(cfg)
    while True:
        try:
            scan(cfg, adb, project, grok)
        except RuntimeError:
            print("the phone is not connected", flush=True)
        time.sleep(delay)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Text your computer and it starts a Grok build.")
    parser.add_argument("command", choices=("setup", "watch", "once"))
    parser.add_argument("--phone-wifi", help=f"phone address on the same Wi-Fi, like {EXAMPLE_WIFI}")
    parser.add_argument("--contact", help=f"person who may start a build, like Alex={EXAMPLE_NUMBER}")
    parser.add_argument("--project-dir", help="folder the new Grok should work in")
    parser.add_argument("--trigger", help="first word of the text, default build")
    args = parser.parse_args(argv)
    if args.command == "setup":
        return run_setup(args.phone_wifi, args.contact, args.project_dir, args.trigger)
    if args.command == "once":
        return once()
    watch()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(0)
