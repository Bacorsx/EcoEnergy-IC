# dispositivos/forms.py
from django import forms
from django.db import transaction
from django.db.models import Q

from core.empresas import limitar_a_empresa
from locales.models import Local
from .models import Zone, Category, Device, Product, Measurement, Alert


class EmpresaFormMixin:
    """
    Formulario que conoce al usuario (`user=`) y solo ofrece datos de su empresa.

    La organización nunca viene del navegador: la asigna el servidor.
    """

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def _get_validation_exclusions(self):
        # Django omite las restricciones únicas que usan campos ausentes del
        # formulario. Estos dos no se muestran, pero sí hay que validarlos;
        # si no, un duplicado llegaría a la base y daría error 500.
        exclusiones = super()._get_validation_exclusions()
        if self.instance.organization_id:
            exclusiones -= {"organization", "deleted_at"}
        return exclusiones


# ------------ Catálogos básicos ------------
class ZoneForm(EmpresaFormMixin, forms.ModelForm):
    class Meta:
        model = Zone
        fields = ["name"]
        labels = {"name": "Nombre"}

    def clean(self):
        cleaned = super().clean()
        self.instance.organization = self.user.organization
        return cleaned


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name"]


# ---------------- Dispositivos ----------------
class DeviceForm(EmpresaFormMixin, forms.ModelForm):
    products = forms.ModelMultipleChoiceField(
        queryset=Product.objects.none(),
        required=False,
        label="Equipos que mide",
        help_text="Selecciona los equipos conectados a este medidor.",
        widget=forms.SelectMultiple(attrs={"size": 10})
    )

    class Meta:
        model = Device
        fields = [
            "name", "tipo", "marca_modelo", "serial_number", "installed_at", "zone",
            "potencia_max_w", "admite_motores", "ficha_url",
        ]
        labels = {
            "name": "Nombre", "serial_number": "Número de serie",
            "installed_at": "Fecha de instalación", "zone": "Zona",
        }
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Por ejemplo, Enchufe de la vitrina"}),
            "serial_number": forms.TextInput(attrs={"placeholder": "Serie (opcional)"}),
            "installed_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["zone"].queryset = limitar_a_empresa(
            Zone.objects.select_related("organization"), self.user
        )

        disponibles = Q(device__isnull=True)
        if self.instance.pk:
            disponibles |= Q(device=self.instance)
            # valores iniciales: los ya asociados a este device
            self.fields["products"].initial = self.instance.products.values_list("pk", flat=True)
        self.fields["products"].queryset = (
            limitar_a_empresa(Product.objects.all(), self.user)
            .filter(disponibles)
            .select_related("category", "device")
            .order_by("name")
        )

    def clean(self):
        cleaned = super().clean()
        zone = cleaned.get("zone")
        if zone:
            # La empresa del dispositivo es la de su zona.
            self.instance.organization = zone.organization
            productos = cleaned.get("products")
            if productos and productos.exclude(organization=zone.organization).exists():
                self.add_error("products", "Hay equipos de otra empresa.")
        return cleaned

    @transaction.atomic
    def save(self, commit=True):
        # Guardamos Device primero
        device = super().save(commit=commit)

        # Luego actualizamos los productos asociados
        if commit:
            selected = list(self.cleaned_data["products"].values_list("pk", flat=True))
            Product.objects.filter(device=device).exclude(pk__in=selected).update(device=None)
            Product.objects.filter(pk__in=selected).update(
                device=device, organization=device.organization
            )
        return device


# ----------------- Productos ------------------
class ProductForm(EmpresaFormMixin, forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name", "category", "local", "cantidad", "marca", "model", "serial_number", "ficha_url",
            "potencia_w", "consumo_kwh_dia", "factor_uso", "uso", "horas_dia", "dias_semana",
            "sello_sec", "tiene_motor", "partes_moviles", "usa_alargador", "device",
        ]
        labels = {
            "name": "Nombre", "model": "Modelo", "serial_number": "Número de serie",
            "device": "Medidor", "category": "Categoría",
        }
        help_texts = {
            "potencia_w": "Aparece en la placa o ficha del equipo.",
            "consumo_kwh_dia": "Si la ficha lo indica, se usa en vez de la potencia. "
                               "Es común en refrigeradores.",
            "factor_uso": "100 si trabaja siempre a plena potencia. Es un supuesto tuyo.",
            "horas_dia": "Solo para horario propio.",
            "dias_semana": "Solo para horario propio.",
            "device": "Opcional. Solo si ya mides este equipo.",
        }
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Por ejemplo, Vitrina de bebidas"}),
            "model": forms.TextInput(attrs={"placeholder": "Modelo (opcional)"}),
            "serial_number": forms.TextInput(attrs={"placeholder": "Serie (opcional)"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # 🔸 deja device como opcional
        self.fields["device"].required = False
        self.fields["device"].queryset = limitar_a_empresa(
            Device.objects.select_related("zone", "organization"), self.user
        ).order_by("name")
        self.fields["category"].queryset = Category.objects.order_by("name")
        locales = limitar_a_empresa(Local.objects.all(), self.user)
        self.fields["local"].queryset = locales
        if not self.instance.pk and locales.count() == 1:
            self.fields["local"].initial = locales.first()

    # Grupos en que se muestra el formulario
    GRUPOS = [
        ("Equipo", ["name", "category", "local", "cantidad"]),
        ("Consumo", ["potencia_w", "consumo_kwh_dia", "factor_uso", "uso", "horas_dia", "dias_semana"]),
        ("Seguridad", ["sello_sec", "tiene_motor", "partes_moviles", "usa_alargador"]),
        ("Ficha técnica", ["marca", "model", "serial_number", "ficha_url", "device"]),
    ]

    def grupos(self):
        return [(titulo, [self[n] for n in nombres]) for titulo, nombres in self.GRUPOS]

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("uso") == "PROPIO":
            for campo in ("horas_dia", "dias_semana"):
                if cleaned.get(campo) is None and campo not in self.errors:
                    self.add_error(campo, "Complétalo para usar un horario propio.")
        device, local = cleaned.get("device"), cleaned.get("local")
        if device and local and device.organization_id != local.organization_id:
            self.add_error("local", "El local y el medidor son de empresas distintas.")
        if device:
            self.instance.organization = device.organization
        elif local:
            self.instance.organization = local.organization
        elif not self.instance.organization_id:
            self.instance.organization = self.user.organization
            if not self.user.organization_id:
                self.add_error("device", "Elige un medidor: tu usuario no tiene empresa.")
        return cleaned


# ---------------- Mediciones ------------------
class MeasurementForm(forms.ModelForm):
    class Meta:
        model = Measurement
        fields = ["product", "value", "unit", "measured_at"]

    def save(self, commit=True):
        obj = super().save(commit)
        # Ya no llamamos a evaluate_measurement_alert aquí
        # La señal post_save se encargará de evaluar y generar eventos
        return obj
# ------------------ Alertas -------------------
class AlertForm(forms.ModelForm):
    class Meta:
        model = Alert
        fields = ["severity", "message"]
