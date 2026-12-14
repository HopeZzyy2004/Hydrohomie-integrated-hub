from django.core.management.base import BaseCommand

from pages.models import EnrollmentCode
from pages.security import audit


class Command(BaseCommand):
    help = "Create a single-use code (valid 15 minutes) that enrolls one hub computer."

    def add_arguments(self, parser):
        parser.add_argument("--note", default="", help="Who or what this code is for.")
        parser.add_argument("--staff-admin", action="store_true",
                            help="Let this computer create and change staff accounts.")

    def handle(self, *args, **opts):
        row, code = EnrollmentCode.issue(note=opts["note"][:120],
                                         grants_staff_admin=opts["staff_admin"])
        audit("command-line", "enrollment.created", target=row.pk,
              grants_staff_admin=row.grants_staff_admin)
        self.stdout.write(f"Enrollment code: {code}")
        self.stdout.write("Shown once. Valid for 15 minutes. Works for one computer.")
