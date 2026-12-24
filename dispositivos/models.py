# dispositivos/models.py
from django.db import models, transaction
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db.models import Q  
from core.models import BaseModel, Organization



SI_NO = [("SI", "Sí"), ("NO", "No"), ("NO_SE", "No lo sé")]


class Zone(BaseModel):
    name = models.CharField(max_length=100)
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="zones"
    )

    class Meta:
        db_table = "zone"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                condition=Q(deleted_at__isnull=True),
                name="uq_zone_org_name_vivas",
                violation_error_message="Ya tienes una zona con ese nombre.",
            ),
        ]
        ordering = ["name"]
        indexes = [
            models.Index(fields=["organization", "name"]),
            models.Index(fields=["organization"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.organization.name})"


class Category(BaseModel):
    name = models.CharField(max_length=100)

    class Meta:
        db_table = "category"
        ordering = ["name"]
        indexes = [models.Index(fields=["name"])]

    def __str__(self):
        return self.name


class Device(BaseModel):
    name = models.CharField(max_length=150)
    serial_number = models.CharField(max_length=100, blank=True, null=True)
    installed_at = models.DateTimeField(blank=True, null=True)

    # Ficha del medidor. La app no lo controla: la usa para avisar si no es adecuado.
    TIPOS = [
        ("ENCHUFE", "Enchufe inteligente"), ("TABLERO", "Medidor en el tablero"),
        ("INTEGRADO", "Conexión propia del equipo"), ("OTRO", "Otro"),
    ]
    tipo = models.CharField(max_length=10, choices=TIPOS, default="OTRO")
    marca_modelo = models.CharField("marca y modelo", max_length=120, blank=True)
    potencia_max_w = models.PositiveIntegerField("potencia máxima (W)", null=True, blank=True)
    admite_motores = models.CharField(
        "¿la ficha dice que admite motores?", max_length=5, choices=SI_NO, default="NO_SE"
    )
    ficha_url = models.URLField("enlace a la ficha", max_length=500, blank=True)

    zone = models.ForeignKey(
        Zone, on_delete=models.PROTECT, related_name="devices"
    )
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="devices"
    )

    class Meta:
        db_table = "device"
        # Solo cuentan los registros vivos: la serie de uno borrado se puede reutilizar.
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "serial_number"],
                condition=Q(deleted_at__isnull=True),
                name="uq_device_org_serial_vivos",
                violation_error_message="Ya tienes un medidor con ese número de serie.",
            ),
        ]
        ordering = ["name"]
        indexes = [
            models.Index(fields=["organization"]),
            models.Index(fields=["zone"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.organization.name})"

    @transaction.atomic
    def delete(self, using=None, keep_parents=False):
        # La pantalla de confirmación avisa que sus productos también se eliminan.
        self.products.all().delete()
        super().delete(using=using, keep_parents=keep_parents)


class Product(BaseModel):
    name = models.CharField(max_length=150)
    model = models.CharField(max_length=100, blank=True, null=True)
    serial_number = models.CharField(max_length=100, blank=True, null=True)

    device = models.ForeignKey(
        Device, on_delete=models.CASCADE, related_name="products",
        null=True, blank=True
    )

    # Un producto puede no tener dispositivo, así que guarda su propia empresa.
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="products",
        null=True, blank=True
    )

    category = models.ForeignKey(
        Category, on_delete=models.PROTECT, related_name="products"
    )

    # Ubicación y uso, para estimar el costo
    USOS = [
        ("HORARIO", "Mientras el local está abierto"),
        ("SIEMPRE", "Encendido las 24 horas"),
        ("PROPIO", "Horario propio"),
    ]
    local = models.ForeignKey(
        "locales.Local", on_delete=models.SET_NULL, related_name="equipos", null=True, blank=True
    )
    cantidad = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    potencia_w = models.PositiveIntegerField("potencia (W)", null=True, blank=True)
    consumo_kwh_dia = models.DecimalField(
        "consumo diario (kWh)", max_digits=8, decimal_places=3, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )
    uso = models.CharField("funciona", max_length=10, choices=USOS, default="HORARIO")
    horas_dia = models.DecimalField(
        "horas por día", max_digits=4, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(24)],
    )
    dias_semana = models.PositiveSmallIntegerField(
        "días por semana", null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(7)],
    )
    factor_uso = models.PositiveSmallIntegerField(
        "porcentaje de la potencia que usa", default=100,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
    )

    # Ficha técnica y seguridad
    marca = models.CharField(max_length=100, blank=True)
    ficha_url = models.URLField("enlace a la ficha técnica", max_length=500, blank=True)
    sello_sec = models.CharField("¿tiene sello SEC?", max_length=5, choices=SI_NO, default="NO_SE")
    tiene_motor = models.BooleanField("tiene motor o compresor", default=False)
    partes_moviles = models.BooleanField("puede atrapar, cortar o golpear", default=False)
    usa_alargador = models.BooleanField("está conectado a un alargador", default=False)

    class Meta:
        db_table = "product"
        ordering = ["name"]
        indexes = [
            models.Index(fields=["device"]),
            models.Index(fields=["category"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["device", "serial_number"],
                name="uq_products_device_serial_nonnull",
                condition=Q(device__isnull=False, deleted_at__isnull=True),
                violation_error_message="Ese medidor ya tiene un equipo con ese número de serie.",
            ),
            models.UniqueConstraint(
                fields=["organization", "serial_number"],
                name="uq_products_org_serial_sin_device",
                condition=Q(device__isnull=True, deleted_at__isnull=True),
                violation_error_message="Ya tienes un equipo sin medidor con ese número de serie.",
            )
        ]

    def __str__(self):
        return self.name if not self.device else f"{self.name} ({self.device.name})"

    def save(self, *args, **kwargs):
        # Con dispositivo, la empresa siempre es la del dispositivo.
        if self.device_id:
            self.organization_id = self.device.organization_id
        super().save(*args, **kwargs)


class Measurement(BaseModel):
    value = models.FloatField(validators=[MinValueValidator(0.0)])
    unit = models.CharField(max_length=20)
    measured_at = models.DateTimeField()
    product = models.ForeignKey("Product", on_delete=models.CASCADE, related_name="measurements")
    # Las lecturas importadas son kWh de una hora que empieza en measured_at.
    # Vacío: medición suelta creada desde el administrador.
    importacion = models.ForeignKey(
        "mediciones.Importacion", on_delete=models.CASCADE, related_name="mediciones",
        null=True, blank=True, editable=False
    )

    class Meta:
        db_table = "measurement"
        ordering = ["-measured_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "measured_at"],
                condition=Q(importacion__isnull=False, deleted_at__isnull=True),
                name="uq_lectura_equipo_hora",
            )
        ]
        indexes = [models.Index(fields=["product"]), models.Index(fields=["-measured_at"])]
    def __str__(self):
        return f"{self.product.name} — {self.value} {self.unit} @ {self.measured_at:%Y-%m-%d %H:%M}"
    
