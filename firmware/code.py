"""Console keyboard firmware for Raspberry Pi Pico (RP2040, CircuitPython).

The board presents itself to the host as a USB HID keyboard.  A second USB
interface (CDC data) carries one-line commands from the host-side bridge:

    T<text>        type text
    K<key>         press a named key
    C<mods>+<key>  press a key with modifiers
    H<hostname>    hostname to show on the OLED
    S<seconds>     seconds since local midnight
    I<address>     client IP to show on the OLED

Optional 128x32 SSD1306 OLED on I2C0: SDA=GP8, SCL=GP9, address 0x3C.
The display is entirely optional; the keyboard keeps working without it.
"""

import time

import board
import busio
import digitalio
import usb_cdc
import usb_hid

try:
    import adafruit_ssd1306
except Exception:
    adafruit_ssd1306 = None

kb = usb_hid.devices[0]
data = usb_cdc.data

SHIFT, CTRL, ALT, GUI = 0x02, 0x01, 0x04, 0x08
MOD = {"shift": SHIFT, "ctrl": CTRL, "alt": ALT, "gui": GUI, "win": GUI}

# --- onboard LED -------------------------------------------------------------

led = None
try:
    led = digitalio.DigitalInOut(board.LED)
    led.direction = digitalio.Direction.OUTPUT
    led.value = False
except Exception:
    led = None


# --- display -----------------------------------------------------------------

oled = None
if adafruit_ssd1306 is not None:
    try:
        i2c = busio.I2C(board.GP9, board.GP8)
        oled = adafruit_ssd1306.SSD1306_I2C(128, 32, i2c, addr=0x3C)
        oled.fill(0)
        oled.show()
    except Exception:
        oled = None


# --- key maps ----------------------------------------------------------------

CHARS = {}
for i, ch in enumerate("abcdefghijklmnopqrstuvwxyz"):
    CHARS[ch] = (0, 0x04 + i)
for i, ch in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
    CHARS[ch] = (SHIFT, 0x04 + i)
for i, ch in enumerate("1234567890"):
    CHARS[ch] = (0, 0x1E + i)
CHARS.update({
    " ": (0, 0x2C), "-": (0, 0x2D), "=": (0, 0x2E), "[": (0, 0x2F), "]": (0, 0x30),
    "\\": (0, 0x31), ";": (0, 0x33), "'": (0, 0x34), "`": (0, 0x35), ",": (0, 0x36),
    ".": (0, 0x37), "/": (0, 0x38),
    "!": (SHIFT, 0x1E), "@": (SHIFT, 0x1F), "#": (SHIFT, 0x20), "$": (SHIFT, 0x21),
    "%": (SHIFT, 0x22), "^": (SHIFT, 0x23), "&": (SHIFT, 0x24), "*": (SHIFT, 0x25),
    "(": (SHIFT, 0x26), ")": (SHIFT, 0x27), "_": (SHIFT, 0x2D), "+": (SHIFT, 0x2E),
    "{": (SHIFT, 0x2F), "}": (SHIFT, 0x30), "|": (SHIFT, 0x31), ":": (SHIFT, 0x33),
    "\"": (SHIFT, 0x34), "~": (SHIFT, 0x35), "<": (SHIFT, 0x36), ">": (SHIFT, 0x37),
    "?": (SHIFT, 0x38), "\n": (0, 0x28), "\t": (0, 0x2B),
})

KEYS = {
    "enter": 0x28, "esc": 0x29, "backspace": 0x2A, "tab": 0x2B, "space": 0x2C,
    "caps": 0x39, "insert": 0x49, "home": 0x4A, "pgup": 0x4B, "delete": 0x4C,
    "end": 0x4D, "pgdn": 0x4E, "right": 0x4F, "left": 0x50, "down": 0x51, "up": 0x52,
    "f1": 0x3A, "f2": 0x3B, "f3": 0x3C, "f4": 0x3D, "f5": 0x3E, "f6": 0x3F,
    "f7": 0x40, "f8": 0x41, "f9": 0x42, "f10": 0x43, "f11": 0x44, "f12": 0x45,
}

state = {
    "last": "", "count": 0, "dirty": True, "host": "unknown",
    "secs": None, "base": 0, "tick": -1, "ip": "", "led_until": 0.0,
}


# --- display helpers ---------------------------------------------------------

