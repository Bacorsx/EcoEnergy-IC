from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from core.models import BaseModel, Organization, SoftDeleteManager

from . import tarifas

SI_NO = [("SI", "Sí"), ("NO", "No"), ("NO_SE", "No lo sé")]


DISTRIBUIDORAS = [
    ("NO_SE", "No lo sé"), ("ENEL", "Enel"), ("ENEL_COLINA", "Enel Colina"), ("CGE", "CGE"),
    ("CHILQUINTA", "Chilquinta"), ("EDECSA", "Edecsa"), ("EMELCA", "Emelca"), ("LITORAL", "Litoral"),
    ("LUZ_LINARES", "Luzlinares"), ("LUZ_PARRAL", "Luzparral"), ("SAESA", "Saesa"), ("FRONTEL", "Frontel"),
    ("LUZ_OSORNO", "Luz Osorno"), ("EDELAYSEN", "Edelaysén"), ("EDELMAG", "Edelmag"),
    ("EEPA", "EEPA (Puente Alto)"), ("CEC", "CEC (Curicó)"), ("CODINER", "Codiner"), ("COELCHA", "Coelcha"),
    ("COOPELAN", "Coopelan"), ("COOPREL", "Cooprel"), ("COPELEC", "Copelec"), ("CRELL", "Crell"),
    ("SOCOEPA", "Socoepa"), ("OTRA", "Otra"),
]


class TarifaManager(SoftDeleteManager):
    def vigentes(self):
        """La última versión de cada tarifa que ya comenzó a regir."""
        activas = self.filter(estado="ACTIVO", vigente_desde__lte=timezone.now().date())
        mas_nueva = activas.filter(
            **{c: OuterRef(c) for c in ("distribuidora", "comuna", "sector", "red", "codigo")},
            vigente_desde__gt=OuterRef("vigente_desde"),
        )
        return activas.exclude(Exists(mas_nueva))


class Tarifa(BaseModel):
    """Precios de una distribuidora en una comuna. Incluyen IVA cuando corresponde."""

    # Cómo llega la electricidad. Cambia el precio de la potencia.
    REDES = [
        ("AEREA", "red aérea"), ("AT_SUB", "alta tensión subterránea y baja aérea"),
        ("BT_SUB", "alta tensión aérea y baja subterránea"), ("SUBTERRANEA", "red subterránea"),
        ("UNICA", "todas las redes"),
    ]

    distribuidora = models.CharField(max_length=80, choices=DISTRIBUIDORAS)
    comuna = models.CharField(max_length=80, blank=True)
    sector = models.CharField(max_length=120, blank=True)
    red = models.CharField(max_length=12, choices=REDES, blank=True)
    codigo = models.CharField("código", max_length=20)
    vigente_desde = models.DateField()

    cargo_fijo = models.DecimalField("cargo fijo ($/mes)", max_digits=10, decimal_places=3)
    energia = models.DecimalField("energía ($/kWh)", max_digits=10, decimal_places=3)
    transporte = models.DecimalField("transporte ($/kWh)", max_digits=10, decimal_places=3)
    servicio_publico = models.DecimalField("servicio público ($/kWh)", max_digits=10, decimal_places=3)
    potencia_presente = models.DecimalField("potencia presente en punta ($/kW/mes)", max_digits=12, decimal_places=3)
    potencia_parcial = models.DecimalField("potencia parcialmente presente en punta ($/kW/mes)", max_digits=12, decimal_places=3)

    fuente_url = models.URLField("fuente oficial", max_length=500)
    nota = models.TextField(blank=True)

    objects = TarifaManager()

    class Meta:
        ordering = ["comuna", "distribuidora", "codigo", "sector", "red", "-vigente_desde"]
        constraints = [
            models.UniqueConstraint(
                fields=["distribuidora", "comuna", "sector", "red", "codigo", "vigente_desde"],
                name="uq_tarifa_lugar_vigencia",
            )
        ]

    def __str__(self):
        return f"{self.get_distribuidora_display()} {self.codigo} · {self.lugar} · desde {self.vigente_desde:%d-%m-%Y}"

    @property
    def lugar(self):
        return ", ".join(filter(None, [self.comuna, self.detalle]))

    @property
    def detalle(self):
        """Lo que distingue dos tarifas del mismo tipo dentro de una comuna."""
        return ", ".join(filter(None, [self.get_red_display(), self.sector]))

    @property
    def precio_kwh(self):
        return self.energia + self.transporte + self.servicio_publico

    @property
    def exenta_iva(self):
        return (self.distribuidora, self.comuna) in tarifas.EXENTAS_IVA

    @property
    def puede_estar_desactualizada(self):
        # Los precios cambian varias veces al año: pasados dos meses se avisa.
        return timezone.now().date() > self.vigente_desde + timedelta(days=60)


