import os
import shutil
import subprocess
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from serial.tools import list_ports

from monitor.firmware import PORT_RE, node_header, secret_header
from monitor.models import SensorNode

DEFAULT_FQBN = "esp32:esp32:esp32s3:CDCOnBoot=cdc"
SKETCHES = ("hydrohomie_hub", "hydrohomie_node")


class Command(BaseCommand):
    help = "Compile a HydroHomie sketch and upload it to an ESP32-S3."

    def add_arguments(self, parser):
        parser.add_argument("--port", default="", help="For example COM5.")
        parser.add_argument("--fqbn", default=DEFAULT_FQBN)
        parser.add_argument("--sketch", default="hydrohomie_hub", choices=SKETCHES)
        parser.add_argument("--node-id", default="", help="Required for hydrohomie_node, for example Z1.")

    def handle(self, *args, **options):
        cli = shutil.which("arduino-cli")
        if not cli:
            raise CommandError("arduino-cli not found. Install it and add it to PATH.")
        name = options["sketch"]
        sketch = Path(settings.BASE_DIR) / "firmware" / name
        if not (sketch / f"{name}.ino").exists():
            raise CommandError(f"Missing {sketch / (name + '.ino')}")

        node_id = options["node_id"]
        if name == "hydrohomie_node" and not node_id:
            raise CommandError("--node-id is required when flashing a node.")
        if node_id and not SensorNode.objects.filter(node_id=node_id).exists():
            raise CommandError(f"Add node {node_id} on the Nodes page first, or the hub will ignore it.")
        try:
            (sketch / "secret.h").write_text(
                secret_header(os.getenv("LORA_SHARED_SECRET", "")), encoding="ascii")
            if node_id:
                (sketch / "node_id.h").write_text(node_header(node_id), encoding="ascii")
        except ValueError as exc:
            raise CommandError(str(exc)) from None

        port = options["port"] or self.find_port()
        if not PORT_RE.fullmatch(port):
            raise CommandError("The port must look like COM5.")
        fqbn = options["fqbn"]
        self.stdout.write(f"Compiling for {fqbn} ...")
        self.run([cli, "compile", "--fqbn", fqbn, str(sketch)])
        self.stdout.write(f"Uploading to {port} ...")
        self.run([cli, "upload", "-p", port, "--fqbn", fqbn, str(sketch)])
        self.stdout.write(self.style.SUCCESS("Done."))

    def find_port(self):
        found = [p.device for p in list_ports.comports() if p.vid == 0x303A]
        if len(found) != 1:
            raise CommandError(f"Expected one Espressif port, found {found}. Use --port.")
        return found[0]

    def run(self, cmd):
        if subprocess.run(cmd).returncode != 0:
            raise CommandError("Command failed. Read the output above.")