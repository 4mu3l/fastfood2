from django.apps import AppConfig


class Config(AppConfig):
    name = "apps.promocoes"
    label = "promocoes"
    verbose_name = "Promoções"
    default_auto_field = "django.db.models.BigAutoField"
