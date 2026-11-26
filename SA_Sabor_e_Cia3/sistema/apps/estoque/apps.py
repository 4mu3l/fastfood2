from django.apps import AppConfig


class Config(AppConfig):
    name = "apps.estoque"
    label = "estoque"
    verbose_name = "Estoque"
    default_auto_field = "django.db.models.BigAutoField"
