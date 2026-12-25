from django.core.management.base import BaseCommand

from apps.orders.expiry import expire_pending_orders
from apps.payments.services import reconcile_pending_payments


class Command(BaseCommand):
    help = "Confirm paid orders that missed their webhook, then expire unpaid ones."

    def handle(self, *args, **options):
        # Order matters: first find the orders that WERE paid, and only then expire the rest.
        confirmed = reconcile_pending_payments()
        expired = expire_pending_orders()
        self.stdout.write(f"Confirmed {confirmed} order(s), expired {expired} order(s).")