class Local(BaseModel):
    RUBROS = [
        ("MINIMARKET", "Minimarket o almacén"), ("PANADERIA", "Panadería o pastelería"),
        ("TALLER", "Taller"), ("RESTAURANTE", "Restaurante o cafetería"),
        ("SALUD", "Consulta dental o de salud"), ("OFICINA", "Oficina"), ("OTRO", "Otro"),
    ]
    PUNTA = [
        ("PRESENTE", "Presente en punta"), ("PARCIAL", "Parcialmente presente en punta"),
    ]

    OPCIONES = [
        ("NO_SE", "No lo sé"), ("BT1", "BT1"), ("BT2", "BT2"), ("BT3", "BT3"), ("BT4.1", "BT4.1"),
        ("BT4.2", "BT4.2"), ("BT4.3", "BT4.3"), ("BT5", "BT5"), ("OTRA", "Otra"),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="locales")
    nombre = models.CharField(max_length=120)
    rubro = models.CharField(max_length=20, choices=RUBROS)
    comuna = models.CharField(max_length=80)
    direccion = models.CharField("dirección", max_length=200, blank=True)

    distribuidora = models.CharField(max_length=12, choices=DISTRIBUIDORAS, default="NO_SE")
    opcion_tarifa = models.CharField("tipo de tarifa", max_length=6, choices=OPCIONES, default="NO_SE")
    tarifa = models.ForeignKey(Tarifa, on_delete=models.PROTECT, related_name="locales", null=True, blank=True)
    kw_contratados = models.DecimalField(
        "potencia contratada (kW)", max_digits=7, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.1"))],
    )
    punta = models.CharField("clasificación de potencia", max_length=10, choices=PUNTA, default="PRESENTE")

    # Precios copiados de la boleta. Si están, reemplazan a la tarifa oficial cargada.
    precio_kwh_propio = models.DecimalField(
        "precio por kWh ($)", max_digits=8, decimal_places=3, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.001"))],
    )
    cargo_fijo_propio = models.DecimalField(
        "cargo fijo al mes ($)", max_digits=10, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal(0))],
    )
    precio_kw_propio = models.DecimalField(
        "precio por kW de potencia ($)", max_digits=10, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal(0))],
    )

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
    def opcion(self):
        if self.opcion_tarifa == "NO_SE" and self.tarifa:
            return self.tarifa.codigo
        return self.opcion_tarifa

    @property
    def usa_precios_propios(self):
        return self.precio_kwh_propio is not None

    @property
    def precio_kwh(self):
        if self.usa_precios_propios:
            return self.precio_kwh_propio
        return self.tarifa.precio_kwh if self.tarifa else None

    @property
    def cargo_fijo(self):
        if self.usa_precios_propios:
            return self.cargo_fijo_propio
        return self.tarifa.cargo_fijo if self.tarifa else None

    @property
    def precio_kw(self):
        if self.usa_precios_propios:
            return self.precio_kw_propio
        if not self.tarifa:
            return None
        return self.tarifa.potencia_presente if self.punta == "PRESENTE" else self.tarifa.potencia_parcial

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
