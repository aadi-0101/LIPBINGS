from django.core.management.base import BaseCommand

from apps.catalogue.images import to_webp
from apps.catalogue.models import Category, ProductImage


class Command(BaseCommand):
    help = "Convert old JPG/PNG uploads to WebP. Original files are kept."

    def handle(self, *args, **options):
        done = 0
        for model in (ProductImage, Category):
            for obj in model.objects.exclude(image="").exclude(image__iendswith=".webp"):
                try:
                    with obj.image.open("rb") as source:
                        small = to_webp(source)
                except OSError as error:
                    self.stderr.write(f"Skipped {obj.image.name}: {error}")
                    continue
                obj.image.save(small.name.rsplit("/", 1)[-1], small, save=False)
                model.objects.filter(pk=obj.pk).update(image=obj.image.name)
                done += 1
        self.stdout.write(f"Converted {done} image(s).")
