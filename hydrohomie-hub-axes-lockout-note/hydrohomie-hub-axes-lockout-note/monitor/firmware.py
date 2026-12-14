import re

NODE_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,20}")
SECRET_RE = re.compile(r"[A-Za-z0-9]{32,128}")
PORT_RE = re.compile(r"COM\d{1,3}")


def secret_header(secret):
    secret = (secret or "").strip()
    if not SECRET_RE.fullmatch(secret):
        raise ValueError(
            "LORA_SHARED_SECRET must be 32-128 letters and digits. Make one with: "
            'python -c "import secrets; print(secrets.token_hex(16))"')
    return f'#define SHARED_SECRET "{secret}"\n'


def node_header(node_id):
    if not NODE_ID_RE.fullmatch(node_id or ""):
        raise ValueError("Node ID must be 1-20 letters, digits, - or _.")
    return f'#define NODE_ID "{node_id}"\n'