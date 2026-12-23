"""FOSSBot SH1106 status screen and physical Wi-Fi menu."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
import string
import subprocess
import time

from pinmap import I2C_BUS, SSD1306_ADDR

CHARACTERS = string.ascii_letters + string.digits + string.punctuation + " "
DEBOUNCE = 0.05
DELETE_HOLD = 0.7


def nm_fields(line):
    """Split nmcli's escaped colon-separated output."""
    fields = [""]
    escaped = False
    for char in line:
        if escaped:
            fields[-1] += char
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == ":":
            fields.append("")
        else:
            fields[-1] += char
    return fields


def nmcli(*args, wait=8, password=None):
    command = ["nmcli", "--wait", str(wait), "--terse", "--escape", "yes"]
    if password is not None:
        command.append("--ask")
    try:
        result = subprocess.run(
            command + list(args), input=None if password is None else password + "\n",
            text=True, capture_output=True, timeout=wait + 3,
            env={**os.environ, "LC_ALL": "C"},
        )
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError("Wi-Fi unavailable") from None
    if result.returncode:
        # Never show nmcli output from a password prompt.
        raise RuntimeError("Wi-Fi failed")
    return result.stdout.splitlines()


def networks():
    entries = {}
    saved = {}
    for line in nmcli("-f", "UUID,TYPE", "connection", "show"):
        uuid, kind = nm_fields(line)
        if kind != "802-11-wireless":
            continue
        profile = nmcli("-g", "802-11-wireless.mode,802-11-wireless.ssid",
                        "connection", "show", "uuid", uuid)
        if len(profile) == 2 and profile[0] in ("", "infrastructure") and profile[1]:
            saved[nm_fields(profile[1])[0]] = uuid
    for line in nmcli("-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list",
                      "ifname", "wlan0", "--rescan", "yes"):
        ssid, signal, security = nm_fields(line)
        if ssid and (ssid not in entries or int(signal) > entries[ssid][1]):
            entries[ssid] = (ssid, int(signal), security not in ("", "--"), saved.get(ssid))
    for ssid, uuid in saved.items():
        entries.setdefault(ssid, (ssid, 0, False, uuid))
    return sorted(entries.values(), key=lambda entry: (-entry[1], entry[0]))


def connect(network, password):
    ssid, _, _, uuid = network
    previous = next((fields[0] for line in nmcli("-f", "UUID,DEVICE", "connection", "show", "--active")
                     if (fields := nm_fields(line))[1] == "wlan0"), None)
    if uuid and uuid == previous:
        return "Already connected"
    try:
        if uuid:
            nmcli("connection", "up", "uuid", uuid, "ifname", "wlan0", wait=25)
        else:
            nmcli("device", "wifi", "connect", ssid, "ifname", "wlan0", wait=25, password=password)
    except RuntimeError:
        if previous:
            try:
                nmcli("connection", "up", "uuid", previous, "ifname", "wlan0", wait=15)
                return "Failed; Wi-Fi restored"
            except RuntimeError:
                pass
        return "Connection failed"
    return "Connected"


def ip_address():
    try:
        result = subprocess.run(["ip", "-j", "-4", "address", "show", "scope", "global"],
                                capture_output=True, text=True, timeout=1, check=True)
        devices = sorted(json.loads(result.stdout), key=lambda entry: entry["ifname"] != "wlan0")
        for device in devices:
            if device["ifname"].startswith(("wlan", "wl", "eth", "en")) and device["addr_info"]:
                return device["addr_info"][0]["local"]
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return "No network IP"


