import sys
import tkinter as tk
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app as module

MASTER = "correct horse"


@pytest.fixture
def app(tmp_path, monkeypatch):
    messages = []
    for name in ("showwarning", "showerror", "showinfo"):
        monkeypatch.setattr(module.messagebox, name, lambda *a, n=name: messages.append(n))
    monkeypatch.setattr(module.messagebox, "askyesno", lambda *a: True)
    # The real clipboard of the person running the tests stays untouched
    board = {"text": "before"}
    monkeypatch.setattr(tk.Tk, "clipboard_clear", lambda self: board.update(text=""))
    monkeypatch.setattr(tk.Tk, "clipboard_append", lambda self, t: board.update(text=board["text"] + t))
    monkeypatch.setattr(tk.Tk, "clipboard_get", lambda self: board["text"])
    root = tk.Tk()
    root.withdraw()
    window = module.App(root, tmp_path / "vault.json")
    window.messages, window.board = messages, board
    yield window
    if window.root.children:
        root.destroy()


def login(app, master=MASTER):
    app.master.insert(0, master)
    if app.repeat:
        app.repeat.insert(0, master)
    app.login()


def add(app, *values):
    for entry, value in zip((app.site, app.user, app.password), values):
        entry.insert(0, value)
    app.add()


def test_whole_flow(app):
    login(app)
    add(app, "0042", "ali", "0007")
    add(app, "0042", "other", "second")
    assert app.site.get() == "" and len(app.tree.get_children()) == 2
    first = app.tree.get_children()[0]
    assert module.HIDDEN in app.tree.item(first)["values"]

    app.tree.selection_set(first)
    app.copy()
    assert app.board["text"] == "0007"
    app.delete()
    assert len(app.vault.entries) == 1

    app.lock()
    assert app.vault is None and app.board["text"] == ""
    login(app, "wrong password")
    assert app.vault is None and app.messages == ["showerror"]
    app.master.delete(0, tk.END)
    login(app)
    assert [e["user"] for e in app.vault.entries.values()] == ["other"]


def test_clipboard_with_newer_content_is_kept(app):
    login(app)
    add(app, "a", "b", "secret")
    app.tree.selection_set(app.tree.get_children()[0])
    app.copy()
    app.board["text"] = "something else"
    app.clear_clipboard()
    assert app.board["text"] == "something else"


def test_automatic_lock(app, monkeypatch):
    monkeypatch.setattr(module, "LOCK_MS", 20)
    login(app)
    done = tk.BooleanVar(app.root)
    app.root.after(300, lambda: done.set(True))
    app.root.wait_variable(done)
    assert app.vault is None


def test_empty_fields_and_mismatched_passwords(app):
    app.master.insert(0, MASTER)
    app.login()
    assert app.vault is None and app.messages == ["showwarning"]
    app.master.delete(0, tk.END)
    login(app)
    add(app, "a", "", "c")
    assert app.vault.entries == {} and app.messages == ["showwarning"] * 2
