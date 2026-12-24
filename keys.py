"""API keys, in Windows Credential Manager and nowhere else."""
import keyring
import keyring.errors

from config import ASSISTANT_NAME


def get(ai_id):
    return keyring.get_password(ASSISTANT_NAME, ai_id) or ""


def save(ai_id, key):
    keyring.set_password(ASSISTANT_NAME, ai_id, key)


def remove(ai_id):
    try:
        keyring.delete_password(ASSISTANT_NAME, ai_id)
    except keyring.errors.PasswordDeleteError:
        pass        # there was none


def problem(key):
    """Why this cannot be a key, or an empty string."""
    if not key:
        return "Paste the key first."
    if any(c.isspace() for c in key) or not key.isascii() or not key.isprintable():
        return "A key has no spaces in it. Copy it again."
    return ""