class Panel:
    def __init__(self, display, snapshot, network_change_allowed, join, battery_scale):
        self.display = display
        self.snapshot = snapshot
        self.network_change_allowed = network_change_allowed
        self.join = join
        self.battery_scale = battery_scale
        self.page = "home"
        self.entries = []
        self.index = 0
        self.selected = None
        self.password = ""
        self.character = 0
        self.message = ""
        self.last_mask = self.stable_mask = snapshot()[0]
        self.changed_at = time.monotonic()
        self.select_at = None
        self.repeat_at = 0
        self.battery_samples = deque(maxlen=10)
        self.ip = "Checking network"
        self.next_ip = self.next_battery = 0
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.work = None

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)

    def start(self, page, job, *args):
        self.page = page
        self.work = self.pool.submit(job, *args)

    def input(self, mask, now):
        if mask != self.last_mask:
            self.last_mask = mask
            self.changed_at = now
        if mask != self.stable_mask and now - self.changed_at >= DEBOUNCE:
            before, self.stable_mask = self.stable_mask, mask
            self.repeat_at = now + .35
            if before == 4 and mask == 0 and self.page == "password" and self.select_at is not None:
                if now - self.select_at >= DELETE_HOLD:
                    self.password = self.password[:-1]
                elif len(self.password) < 63:
                    self.password += CHARACTERS[self.character]
                self.select_at = None
            if mask in (1, 2, 4, 8) and before == 0:
                self.press(mask, now)
        elif self.stable_mask in (1, 2) and mask == self.stable_mask and now >= self.repeat_at:
            self.repeat_at = now + .12
            self.scroll(mask)

    def scroll(self, button):
        step = -1 if button == 1 else 1
        if self.page == "list" and self.entries:
            self.index = (self.index + step) % len(self.entries)
        elif self.page == "password":
            self.character = (self.character - step) % len(CHARACTERS)

    def press(self, button, now):
        if button in (1, 2):
            self.scroll(button)
        elif self.page == "home" and button == 4:
            if not self.network_change_allowed():
                self.page, self.message = "message", "Disable drive first"
            else:
                self.start("scan", networks)
        elif self.page == "list" and button == 4 and self.entries:
            self.selected = self.entries[self.index]
            self.password, self.character = "", 0
            self.page = "password" if self.selected[2] and not self.selected[3] else "confirm"
        elif self.page == "password":
            if button == 4:
                self.select_at = now
            elif button == 8:
                if len(self.password) >= 8:
                    self.page = "confirm"
                elif not self.password:
                    self.page = "list"
        elif self.page == "confirm" and button == 4:
            if self.network_change_allowed():
                self.start("join", self.join, self.selected, self.password or None)
                self.password = ""
            else:
                self.page, self.message = "message", "Disable drive first"
                self.password = ""
        elif button == 8 and self.page in ("list", "message", "confirm"):
            self.password = ""
            self.page = "list" if self.page == "confirm" else "home"

    def update(self, now):
        if self.work and self.work.done():
            try:
                result = self.work.result()
            except (RuntimeError, ValueError, IndexError):
                self.page, self.message = "message", "Wi-Fi unavailable"
            else:
                if self.page == "scan":
                    self.page, self.entries, self.index = "list", result, 0
                else:
                    self.page, self.message = "message", result
                    self.next_ip = 0
            self.work = None
        mask, raw, rail, armed, estop = self.snapshot()
        self.input(mask, now)
        if now >= self.next_battery:
            self.next_battery = now + .2
            if raw is not None and 400 <= raw <= 1023:
                self.battery_samples.append(raw * self.battery_scale)
            else:
                self.battery_samples.clear()
        if now >= self.next_ip:
            self.next_ip = now + 3
            self.ip = ip_address()
        lines = self.lines(rail, armed, estop)
        self.display(lines)

    def lines(self, rail, armed, estop):
        if self.page == "home":
            status = "E-STOP" if estop else ("Drive enabled" if armed else "Drive disabled")
            battery = "Battery: unavailable"
            if self.battery_samples:
                voltage = sum(self.battery_samples) / len(self.battery_samples)
                percent = round(max(0, min(100, (voltage - 9.9) / 2.7 * 100)))
                battery = f"Bat {voltage:.2f}V ~{percent}%"
            elif math.isfinite(rail):
                battery = f"Pi {rail:.2f}V | Bat --"
            return self.ip, status, battery, "3 Wi-Fi"
        if self.page in ("scan", "join"):
            return "Wi-Fi", "Scanning..." if self.page == "scan" else "Connecting..."
        if self.page == "list":
            if not self.entries:
                return "Wi-Fi", "No networks found", "", "4 Back"
            ssid, signal, secure, saved = self.entries[self.index]
            detail = "Saved" if saved else f"{signal}% " + ("Locked" if secure else "Open")
            return f"Wi-Fi {self.index + 1}/{len(self.entries)}", ssid, detail, "1/2 List 3 OK 4 Back"
        if self.page == "password":
            done = "4 Next" if len(self.password) >= 8 else ("4 Back" if not self.password else "Need 8+ chars")
            # Only the pending character is visible.
            return (self.selected[0], f"{len(self.password)} chars  [{CHARACTERS[self.character]}]",
                    "1/2 Char 3 Add/Del", done)
        if self.page == "confirm":
            return "Join Wi-Fi?", self.selected[0], "Connection may drop", "3 Join 4 Back"
        return "Wi-Fi", self.message, self.ip, "4 Back"


def run_panel(snapshot, running, network_change_allowed, join, controller, battery_scale):
    from luma.core.interface.serial import i2c
    from luma.core.render import canvas
    from luma.oled.device import sh1106, ssd1306

    driver = {"sh1106": sh1106, "ssd1306": ssd1306}[controller]
    device = driver(i2c(port=I2C_BUS, address=SSD1306_ADDR), width=128, height=64)
    previous = None

    def display(lines):
        nonlocal previous
        if lines != previous:
            with canvas(device) as draw:
                for index, line in enumerate(lines):
                    draw.text((0, index * 16), line[:21], fill="white")
            previous = lines

    panel = Panel(display, snapshot, network_change_allowed, join, battery_scale)
    try:
        while running():
            panel.update(time.monotonic())
            time.sleep(.04)
    finally:
        panel.close()
        device.cleanup()
