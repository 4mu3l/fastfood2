from django.apps import AppConfig


class Config(AppConfig):
    name = "apps.pedidos"
    label = "pedidos"
    verbose_name = "Pedidos"
    default_auto_field = "django.db.models.BigAutoField"
