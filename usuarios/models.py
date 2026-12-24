from django.db import models
from django.contrib.auth.models import AbstractUser
from core.models import BaseModel, Organization  # ✅ Importa desde core

class User(AbstractUser, BaseModel):
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="users",
        null=True, blank=True
    )
    role = models.CharField(max_length=50, blank=True, null=True)

    # Cuándo aceptó la política de privacidad y qué versión leyó
    privacidad_aceptada_en = models.DateTimeField(null=True, blank=True)
    privacidad_version = models.CharField(max_length=20, blank=True)

    class Meta:
        db_table = "usuarios_user"
        constraints = [
            models.UniqueConstraint(fields=["organization", "username"], name="uq_user_org_username"),
        ]
        indexes = [models.Index(fields=["organization"])]

    def __str__(self):
        return self.username

    def companeros(self):
        """Otras personas activas de la misma empresa."""
        if not self.organization_id:
            return User.objects.none()
        return User.objects.filter(organization_id=self.organization_id).exclude(pk=self.pk)

    def delete(self, using=None, keep_parents=False):
        # Borrado lógico: is_active=False es lo que Django revisa al iniciar sesión.
        self.is_active = False
        self.save(update_fields=["is_active"])
        super().delete(using=using, keep_parents=keep_parents)
