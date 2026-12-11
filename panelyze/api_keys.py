"""
The API keys (the cloud translators' and Azure's voice) are kept in the system's password store, the Mac Keychain or Windows Credential Manager, never in the settings file (spec 57). Each key is its own entry, "Panelyze.<name>" (e.g. "Panelyze.Gemini").

The store is only asked when a key is needed (a cloud translator or Azure is picked, or a job starts), and once per run: an unsigned Mac app is asked "Allow Panelyze to use ...?" by macOS after every new build.
"""

import sys

# The keys that can be saved (the translators', see "API_KEY_NAMES" in translate.py, and Azure's voice), with the name each has in the store ("Panelyze.Gemini").
KEY_NAMES = {
    "gemini": "Gemini",
    "chatgpt": "ChatGPT",
    "claude": "Claude",
    "azure": "Azure",
}
# Each entry's user name. One service per key: keyring on Windows renames entries when one service holds several user names, and then can't always find them.
USERNAME = "api_key"
# The keys read or typed this run, by name ("" for none).
keys_this_run = {}
# The keys typed but not saved yet (saved when the field is left, or when a job starts).
typed_names = set()
store = None
# Shown under a key's field when it couldn't be saved.
STORE_FAILED_TEXT = "Couldn't save it in the system's password store: it's only used until Panelyze is closed."


def get_store():
    """
    The system's password store. Picked here rather than found by keyring, which looks through installed packages and often finds nothing in the packaged app.
    """
    global store
    if store is None:
        if sys.platform == "darwin":
            from keyring.backends.macOS import Keyring

            store = Keyring()
        elif sys.platform == "win32":
            from keyring.backends.Windows import WinVaultKeyring

            store = WinVaultKeyring()
        else:
            import keyring

            store = keyring.get_keyring()
    return store


def get_service(name):
    return f"Panelyze.{KEY_NAMES.get(name, name)}"


def read_saved_api_key(name):
    """
    The saved key, or "" (none saved, or the store can't be used).
    """
    if name not in KEY_NAMES:
        return ""
    if name not in keys_this_run:
        try:
            keys_this_run[name] = (
                get_store().get_password(get_service(name), USERNAME) or ""
            )
        except Exception as error:
            # Never the key: only why the store couldn't be read. Not kept, so it's asked again next time (e.g. after "Deny" on a Mac).
            print(f"Couldn't read the saved {name} API key: {error}")
            return ""
    return keys_this_run[name]


def remember_api_key(name, key):
    """
    Use this key from now on, for this run (while it's typed: it's saved by "save_api_key" when the field is left).
    """
    keys_this_run[name] = key
    typed_names.add(name)


def save_typed_api_keys():
    """
    Save the keys typed since they were last saved (none: nothing is asked of the store). False if one couldn't be saved.
    """
    saved = True
    for name in list(typed_names):
        saved = save_api_key(name, keys_this_run[name]) and saved
    return saved


def write_to_store(name, key):
    """
    Save "key" in the store (an empty one deletes the entry). True if it's there afterwards.
    """
    from keyring.errors import PasswordDeleteError

    store = get_store()
    service = get_service(name)
    if key:
        store.set_password(service, USERNAME, key)
        return store.get_password(service, USERNAME) == key
    try:
        store.delete_password(service, USERNAME)
    except PasswordDeleteError:
        # There was none.
        pass
    return True


def save_api_key(name, key):
    """
    Use "key" from now on and save it in the store (an empty one deletes it). False if the store can't be used: the key is then kept for this run only, never written to the settings file.
    """
    keys_this_run[name] = key
    typed_names.discard(name)
    try:
        return write_to_store(name, key)
    except Exception as error:
        print(f"Couldn't save the {name} API key: {error}")
        return False