def center_text(text, y):
    x = max(0, (128 - len(text) * 6) // 2)
    oled.text(text, x, y, 1)


def boot_animation():
    if oled is None:
        return
    oled.fill(0)
    oled.show()
    time.sleep(0.15)

    center_text("- SUCCESS -", 4)
    center_text("console keyboard", 20)
    oled.show()
    time.sleep(0.8)

    oled.fill(0)
    for i, line in enumerate(["service start", "usb hid ready", "serial link", "host link"]):
        oled.text(line, 0, i * 8, 1)
        oled.show()
        time.sleep(0.22)

    time.sleep(0.3)
    oled.fill(0)
    oled.text("_", 0, 0, 1)
    oled.show()
    time.sleep(0.35)
    oled.fill(0)
    oled.show()


def clock_str():
    if state["secs"] is None:
        return "--:--:--"
    total = (state["secs"] + int(time.monotonic() - state["base"])) % 86400
    return "%02d:%02d:%02d" % (total // 3600, total % 3600 // 60, total % 60)


def render():
    if oled is None:
        return
    oled.fill(0)
    online = data is not None and data.connected
    oled.text("CONSOLE KEYBOARD", 0, 0, 1)
    oled.text("USB" if online else "WAIT", 110, 0, 1)
    oled.text(state["host"][:13], 0, 8, 1)

    clock = clock_str()
    oled.text(clock, 128 - len(clock) * 6, 13, 1)

    oled.text("READY" if state["count"] == 0 else "%d keys" % state["count"], 0, 16, 1)

    ip = state["ip"]
    text = state["last"]
    if ip:
        label = "IP " + ip
        room = 21 - len(label) - 1
        text = text[-room:] if room > 0 else ""
        line4 = (text + " " + label) if text else label
    else:
        line4 = text[-21:]
    oled.text(line4[:21], 0, 24, 1)
    oled.show()
    state["dirty"] = False


# --- HID ---------------------------------------------------------------------

def note(text):
    state["last"] = (state["last"] + text)[-40:]
    state["count"] += 1
    state["dirty"] = True


def tap(mods, key):
    if led is not None:
        state["led_until"] = time.monotonic() + 0.035
    kb.send_report(bytes([mods & 0xFF, 0, key, 0, 0, 0, 0, 0]))
    time.sleep(0.004)
    kb.send_report(bytes([0, 0, 0, 0, 0, 0, 0, 0]))
    time.sleep(0.004)


def type_text(text):
    for ch in text:
        mod, key = CHARS.get(ch, (0, 0))
        if key:
            tap(mod, key)
            note(ch)


def handle(line):
    if not line:
        return
    cmd, arg = line[0], line[1:]
    if cmd == "T":
        type_text(arg)
    elif cmd == "H":
        state["host"] = arg.strip() or "unknown"
        state["dirty"] = True
    elif cmd == "S":
        try:
            state["secs"] = int(arg.strip())
            state["base"] = time.monotonic()
            state["dirty"] = True
        except Exception:
            pass
    elif cmd == "I":
        state["ip"] = arg.strip()[:21]
        state["dirty"] = True
    elif cmd == "K":
        name = arg.strip().lower()
        key = KEYS.get(name)
        if key:
            tap(0, key)
            note(name if len(name) > 1 else "")
    elif cmd == "C":
        parts = arg.split("+")
        key = KEYS.get(parts[-1].strip().lower())
        mods = 0
        for p in parts[:-1]:
            mods |= MOD.get(p.strip().lower(), 0)
        if key:
            tap(mods, key)


print("display:", "on" if oled is not None else "off")
boot_animation()
render()

buf = b""
last_draw = time.monotonic()

while True:
    chunk = None
    try:
        if data is not None and data.connected and data.in_waiting:
            chunk = data.read(data.in_waiting)
    except Exception:
        chunk = None

    if chunk:
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            try:
                handle(line.decode().strip())
            except Exception:
                pass

    sec_now = int(time.monotonic() - state["base"]) if state["secs"] is not None else -1
    if sec_now != state["tick"]:
        state["tick"] = sec_now
        state["dirty"] = True

    now = time.monotonic()
    if led is not None:
        led.value = now < state["led_until"]
    if state["dirty"] and now - last_draw > 0.08:
        try:
            render()
        except Exception:
            pass
        last_draw = now

    time.sleep(0.002)
