from django.core.management.base import BaseCommand

from apps.orders.expiry import expire_pending_orders


class Command(BaseCommand):
    help = "Fail online orders whose payment time has passed and release their stock."

    def handle(self, *args, **options):
        n = expire_pending_orders()
        self.stdout.write(f"Expired {n} order(s).")