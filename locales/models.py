from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone

from core.models import BaseModel, Organization

SI_NO = [("SI", "Sí"), ("NO", "No"), ("NO_SE", "No lo sé")]


class Tarifa(BaseModel):
    """Precios de una distribuidora. Todos los valores incluyen IVA cuando corresponde."""

    distribuidora = models.CharField(max_length=80)
    codigo = models.CharField("código", max_length=20)
    sector = models.CharField(max_length=120)
    vigente_desde = models.DateField()

    cargo_fijo = models.DecimalField("cargo fijo ($/mes)", max_digits=10, decimal_places=3)
    energia = models.DecimalField("energía ($/kWh)", max_digits=10, decimal_places=3)
    transporte = models.DecimalField("transporte ($/kWh)", max_digits=10, decimal_places=3)
    servicio_publico = models.DecimalField("servicio público ($/kWh)", max_digits=10, decimal_places=3)
    potencia_presente = models.DecimalField("potencia presente en punta ($/kW/mes)", max_digits=12, decimal_places=3)
    potencia_parcial = models.DecimalField("potencia parcialmente presente en punta ($/kW/mes)", max_digits=12, decimal_places=3)

    fuente_url = models.URLField("fuente oficial", max_length=500)
    nota = models.TextField(blank=True)

    class Meta:
        ordering = ["distribuidora", "codigo", "-vigente_desde"]
        constraints = [
            models.UniqueConstraint(
                fields=["distribuidora", "codigo", "sector", "vigente_desde"], name="uq_tarifa_vigencia"
            )
        ]

    def __str__(self):
        return f"{self.distribuidora} {self.codigo} · {self.sector} · desde {self.vigente_desde:%d-%m-%Y}"

    @property
    def precio_kwh(self):
        return self.energia + self.transporte + self.servicio_publico

    @property
    def puede_estar_desactualizada(self):
        # Los precios cambian varias veces al año: pasados dos meses se avisa.
        return timezone.now().date() > self.vigente_desde + timedelta(days=60)


class Local(BaseModel):
    RUBROS = [
        ("MINIMARKET", "Minimarket o almacén"), ("PANADERIA", "Panadería o pastelería"),
        ("TALLER", "Taller"), ("RESTAURANTE", "Restaurante o cafetería"),
        ("OFICINA", "Oficina o consulta"), ("OTRO", "Otro"),
    ]
    PUNTA = [
        ("PRESENTE", "Presente en punta"), ("PARCIAL", "Parcialmente presente en punta"),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="locales")
    nombre = models.CharField(max_length=120)
    rubro = models.CharField(max_length=20, choices=RUBROS)
    comuna = models.CharField(max_length=80)
    direccion = models.CharField("dirección", max_length=200, blank=True)

    tarifa = models.ForeignKey(Tarifa, on_delete=models.PROTECT, related_name="locales", null=True, blank=True)
    kw_contratados = models.DecimalField(
        "potencia contratada (kW)", max_digits=7, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.1"))],
    )
    punta = models.CharField("clasificación de potencia", max_length=10, choices=PUNTA, default="PRESENTE")

    trabajadores = models.PositiveIntegerField("personas que trabajan en el local", null=True, blank=True)
    instalacion_declarada = models.CharField(
        "¿tiene certificado TE1 de la instalación eléctrica?", max_length=5, choices=SI_NO, default="NO_SE"
    )

    class Meta:
        verbose_name_plural = "locales"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "nombre"], condition=Q(deleted_at__isnull=True),
                name="uq_local_org_nombre_vivos",
                violation_error_message="Ya tienes un local con ese nombre.",
            )
        ]

    def __str__(self):
        return self.nombre

    @transaction.atomic
    def delete(self, using=None, keep_parents=False):
        # Los equipos no se pierden: quedan sin local.
        self.equipos.update(local=None)
        super().delete(using=using, keep_parents=keep_parents)

    @property
    def horas_semana(self):
        return sum((h.horas for h in self.horarios.all()), Decimal(0))


class Horario(models.Model):
    """Un tramo de apertura por día. Si un día no tiene horario, el local está cerrado."""

    DIAS = [
        (0, "Lunes"), (1, "Martes"), (2, "Miércoles"), (3, "Jueves"),
        (4, "Viernes"), (5, "Sábado"), (6, "Domingo"),
    ]
    local = models.ForeignKey(Local, on_delete=models.CASCADE, related_name="horarios")
    dia = models.PositiveSmallIntegerField("día", choices=DIAS)
    abre = models.TimeField()
    cierra = models.TimeField()

    class Meta:
        ordering = ["dia"]
        constraints = [models.UniqueConstraint(fields=["local", "dia"], name="uq_horario_local_dia")]

    @property
    def horas(self):
        minutos = (self.cierra.hour * 60 + self.cierra.minute) - (self.abre.hour * 60 + self.abre.minute)
        if minutos <= 0:  # cierra al día siguiente; 00:00 a 00:00 son 24 horas
            minutos += 24 * 60
        return Decimal(minutos) / 60


class ConsejoRevisado(models.Model):
    """Deja registro de quién revisó un consejo y cuándo. No certifica cumplimiento."""

    local = models.ForeignKey(Local, on_delete=models.CASCADE, related_name="consejos_revisados")
    clave = models.CharField(max_length=80)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["local", "clave"], name="uq_consejo_local_clave")]
