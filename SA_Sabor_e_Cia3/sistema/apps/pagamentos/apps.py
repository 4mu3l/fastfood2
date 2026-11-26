from django.apps import AppConfig


class Config(AppConfig):
    name = "apps.pagamentos"
    label = "pagamentos"
    verbose_name = "Pagamentos"
    default_auto_field = "django.db.models.BigAutoField"
