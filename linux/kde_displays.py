"""KDE Plasma display modes, using the user's existing KScreen session."""
import json
import re
import subprocess


def read_outputs():
    result = subprocess.run(["kscreen-doctor", "--json"], check=True,
                            capture_output=True, text=True, timeout=10)
    outputs = json.loads(result.stdout).get("outputs", [])
    return [output for output in outputs if output.get("connected") and output.get("enabled", True)]


def mode_command(output_id, mode_id):
    output_id, mode_id = str(output_id), str(mode_id)
    if not re.fullmatch(r"[0-9]+", output_id) or not re.fullmatch(r"[0-9]+", mode_id):
        raise ValueError("Geçersiz ekran veya çözünürlük kimliği")
    return ["kscreen-doctor", "output.{}.mode.{}".format(output_id, mode_id)]


def set_mode(output_id, mode_id):
    subprocess.run(mode_command(output_id, mode_id), check=True,
                   capture_output=True, text=True, timeout=10)
