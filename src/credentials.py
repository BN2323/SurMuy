"""Secret storage: Windows Credential Manager, or the Secret Service keyring on Linux."""

from desktop import IS_WINDOWS

PREFIX = "Screen Reader/"

if IS_WINDOWS:
    from pywintypes import error
    import win32cred
    import win32timezone  # noqa: F401  Imported by pywin32 when Credential Manager returns a timestamp.

    STORE_NAME = "Windows Credential Manager"

    def read_secret(name):
        try:
            record = win32cred.CredRead(PREFIX + name, win32cred.CRED_TYPE_GENERIC)
        except error as problem:
            if problem.winerror == 1168:
                return None
            raise
        blob = record["CredentialBlob"]
        if isinstance(blob, bytes):
            encoding = "utf-16-le" if blob[1:2] == b"\0" else "utf-8"
            blob = blob.decode(encoding).rstrip("\0")
        return blob

    def write_secret(name, value, user):
        win32cred.CredWrite({
            "Type": win32cred.CRED_TYPE_GENERIC,
            "TargetName": PREFIX + name,
            "CredentialBlob": value,
            "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
            "UserName": user,
        })

    def describe_error(problem):
        code = getattr(problem, "winerror", None)
        return f" (Windows error {code})" if code is not None else ""

else:
    STORE_NAME = "the system keyring"
    _schema = None

    def _secret():
        global _schema
        try:
            import gi
            gi.require_version("Secret", "1")
            from gi.repository import Secret
        except (ImportError, ValueError) as problem:
            raise OSError("Saving keys needs libsecret and PyGObject (libsecret, python-gobject).") \
                from problem
        if _schema is None:
            _schema = Secret.Schema.new("app.surmuy.Credential", Secret.SchemaFlags.NONE,
                                        {"name": Secret.SchemaAttributeType.STRING})
        return Secret, _schema

    def read_secret(name):
        Secret, schema = _secret()
        from gi.repository import GLib
        try:
            return Secret.password_lookup_sync(schema, {"name": PREFIX + name}, None)
        except GLib.Error as problem:
            raise OSError(problem.message) from None

    def write_secret(name, value, user):
        Secret, schema = _secret()
        from gi.repository import GLib
        try:
            stored = Secret.password_store_sync(schema, {"name": PREFIX + name}, Secret.COLLECTION_DEFAULT,
                                                f"SurMuy · {user}", value, None)
        except GLib.Error as problem:
            raise OSError(problem.message) from None
        if not stored:
            raise OSError("The keyring refused the secret.")

    def describe_error(problem):
        detail = str(problem).strip()
        return f" ({detail})" if detail else ""
