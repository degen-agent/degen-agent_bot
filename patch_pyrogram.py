import os
import sys


def find_pyrogram_utils():
    for path in sys.path:
        target = os.path.join(path, "pyrogram", "utils.py")
        if os.path.exists(target):
            return target
    return None


def patch():
    filepath = find_pyrogram_utils()
    if not filepath:
        print("Could not find pyrogram/utils.py")
        sys.exit(1)

    print(f"Found: {filepath}")

    with open(filepath, "r") as f:
        content = f.read()

    if "# PATCHED" in content:
        print("Already patched!")
        return

    old_function = '''def get_peer_type(peer_id: int) -> str:
    if peer_id < 0:
        if -999999999999 <= peer_id:
            return "chat"

        if -1997852516352 <= peer_id < -1000000000000:
            return "channel"

    elif 0 < peer_id <= 0xffffffffff:
        return "user"

    raise ValueError(f"Peer id invalid: {peer_id}")'''

    new_function = '''def get_peer_type(peer_id: int) -> str:  # PATCHED
    if peer_id < 0:
        if -999999999999 <= peer_id:
            return "chat"

        if peer_id < -1000000000000:
            return "channel"

    elif 0 < peer_id <= 0xffffffffff:
        return "user"

    raise ValueError(f"Peer id invalid: {peer_id}")'''

    if old_function in content:
        content = content.replace(old_function, new_function)
        with open(filepath, "w") as f:
            f.write(content)
        print("Patched successfully!")
        return

    old_line = "if -1997852516352 <= peer_id < -1000000000000:"
    new_line = "if peer_id < -1000000000000:  # PATCHED"

    if old_line in content:
        content = content.replace(old_line, new_line)
        with open(filepath, "w") as f:
            f.write(content)
        print("Patched successfully! (line-level)")
        return

    if 'raise ValueError(f"Peer id invalid: {peer_id}")' in content:
        content = content.replace(
            'raise ValueError(f"Peer id invalid: {peer_id}")',
            '# PATCHED\n'
            '        if peer_id < 0:\n'
            '            return "channel"\n'
            '        raise ValueError(f"Peer id invalid: {peer_id}")',
            1,
        )
        with open(filepath, "w") as f:
            f.write(content)
        print("Patched successfully! (fallback)")
        return

    print("Could not patch. Manual edit needed.")
    sys.exit(1)


if __name__ == "__main__":
    patch()