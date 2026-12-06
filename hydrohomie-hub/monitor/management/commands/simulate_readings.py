"""Send fake sensor readings while the real hardware is not ready.

Readings go through the same code as the serial bridge (save_reading), so alerts, SMS
and the resident app react exactly as they will with real sensors.

  python manage.py simulate_readings --node Z1 --distance 250            one reading
  python manage.py simulate_readings --node Z1 --flood                    rise, hold, then recede
  python manage.py simulate_readings --node Z1 --distance 80 --float      high water, both sensors
"""
import time

from django.core.management.base import BaseCommand, CommandError

from monitor.models import SensorNode
from monitor.services import save_reading


class Command(BaseCommand):
    help = "Send simulated sensor readings (no hardware needed)."

    def add_arguments(self, parser):
        parser.add_argument("--node", required=True, help="Node ID, for example Z1 (add it on the Nodes page first).")
        parser.add_argument("--distance", type=float, help="Sensor-to-water distance in cm. Smaller means higher water.")
        parser.add_argument("--float", dest="float_on", action="store_true", help="Float switch triggered.")
        parser.add_argument("--flood", action="store_true", help="Simulate water rising, holding, then falling.")
        parser.add_argument("--start", type=float, default=250, help="Flood start distance in cm (default 250).")
        parser.add_argument("--peak", type=float, default=70, help="Flood lowest distance in cm (default 70).")
        parser.add_argument("--interval", type=float, default=3, help="Seconds between readings in --flood (default 3).")

    def handle(self, *args, **opts):
        try:
            node = SensorNode.objects.get(node_id=opts["node"])
        except SensorNode.DoesNotExist:
            raise CommandError(f"No node '{opts['node']}'. Add it on the Nodes page first.")
        if not node.is_active:
            raise CommandError("That node is not active.")

        if not opts["flood"]:
            if opts["distance"] is None:
                raise CommandError("Give --distance, or use --flood.")
            self.send(node, opts["distance"], opts["float_on"])
            return

        steps = 8
        up = [opts["start"] + (opts["peak"] - opts["start"]) * i / steps for i in range(steps + 1)]
        path = [(d, False) for d in up[:-1]] + [(up[-1], True)] * 3 + [(d, d < up[-2]) for d in reversed(up[:-1])]
        path += [(opts["start"], False)] * 2
        for distance, float_on in path:
            self.send(node, distance, float_on)
            time.sleep(opts["interval"])

    def send(self, node, distance, float_on):
        reading = save_reading(node, round(distance, 1), float_on)
        self.stdout.write(f"{node.node_id}: {reading.distance_cm} cm, float {'HIGH' if float_on else 'normal'}")
