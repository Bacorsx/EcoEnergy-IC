# usuarios/forms.py
from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from core.models import Organization  # <- ahora import desde core
from .models import User

# Cambiar cuando cambie el texto de la política de privacidad
PRIVACIDAD_VERSION = "2026-12"


class SignupForm(forms.ModelForm):
    organization_name = forms.CharField(label="Nombre de empresa", max_length=150)
    password1 = forms.CharField(label="Contraseña", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Confirmar contraseña", widget=forms.PasswordInput)

    acepta_privacidad = forms.BooleanField(
        label="Leí la política de privacidad y acepto que se usen mis datos para prestar el servicio",
        error_messages={"required": "Necesitamos tu autorización para guardar tus datos."},
    )

    class Meta:
        model = User
        fields = ["username", "email", "password1", "password2"]  # organization_name es campo extra

    def clean(self):
        cleaned = super().clean()
        # --- Validar contraseñas
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Las contraseñas no coinciden.")

        # Aplica las reglas de AUTH_PASSWORD_VALIDATORS (largo, claves comunes, etc.)
        if p1:
            candidato = User(username=cleaned.get("username") or "", email=cleaned.get("email") or "")
            try:
                validate_password(p1, user=candidato)
            except ValidationError as error:
                self.add_error("password1", error)

        # --- Validar duplicado de empresa
        org_name = cleaned.get("organization_name")
        # all_objects: el nombre es único en la base, también entre las empresas borradas
        if org_name and Organization.all_objects.filter(name__iexact=org_name).exists():
            self.add_error("organization_name", "Ya existe una empresa con ese nombre.")
        return cleaned

    @transaction.atomic
    def save(self, commit=True):
        # 1) Crear empresa
        org = Organization.objects.create(name=self.cleaned_data["organization_name"])

        # 2) Crear usuario y asociar
        user = User(
            username=self.cleaned_data["username"] or self.cleaned_data["email"],
            email=self.cleaned_data["email"],
            organization=org,
            privacidad_aceptada_en=timezone.now(),
            privacidad_version=PRIVACIDAD_VERSION,
        )
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user, org


class DatosForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]


class EliminarCuentaForm(forms.Form):
    password = forms.CharField(label="Tu contraseña", widget=forms.PasswordInput)

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        if not self.user.check_password(self.cleaned_data["password"]):
            raise ValidationError("La contraseña no es correcta.")
        return self.cleaned_data["password"]
