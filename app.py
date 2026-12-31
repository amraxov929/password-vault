"""Password manager window. Start: python app.py [vault file]"""
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from vault import MIN_MASTER_LENGTH, Vault, VaultError, generate_password

DEFAULT_PATH = Path.home() / ".password-vault" / "vault.json"
CLIPBOARD_MS = 20_000
LOCK_MS = 5 * 60_000
HIDDEN = "••••••••"
BG, PANEL, TEXT, MUTED = "#2c3e50", "#34495e", "#ecf0f1", "#bdc3c7"


class App:
    def __init__(self, root: tk.Tk, path: Path):
        self.root = root
        self.path = Path(path)
        self.vault = None
        self.shown = set()
        self._copied = None
        self._clipboard_job = None
        self._lock_job = None
        root.title("SecurePass — менеджер паролей")
        root.geometry("680x620")
        root.configure(bg=BG)
        ttk.Style().theme_use("clam")
        self.frame = None
        for event in ("<Key>", "<Button>", "<Motion>"):
            root.bind_all(event, self._restart_lock_timer, add="+")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.show_login()

    # ─── Helpers ───────────────────────────────────────────────
    def _new_screen(self):
        if self.frame:
            self.frame.destroy()
        self.frame = tk.Frame(self.root, bg=BG)
        self.frame.pack(fill="both", expand=True, padx=20, pady=15)
        tk.Label(self.frame, text="ХРАНИЛИЩЕ ПАРОЛЕЙ", font=("Arial", 18, "bold"),
                 bg=BG, fg=TEXT).pack(pady=(5, 15))

    def _field(self, text, secret=False):
        tk.Label(self.frame, text=text, bg=BG, fg=MUTED,
                 font=("Arial", 10, "bold")).pack(anchor="w")
        entry = tk.Entry(self.frame, show="•" if secret else "")
        entry.pack(fill="x", ipady=4, pady=(2, 8))
        return entry

    def _button(self, parent, text, command, color=PANEL):
        return tk.Button(parent, text=text, command=command, bg=color, fg="white", relief="flat",
                         padx=10, pady=5)

    # ─── Login ─────────────────────────────────────────────────
    def show_login(self):
        self._new_screen()
        self.is_new = not self.path.exists()
        self.master = self._field("Придумайте мастер-пароль:" if self.is_new else "Мастер-пароль:", True)
        self.repeat = self._field("Повторите мастер-пароль:", True) if self.is_new else None
        self.master.focus_set()
        (self.repeat or self.master).bind("<Return>", lambda _e: self.login())
        self._button(self.frame, "СОЗДАТЬ" if self.is_new else "ОТКРЫТЬ", self.login, "#27ae60").pack(
            fill="x", pady=5)
        if self.is_new:
            tk.Label(self.frame, text=f"Минимум {MIN_MASTER_LENGTH} символов. Забытый мастер-пароль "
                                      "восстановить нельзя.", bg=BG, fg=MUTED).pack(pady=5)

    def login(self):
        master = self.master.get()
        try:
            if self.is_new:
                if master != self.repeat.get():
                    messagebox.showwarning("Внимание", "Пароли не совпадают")
                    return
                self.vault = Vault.create(self.path, master)
            else:
                self.vault = Vault.open(self.path, master)
        except VaultError:
            messagebox.showerror("Ошибка", "Неверный мастер-пароль или файл повреждён")
            return
        except ValueError:
            messagebox.showwarning("Внимание", f"Минимум {MIN_MASTER_LENGTH} символов")
            return
        except OSError as error:
            messagebox.showerror("Ошибка", f"Не удалось открыть файл: {error}")
            return
        self.show_entries()
        self._restart_lock_timer()

    def lock(self):
        """Forget the key and the entries and return to the login screen."""
        if self._lock_job:
            self.root.after_cancel(self._lock_job)
            self._lock_job = None
        self.vault = None
        self.shown.clear()
        self.clear_clipboard()
        self.show_login()

    def _restart_lock_timer(self, _event=None):
        if self.vault is None:
            return
        if self._lock_job:
            self.root.after_cancel(self._lock_job)
        self._lock_job = self.root.after(LOCK_MS, self.lock)

    # ─── Entries ───────────────────────────────────────────────
    def show_entries(self):
        self._new_screen()
        self.site = self._field("Название ресурса (напр. Google):")
        self.user = self._field("Логин / Email:")
        self.password = self._field("Пароль:")
        row = tk.Frame(self.frame, bg=BG)
        row.pack(fill="x", pady=5)
        self._button(row, "Сгенерировать", self.generate, "#3498db").pack(side="left")
        self._button(row, "СОХРАНИТЬ ПАРОЛЬ", self.add, "#27ae60").pack(side="right")

        # Packed before the table so that it stays visible in a small window
        bottom = tk.Frame(self.frame, bg=BG)
        bottom.pack(side="bottom", fill="x")
        for text, command, color in (
                ("Копировать", self.copy, "#d68910"), ("Показать / скрыть", self.toggle, PANEL),
                ("Удалить", self.delete, "#c0392b"), ("Импорт", self.import_old, PANEL)):
            self._button(bottom, text, command, color).pack(side="left", padx=(0, 6))
        self._button(bottom, "Заблокировать", self.lock).pack(side="right")

        self.tree = ttk.Treeview(self.frame, columns=("site", "user", "password"), show="headings",
                                 selectmode="browse")
        for column, title in (("site", "Ресурс"), ("user", "Логин"), ("password", "Пароль")):
            self.tree.heading(column, text=title)
            self.tree.column(column, width=180)
        self.tree.pack(fill="both", expand=True, pady=10)
        self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for entry_id, entry in sorted(self.vault.entries.items(), key=lambda i: i[1]["site"].lower()):
            password = entry["password"] if entry_id in self.shown else HIDDEN
            # The row id is the entry id. Values read back from a Treeview are
            # not reliable: Tk turns "0042" into the number 42.
            self.tree.insert("", tk.END, iid=entry_id, values=(entry["site"], entry["user"], password))

    def selected(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("Внимание", "Выберите запись")
            return None
        return selection[0]

    def _change(self, action, *args):
        """Run a change of the vault. Returns None when it could not be saved."""
        try:
            result = action(*args)
        except OSError as error:
            messagebox.showerror("Ошибка", f"Не удалось сохранить данные: {error}")
            return None
        self.refresh()
        return True if result is None else result

    def generate(self):
        self.password.delete(0, tk.END)
        self.password.insert(0, generate_password())

    def add(self):
        site, user, password = self.site.get().strip(), self.user.get().strip(), self.password.get()
        if not site or not user or not password:
            messagebox.showwarning("Внимание", "Пожалуйста, заполните все поля!")
            return
        if self._change(self.vault.add, site, user, password):
            for entry in (self.site, self.user, self.password):
                entry.delete(0, tk.END)

    def delete(self):
        entry_id = self.selected()
        if entry_id and messagebox.askyesno(
                "Подтверждение", f"Удалить пароль для {self.vault.entries[entry_id]['site']}?"):
            self._change(self.vault.delete, entry_id)

    def toggle(self):
        entry_id = self.selected()
        if entry_id:
            self.shown ^= {entry_id}
            self.refresh()
            self.tree.selection_set(entry_id)

    def import_old(self):
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            count = self._change(self.vault.import_plain, path)
        except ValueError:
            messagebox.showerror("Ошибка", "Это не файл с паролями")
            return
        if count is not None:
            messagebox.showinfo("Импорт", f"Импортировано записей: {int(count)}.\n"
                                          "Старый файл не зашифрован — удалите его сами.")

    # ─── Clipboard ─────────────────────────────────────────────
    def copy(self):
        entry_id = self.selected()
        if not entry_id:
            return
        self._copied = self.vault.entries[entry_id]["password"]
        self.root.clipboard_clear()
        self.root.clipboard_append(self._copied)
        if self._clipboard_job:
            self.root.after_cancel(self._clipboard_job)
        self._clipboard_job = self.root.after(CLIPBOARD_MS, self.clear_clipboard)

    def clear_clipboard(self):
        """Remove the copied password, but leave anything copied after it."""
        if self._clipboard_job:
            self.root.after_cancel(self._clipboard_job)
            self._clipboard_job = None
        if self._copied is None:
            return
        try:
            if self.root.clipboard_get() == self._copied:
                self.root.clipboard_clear()
                self.root.clipboard_append("")
                self.root.update()
        except tk.TclError:
            pass  # clipboard is empty or holds something that is not text
        self._copied = None

    def close(self):
        self.clear_clipboard()
        self.root.destroy()


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PATH
    root = tk.Tk()
    App(root, path)
    root.mainloop()


if __name__ == "__main__":
    main()