class Alert(BaseModel):
    SEVERITIES = (("GRAVE","Grave"),("ALTO","Alto"),("MEDIANO","Mediano"))
    severity   = models.CharField(max_length=10, choices=SEVERITIES)
    message    = models.TextField(blank=True, default="")
    class Meta:
        db_table = "alert"
    def __str__(self):
        return self.get_severity_display()


# Quiebre Product ↔ Alert con rangos
class ProductAlert(BaseModel):
    product   = models.ForeignKey('Product', on_delete=models.CASCADE, related_name='alert_links')
    alert     = models.ForeignKey('Alert',   on_delete=models.CASCADE, related_name='product_links')
    range_min = models.FloatField()
    range_max = models.FloatField()
    unit      = models.CharField(max_length=16)
    class Meta:
        db_table = "product_alert"
        unique_together = (("product","alert"),)
    def __str__(self):
        sev = self.alert.get_severity_display()
        return f"{self.product.name} · {sev} [{self.range_min}–{self.range_max} {self.unit}]"
    
# Evento de alerta disparado por una medición
class ProductAlertEvent(BaseModel):
    product_alert = models.ForeignKey('ProductAlert', on_delete=models.CASCADE, related_name='events')
    measurement   = models.ForeignKey('Measurement',  on_delete=models.CASCADE, related_name='alert_events')
    is_resolved   = models.BooleanField(default=False)
    resolved_at   = models.DateTimeField(blank=True, null=True)
    class Meta:
        db_table = "product_alert_event"
    
    def __str__(self):
        sev = self.product_alert.alert.get_severity_display()
        p = self.product_alert.product.name
        v = f"{self.measurement.value} {self.measurement.unit}"
        return f"{p} · {sev} · {v} @ {self.measurement.measured_at:%Y-%m-%d %H:%M}"