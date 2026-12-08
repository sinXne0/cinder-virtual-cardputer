"""Key events and Tk-to-Cinder key translation without importing Cinder."""

from __future__ import annotations

from dataclasses import dataclass

MODIFIERS = {"shift", "ctrl", "alt", "sym", "fn", "capslock"}

BASE_CHAR = {
    "1": "1", "2": "2", "3": "3", "4": "4", "5": "5", "6": "6", "7": "7",
    "8": "8", "9": "9", "0": "0", "minus": "-", "equal": "=",
    "q": "q", "w": "w", "e": "e", "r": "r", "t": "t", "y": "y", "u": "u",
    "i": "i", "o": "o", "p": "p", "leftbrace": "[", "rightbrace": "]",
    "a": "a", "s": "s", "d": "d", "f": "f", "g": "g", "h": "h", "j": "j",
    "k": "k", "l": "l", "semicolon": ";", "apostrophe": "'", "grave": "`",
    "backslash": "\\", "z": "z", "x": "x", "c": "c", "v": "v", "b": "b",
    "n": "n", "m": "m", "comma": ",", "dot": ".", "slash": "/", "space": " ",
}
SHIFT_CHAR = {
    "1": "!", "2": "@", "3": "#", "4": "$", "5": "%", "6": "^", "7": "&",
    "8": "*", "9": "(", "0": ")", "minus": "_", "equal": "+",
    "leftbrace": "{", "rightbrace": "}", "semicolon": ":",
    "apostrophe": '"', "grave": "~", "backslash": "|", "comma": "<",
    "dot": ">", "slash": "?",
}
_ALIASES = {
    "ok": "enter", "return": "enter", "back": "esc", "escape": "esc",
    "del": "delete", "bs": "backspace", "pgup": "pageup", "pgdn": "pagedown",
    "spacebar": "space",
}
_NAMED = {
    "esc", "enter", "backspace", "tab", "up", "down", "left", "right",
    "delete", "home", "end", "pageup", "pagedown", "insert", "help", "menu",
}
_CHAR_KEYS: dict[str, tuple[str, bool]] = {}
for _name, _ch in BASE_CHAR.items():
    _CHAR_KEYS.setdefault(_ch, (_name, False))
for _name, _ch in SHIFT_CHAR.items():
    _CHAR_KEYS[_ch] = (_name, True)


@dataclass
class KeyEvent:
    """Same shape as Cinder's KeyEvent, so SimInput accepts it directly."""

    key: str
    ch: str = ""
    shift: bool = False
    ctrl: bool = False
    alt: bool = False
    repeat: bool = False
    raw: int = 0
    scan: int = -1


def char_for(name: str, shift: bool = False) -> str:
    if shift and name in SHIFT_CHAR:
        return SHIFT_CHAR[name]
    return BASE_CHAR.get(name, "")


def parse_key(raw, mods=None) -> KeyEvent:
    if not isinstance(raw, str):
        raise ValueError("key must be a string")
    text = raw.strip("\r\n")
    if not text or len(text) > 16:
        raise ValueError("key is empty or too long")
    clean = [str(value).lower() for value in (mods or [])]
    if any(value not in MODIFIERS for value in clean):
        raise ValueError("invalid modifier")
    shift = "shift" in clean
    ctrl = "ctrl" in clean
    alt = "alt" in clean
    low = text.strip().lower()
    low = _ALIASES.get(low, low)
    if low in _NAMED or _is_function_key(low):
        return KeyEvent(key=low, shift=shift, ctrl=ctrl, alt=alt)
    if len(text) == 1:
        ch = text
        if ch == " ":
            return KeyEvent(key="space", ch=" ", shift=shift, ctrl=ctrl, alt=alt)
        if ch.isalpha():
            return KeyEvent(key=ch.lower(), ch=ch,
                            shift=shift or ch.isupper(), ctrl=ctrl, alt=alt)
        if ch in _CHAR_KEYS:
            key, needs_shift = _CHAR_KEYS[ch]
            return KeyEvent(key=key, ch=ch, shift=shift or needs_shift,
                            ctrl=ctrl, alt=alt)
        return KeyEvent(key=ch, ch=ch, shift=shift, ctrl=ctrl, alt=alt)
    if low in BASE_CHAR:
        return KeyEvent(key=low, ch=char_for(low, shift), shift=shift,
                        ctrl=ctrl, alt=alt)
    raise ValueError("unknown key")


def _is_function_key(value: str) -> bool:
    if not value.startswith("f") or not value[1:].isdigit():
        return False
    return 1 <= int(value[1:]) <= 12


TK_KEYS = {
    "Up": "up", "Down": "down", "Left": "left", "Right": "right",
    "Return": "enter", "KP_Enter": "enter", "Escape": "esc", "Tab": "tab",
    "BackSpace": "backspace", "Delete": "delete", "Home": "home",
    "End": "end", "Prior": "pageup", "Next": "pagedown", "space": "space",
    "Insert": "insert", "Pause": "pause", "Print": "screenshot",
    "Menu": "menu", "Help": "help",
    "F1": "help", "F2": "f2", "F3": "f3", "F4": "f4", "F5": "f5",
    "F6": "f6", "F7": "f7", "F8": "f8", "F9": "f9", "F10": "f10",
    "F11": "f11", "F12": "f12",
}
TK_PUNCT = {
    "minus": "minus", "equal": "equal", "bracketleft": "leftbrace",
    "bracketright": "rightbrace", "semicolon": "semicolon",
    "apostrophe": "apostrophe", "grave": "grave", "backslash": "backslash",
    "comma": "comma", "period": "dot", "slash": "slash",
}


def modifiers(state: int) -> list[str]:
    mods = []
    if state & 0x1:
        mods.append("shift")
    if state & 0x4:
        mods.append("ctrl")
    if state & 0x8 or state & 0x20000:
        mods.append("alt")
    return mods


def to_key_event(event) -> KeyEvent | None:
    """Convert a Tk key event; needs only keysym/char/state attributes."""
    keysym = str(getattr(event, "keysym", "") or "")
    char = str(getattr(event, "char", "") or "")
    mods = modifiers(int(getattr(event, "state", 0) or 0))
    raw = ""
    if char and char.isprintable():
        raw = char
    elif keysym in TK_KEYS:
        raw = TK_KEYS[keysym]
    elif keysym in TK_PUNCT:
        raw = TK_PUNCT[keysym]
    elif len(keysym) == 1:
        raw = keysym
    if not raw:
        return None
    try:
        return parse_key(raw, mods)
    except ValueError:
        return None
