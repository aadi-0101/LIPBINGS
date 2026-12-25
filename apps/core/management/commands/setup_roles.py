from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

# role: {app: (models, actions)}
ROLES = {
    "Order staff": {"orders": (["order"], ["view", "change"])},
    "Catalogue staff": {"catalogue": (["product", "productvariant", "productimage", "category", "brand"],
                                      ["view", "add", "change"])},
}


class Command(BaseCommand):
    help = "Create staff roles. Assign them to users in /admin/."

    def handle(self, *args, **options):
        for role, apps in ROLES.items():
            codes = [(app, f"{action}_{model}") for app, (models, actions) in apps.items()
                     for model in models for action in actions]
            perms = [Permission.objects.get(content_type__app_label=a, codename=c) for a, c in codes]
            Group.objects.get_or_create(name=role)[0].permissions.set(perms)
        self.stdout.write("Roles are ready.")
