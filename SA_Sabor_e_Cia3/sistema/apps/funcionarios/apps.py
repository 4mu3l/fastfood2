from django.apps import AppConfig


class Config(AppConfig):
    name = "apps.funcionarios"
    label = "funcionarios"
    verbose_name = "Equipe"
    default_auto_field = "django.db.models.BigAutoField"
