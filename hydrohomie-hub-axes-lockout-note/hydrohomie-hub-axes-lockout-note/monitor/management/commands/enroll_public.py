from django.core.management.base import BaseCommand, CommandError

from monitor import enroll


class Command(BaseCommand):
    help = ("Connect this laptop to the public site with a one-time enrollment code. "
            "The laptop gets its own token, saved in .env.")

    def add_arguments(self, parser):
        parser.add_argument("--code", required=True, help="Enrollment code from the public site owner.")
        parser.add_argument("--name", default="", help="Name for this laptop. Default: the computer name.")

    def handle(self, *args, **options):
        problem = enroll.site_problem()
        if problem:
            raise CommandError(problem)
        name = options["name"].strip() or enroll.default_device_name()
        try:
            body = enroll.request_token(enroll.endpoint(), options["code"].strip(), name)
        except enroll.EnrollError as error:
            raise CommandError(str(error)) from None
        enroll.save_token(body["token"])
        self.stdout.write(self.style.SUCCESS(
            f'Connected as "{name}" (device {body.get("device_id", "")}). '
            "The token is saved in .env. Restart the services to use it."))
