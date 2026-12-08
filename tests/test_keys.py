"""Key mapping for the virtual device."""

from __future__ import annotations

from cinder_virtual.keys import parse_key, to_key_event


class FakeKey:
    def __init__(self, keysym: str, char: str = "", state: int = 0):
        self.keysym = keysym
        self.char = char
        self.state = state


def test_named_keys_and_arrows():
    assert to_key_event(FakeKey("Up")).key == "up"
    assert to_key_event(FakeKey("Return", "\r")).key == "enter"
    assert to_key_event(FakeKey("Tab", "\t")).key == "tab"
    assert to_key_event(FakeKey("BackSpace", "\x08")).key == "backspace"
    assert to_key_event(FakeKey("F12")).key == "f12"


def test_printable_and_modifiers():
    shifted = to_key_event(FakeKey("a", "A", 0x1))
    assert shifted.key == "a"
    assert shifted.ch == "A"
    assert shifted.shift is True
    ctrl = to_key_event(FakeKey("q", "\x11", 0x4))
    assert ctrl.key == "q"
    assert ctrl.ctrl is True
    assert to_key_event(FakeKey("Shift_L", "", 0x1)) is None


def test_help_and_punctuation():
    assert parse_key("help").key == "help"
    assert to_key_event(FakeKey("comma", ",")).key == "comma"
    assert to_key_event(FakeKey("question", "?")).key == "slash"
