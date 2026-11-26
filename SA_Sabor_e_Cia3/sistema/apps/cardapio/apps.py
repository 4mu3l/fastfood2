from django.apps import AppConfig


class Config(AppConfig):
    name = "apps.cardapio"
    label = "cardapio"
    verbose_name = "Cardápio"
    default_auto_field = "django.db.models.BigAutoField"
