from django.apps import AppConfig


class Config(AppConfig):
    name = "apps.clientes"
    label = "clientes"
    verbose_name = "Clientes"
    default_auto_field = "django.db.models.BigAutoField"
