# Password Vault

A small desktop password manager written in Python and Tkinter. Passwords are stored in one encrypted file on your own computer; nothing is sent anywhere.

![Main window](docs/window.png)

*The entries in the picture are made up. The interface is in Russian.*

## Features

- One master password opens the vault
- Random password generator based on the operating system's secure random source
- Several accounts for the same site
- Passwords stay hidden until you choose to show them
- A copied password is removed from the clipboard after 20 seconds, unless you copied something else since
- Locks itself after 5 minutes without activity
- Import from the unencrypted JSON file of the first version

## Run

Requires Python 3.10 or newer with Tkinter.

```bash
pip install -r requirements.txt
python app.py
```

The vault is saved as `.password-vault/vault.json` in your home folder. To use another file: `python app.py path/to/vault.json`.

**A forgotten master password cannot be recovered.** Keep a backup copy of the vault file.

## How the data is protected

| Step | Method |
|---|---|
| Master password to key | scrypt (N = 2¹⁷, r = 8, p = 1) with a random 16-byte salt |
| Encryption | AES-256-GCM with a new random nonce for every save |
| Damage or tampering | detected by GCM; the file is then left untouched |
| Saving | written to a temporary file first, then swapped in |

Limits:

- This is a learning project and has not had an independent security review. For important accounts use an established password manager.
- It does not protect against malware on the same computer, which can read the keyboard, the screen or the clipboard. Windows clipboard history may also keep copied passwords.
- Python cannot reliably wipe memory, so traces of passwords may remain there while the program runs.

## Files

- `vault.py`: encryption, storage and password generator
- `app.py`: the window
- `tests/`: run with `pip install pytest`, then `python -m pytest` (needs a display)

## License

MIT
