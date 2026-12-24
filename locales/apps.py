from django.apps import AppConfig


class LocalesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "locales"

    def ready(self):
        from . import checks  # noqa: F401  (registra la revisión de privacidad)
