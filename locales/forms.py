from django import forms
from django.db import transaction
from django.db.models import Q

from dispositivos.forms import EmpresaFormMixin

from . import tarifas
from .models import Horario, Local, Tarifa


class TarifaField(forms.ModelChoiceField):
    def label_from_instance(self, tarifa):
        return f"{tarifa.get_distribuidora_display()} {tarifa.codigo}, {tarifa.detalle}"


class LocalForm(EmpresaFormMixin, forms.ModelForm):
    """Datos del local y un tramo de horario por día. Un día vacío significa cerrado."""

    class Meta:
        model = Local
        fields = [
            "nombre", "rubro", "comuna", "direccion", "distribuidora", "opcion_tarifa", "tarifa",
            "kw_contratados", "punta", "precio_kwh_propio", "cargo_fijo_propio", "precio_kw_propio",
            "trabajadores", "instalacion_declarada",
        ]
        help_texts = {
            "comuna": "Con ella mostramos las tarifas de tu zona.",
            "direccion": "Opcional. En una comuna puede haber dos distribuidoras o tipos de red según la calle: tu boleta lo confirma.",
            "distribuidora": "La empresa que emite tu boleta.",
            "opcion_tarifa": "Aparece en tu boleta como BT2, BT3 u otra.",
            "tarifa": "Si no sabes tu tipo de red, pregúntalo a la distribuidora. Si tu tarifa no aparece, copia tus precios más abajo.",
            "kw_contratados": "Aparece en tu boleta. En BT3 usa la demanda leída.",
            "punta": "También aparece en tu boleta.",
            "precio_kwh_propio": "Suma los cargos que se cobran por kWh, con IVA.",
            "cargo_fijo_propio": "Con IVA.",
            "precio_kw_propio": "Con IVA. Es el valor de un kW, no el total cobrado.",
            "trabajadores": "Sirve para mostrarte las obligaciones que te corresponden.",
        }
        field_classes = {"tarifa": TarifaField}
        labels = {"tarifa": "tarifa oficial y tipo de red"}
        error_messages = {"tarifa": {"invalid_choice": "Esa tarifa no es de tu comuna. Elige otra."}}
        widgets = {"comuna": forms.TextInput(attrs={"list": "comunas", "autocomplete": "off"})}

    GRUPOS = [
        ("Tu local", ["nombre", "rubro", "comuna", "direccion"]),
        ("Datos de tu boleta", ["distribuidora", "opcion_tarifa", "tarifa", "kw_contratados", "punta"]),
        ("Precios de tu boleta (si tu tarifa no está en la lista)",
         ["precio_kwh_propio", "cargo_fijo_propio", "precio_kw_propio"]),
        ("Seguridad y personas", ["trabajadores", "instalacion_declarada"]),
    ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["instalacion_declarada"].label = "¿Tiene certificado TE1 de la instalación eléctrica?"
        self.comunas = tarifas.comunas()
        escrita = self.data.get(self.add_prefix("comuna")) if self.is_bound else self.initial.get("comuna")
        self.comuna = tarifas.nombre_oficial(escrita or "")
        self.vigentes = Tarifa.objects.vigentes().filter(comuna=self.comuna).exclude(comuna="")
        # La que ya tenía el local sigue disponible aunque no sea la última de su comuna.
        actual = Q(pk=self.instance.tarifa_id, comuna__in=["", self.comuna])
        self.fields["tarifa"].queryset = Tarifa.objects.filter(Q(pk__in=self.vigentes.values("pk")) | actual)
        self.fields["tarifa"].empty_label = "Sin elegir"
        actuales = {h.dia: h for h in self.instance.horarios.all()} if self.instance.pk else {}
        for dia, nombre in Horario.DIAS:
            for campo in ("abre", "cierra"):
                self.fields[f"{campo}_{dia}"] = forms.TimeField(
                    required=False, label=f"{nombre}: {campo}",
                    initial=getattr(actuales.get(dia), campo, None),
                    widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
                )

    def grupos(self):
        return [(titulo, [self[n] for n in nombres]) for titulo, nombres in self.GRUPOS]

    def filas_horario(self):
        return [(nombre, self[f"abre_{dia}"], self[f"cierra_{dia}"]) for dia, nombre in Horario.DIAS]

    def clean_comuna(self):
        return tarifas.nombre_oficial(self.cleaned_data["comuna"])

    def clean(self):
        cleaned = super().clean()
        if not self.instance.organization_id:
            self.instance.organization = self.user.organization
        self._revisar_tarifa(cleaned)
        propios = ("cargo_fijo_propio", "precio_kw_propio")
        if cleaned.get("precio_kwh_propio") is None and any(cleaned.get(c) is not None for c in propios):
            if "precio_kwh_propio" not in self.errors:
                self.add_error("precio_kwh_propio", "Falta este precio para usar los de tu boleta.")
        for dia, nombre in Horario.DIAS:
            abre, cierra = cleaned.get(f"abre_{dia}"), cleaned.get(f"cierra_{dia}")
            con_error = f"abre_{dia}" in self.errors or f"cierra_{dia}" in self.errors
            if (abre is None) != (cierra is None) and not con_error:
                self.add_error(f"cierra_{dia}", f"{nombre}: completa la apertura y el cierre.")
        return cleaned

    def _revisar_tarifa(self, cleaned):
        tarifa, empresa, opcion = (cleaned.get(c) for c in ("tarifa", "distribuidora", "opcion_tarifa"))
        if tarifa:
            if empresa not in (None, "NO_SE", tarifa.distribuidora):
                self.add_error("tarifa", f"Es de {tarifa.get_distribuidora_display()} y elegiste otra distribuidora.")
            if opcion not in (None, "NO_SE", tarifa.codigo):
                self.add_error("tarifa", f"Es {tarifa.codigo} y elegiste otro tipo de tarifa.")
            if empresa == "NO_SE" and tarifa.distribuidora in dict(Local._meta.get_field("distribuidora").choices):
                cleaned["distribuidora"] = tarifa.distribuidora
            if opcion == "NO_SE":
                cleaned["opcion_tarifa"] = tarifa.codigo
        elif "tarifa" not in self.errors:
            # Si solo hay una posible, no hace falta elegirla. Si hay varias redes, decide la persona.
            posibles = list(self.vigentes.filter(distribuidora=empresa, codigo=opcion)[:2])
            if len(posibles) == 1:
                cleaned["tarifa"] = posibles[0]

    @transaction.atomic
    def save(self, commit=True):
        local = super().save(commit=commit)
        if commit:
            local.horarios.all().delete()
            Horario.objects.bulk_create(
                Horario(local=local, dia=dia, abre=self.cleaned_data[f"abre_{dia}"],
                        cierra=self.cleaned_data[f"cierra_{dia}"])
                for dia, _ in Horario.DIAS if self.cleaned_data.get(f"abre_{dia}") is not None
            )
        return local
