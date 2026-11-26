from django.apps import AppConfig
from django.db.models.signals import post_migrate


class Config(AppConfig):
    name = "apps.core"
    label = "core"
    verbose_name = "Núcleo"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from .perfis import sincronizar_grupos

        post_migrate.connect(sincronizar_grupos, sender=self)
