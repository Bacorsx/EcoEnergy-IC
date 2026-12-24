"""Separación de datos entre empresas (multitenencia)."""


def limitar_a_empresa(queryset, user, campo="organization"):
    """
    Deja solo los registros de la empresa del usuario.

    `campo` es el camino hasta la organización; por ejemplo, para una medición
    es "product__organization".

    - Superusuario: ve todo, porque administra la plataforma.
    - Usuario sin empresa: no ve nada. Ante la duda, se niega el acceso.
    """
    if user.is_superuser:
        return queryset
    if not user.organization_id:
        return queryset.none()
    return queryset.filter(**{campo: user.organization_id})
