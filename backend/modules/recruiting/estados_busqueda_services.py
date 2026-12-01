"""Estado de las búsquedas de Recruiting: el único lugar que lo cambia y deja su historial.

Cada cambio de estado de una búsqueda (alta, suspensión, reapertura, cancelación, cierre como Ganada) pasa por
`EstadoBusquedaService`: valida la regla, cambia `recruiting_oportunidades.estado` y agrega la fila de
`recruiting_historial_estados_busqueda` con el usuario, la fecha y hora y el motivo. No hace commit: quien llama confirma
(o revierte) la transacción completa, así el estado y su historial se guardan juntos o no se guarda ninguno.

Este módulo no importa `services.py` (lo importa él), para que `OportunidadService` pueda usarlo sin ciclos.
"""

import uuid
from typing import Dict, Iterable, List, Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.core.utils import utc_now
from backend.modules.recruiting.models import (
    CATEGORIAS_MOTIVO_ESTADO_BUSQUEDA,
    ESTADOS_BUSQUEDA,
    GestionBusqueda,
    HistorialEstadoBusqueda,
    Solicitud,
)
from backend.modules.usuarios.models import Usuario

ESTADO_ABIERTA = "Abierta"
ESTADO_GANADA = "Ganada"
ESTADO_CANCELADA = "Cancelada"
ESTADO_SUSPENDIDA = "Suspendida"
# Estados en los que se puede dar de alta una búsqueda: Ganada solo se alcanza por las incorporaciones (o el cierre
# anticipado). Dar de alta una búsqueda ya Suspendida o Cancelada no es suspenderla ni cancelarla: no pide motivo.
ESTADOS_DE_ALTA = ("Abierta", "Pre-ingreso", "Suspendida", "Cancelada")
# Estados a los que no se llega sin decir por qué
ESTADOS_CON_MOTIVO_OBLIGATORIO = (ESTADO_SUSPENDIDA, ESTADO_CANCELADA)
MAX_DESCRIPCION = 1000

MENSAJE_BUSQUEDA_GANADA = "La búsqueda está Ganada y cerrada: no admite cambios en su proceso de selección."
CIERRE_VACANTES_CUBIERTAS = "vacantes_cubiertas"
CIERRE_ANTICIPADO = "anticipado"


def descripcion_cierre_automatico(vacantes: int) -> str:
    return f"Cierre automático: se cubrieron todas las vacantes ({vacantes} de {vacantes})."


def exigir_incorporacion_no_confirmada(gestion: GestionBusqueda, accion: str) -> None:
    """Una persona con la incorporación confirmada ya ocupa una vacante: no se la descarta, desvincula ni rechaza (409).
    La fecha se puede corregir, pero la incorporación no se deshace por estas vías."""
    if gestion is not None and gestion.fecha_incorporacion is not None:
        raise HTTPException(
            status_code=409,
            detail=f"No se puede {accion}: el candidato tiene su incorporación confirmada en esta búsqueda.",
        )


def tipo_de_cierre(estado: Optional[str], vacantes: int, cubiertas: int) -> Optional[str]:
    """Cómo se cerró una búsqueda Ganada: porque cubrió todas sus vacantes o anticipadamente, con vacantes pendientes."""
    if (estado or "").strip().casefold() != ESTADO_GANADA.casefold():
        return None
    return CIERRE_VACANTES_CUBIERTAS if cubiertas >= vacantes else CIERRE_ANTICIPADO


class EstadoBusquedaService:
    """Cambios de estado de las búsquedas y su historial."""

    # ---- vacantes -----------------------------------------------------------------------------------------------

    @staticmethod
    def vacantes_cubiertas(db: Session, empresa_id: uuid.UUID, oportunidad_ids: Iterable[uuid.UUID]) -> Dict[uuid.UUID, int]:
        """Vacantes cubiertas de cada búsqueda: las postulaciones vigentes con la incorporación confirmada. Se cuentan
        siempre desde ahí (no hay un contador aparte que se pueda desincronizar)."""
        ids = list(oportunidad_ids)
        cubiertas = {i: 0 for i in ids}
        if not ids:
            return cubiertas
        filas = (
            db.query(GestionBusqueda.oportunidad_id, func.count(GestionBusqueda.id))
            .filter(
                GestionBusqueda.empresa_id == empresa_id,
                GestionBusqueda.oportunidad_id.in_(ids),
                GestionBusqueda.activo.is_(True),
                GestionBusqueda.deleted_at.is_(None),
                GestionBusqueda.fecha_incorporacion.isnot(None),
            )
            .group_by(GestionBusqueda.oportunidad_id)
            .all()
        )
        for oportunidad_id, cantidad in filas:
            cubiertas[oportunidad_id] = int(cantidad)
        return cubiertas

    @staticmethod
    def vacantes_de(solicitud: Solicitud) -> int:
        return int(solicitud.vacantes or 1)

    # ---- validación del motivo ----------------------------------------------------------------------------------

    @staticmethod
    def normalizar_motivo(
        estado_nuevo: str, categoria: Optional[str], descripcion: Optional[str], *, obligatorio: Optional[bool] = None
    ) -> tuple[Optional[str], Optional[str]]:
        """Categoría y descripción listas para guardar. La categoría es una de las del modelo (con la misma clave que
        acepta PostgreSQL) y es obligatoria al suspender o cancelar; la descripción es siempre opcional."""
        categoria_limpia = (categoria or "").strip() or None
        descripcion_limpia = " ".join((descripcion or "").split()) or None
        if categoria_limpia is not None and categoria_limpia not in CATEGORIAS_MOTIVO_ESTADO_BUSQUEDA:
            raise HTTPException(
                status_code=400,
                detail=f"Categoría de motivo «{categoria_limpia}» no válida. "
                f"Opciones: {', '.join(CATEGORIAS_MOTIVO_ESTADO_BUSQUEDA)}.",
            )
        if descripcion_limpia is not None and len(descripcion_limpia) > MAX_DESCRIPCION:
            raise HTTPException(
                status_code=400, detail=f"La descripción del motivo admite hasta {MAX_DESCRIPCION} caracteres."
            )
        exige = estado_nuevo in ESTADOS_CON_MOTIVO_OBLIGATORIO if obligatorio is None else obligatorio
        if exige and categoria_limpia is None:
            raise HTTPException(
                status_code=400,
                detail=f"Para pasar la búsqueda a «{estado_nuevo}» indicá la categoría del motivo.",
            )
        return categoria_limpia, descripcion_limpia

    # ---- cambios --------------------------------------------------------------------------------------------------

    @staticmethod
    def registrar_alta(db: Session, solicitud: Solicitud, usuario: Optional[Usuario]) -> HistorialEstadoBusqueda:
        """El primer movimiento de una búsqueda: nace en su estado inicial (sin estado anterior). No se da de alta una
        búsqueda Ganada."""
        if solicitud.estado not in ESTADOS_DE_ALTA:
            raise HTTPException(
                status_code=400,
                detail=f"Una búsqueda no se crea en estado «{solicitud.estado}»: se cierra como Ganada al cubrir sus "
                "vacantes o con el cierre anticipado.",
            )
        db.flush()  # asegura el id de la búsqueda nueva
        ahora = utc_now()
        movimiento = HistorialEstadoBusqueda(
            empresa_id=solicitud.empresa_id,
            oportunidad_id=solicitud.id,
            estado_anterior=None,
            estado_nuevo=solicitud.estado,
            fecha_cambio=ahora,
            usuario_id=getattr(usuario, "id", None),
        )
        db.add(movimiento)
        return movimiento

    @staticmethod
    def cambiar(
        db: Session,
        solicitud: Solicitud,
        estado_nuevo: str,
        usuario: Optional[Usuario],
        *,
        categoria: Optional[str] = None,
        descripcion: Optional[str] = None,
        automatico: bool = False,
    ) -> Optional[HistorialEstadoBusqueda]:
        """Pasa la búsqueda a `estado_nuevo` y agrega su movimiento al historial. Devuelve None, sin tocar nada, si ya
        estaba en ese estado (no se registran movimientos que no cambian nada). No hace commit.

        Reglas: una Ganada está cerrada; suspender o cancelar exige la categoría del motivo; cerrar como Ganada a mano es
        el cierre anticipado (exige categoría y al menos una incorporación confirmada, y vacantes todavía pendientes);
        el cierre al cubrir todas las vacantes (`automatico`) no lleva categoría."""
        if estado_nuevo not in ESTADOS_BUSQUEDA:
            raise HTTPException(
                status_code=400,
                detail=f"Estado «{estado_nuevo}» no válido. Opciones: {', '.join(ESTADOS_BUSQUEDA)}.",
            )
        anterior = solicitud.estado
        if anterior == estado_nuevo:
            return None
        if (anterior or "").strip().casefold() == ESTADO_GANADA.casefold():
            raise HTTPException(status_code=409, detail=MENSAJE_BUSQUEDA_GANADA)

        if automatico:
            categoria_final, descripcion_final = None, descripcion
        else:
            categoria_final, descripcion_final = EstadoBusquedaService.normalizar_motivo(
                estado_nuevo, categoria, descripcion, obligatorio=True if estado_nuevo == ESTADO_GANADA else None
            )
            if estado_nuevo == ESTADO_GANADA:
                vacantes = EstadoBusquedaService.vacantes_de(solicitud)
                cubiertas = EstadoBusquedaService.vacantes_cubiertas(db, solicitud.empresa_id, [solicitud.id])[solicitud.id]
                if cubiertas == 0:
                    raise HTTPException(
                        status_code=400,
                        detail="No se puede cerrar como Ganada una búsqueda sin incorporaciones confirmadas: "
                        "confirmá al menos una o cancelá la búsqueda.",
                    )
                if cubiertas >= vacantes:
                    raise HTTPException(
                        status_code=409, detail="La búsqueda ya cubrió todas sus vacantes: se cierra sola."
                    )

        ahora = utc_now()
        solicitud.estado = estado_nuevo
        solicitud.updated_at = ahora
        solicitud.updated_by = getattr(usuario, "email", None)
        movimiento = HistorialEstadoBusqueda(
            empresa_id=solicitud.empresa_id,
            oportunidad_id=solicitud.id,
            estado_anterior=anterior,
            estado_nuevo=estado_nuevo,
            fecha_cambio=ahora,
            usuario_id=getattr(usuario, "id", None),
            motivo_categoria=categoria_final,
            motivo_descripcion=descripcion_final,
        )
        db.add(movimiento)
        db.flush()
        return movimiento

    @staticmethod
    def cerrar_si_cubrio_las_vacantes(
        db: Session, solicitud: Solicitud, usuario: Optional[Usuario]
    ) -> Optional[HistorialEstadoBusqueda]:
        """Cierra la búsqueda como Ganada, en la misma transacción, cuando las incorporaciones confirmadas igualan a sus
        vacantes. Con menos no hace nada (el primer ingreso ya no la cierra)."""
        vacantes = EstadoBusquedaService.vacantes_de(solicitud)
        cubiertas = EstadoBusquedaService.vacantes_cubiertas(db, solicitud.empresa_id, [solicitud.id])[solicitud.id]
        if cubiertas < vacantes or (solicitud.estado or "").strip().casefold() == ESTADO_GANADA.casefold():
            return None
        return EstadoBusquedaService.cambiar(
            db, solicitud, ESTADO_GANADA, usuario, descripcion=descripcion_cierre_automatico(vacantes), automatico=True
        )

    # ---- consulta -------------------------------------------------------------------------------------------------

    @staticmethod
    def historial(db: Session, empresa_id: uuid.UUID, oportunidad_id: uuid.UUID) -> List[dict]:
        """Cronología de la búsqueda, del cambio más antiguo al más reciente, con el nombre de quien lo hizo."""
        filas = (
            db.query(HistorialEstadoBusqueda, Usuario)
            .outerjoin(Usuario, Usuario.id == HistorialEstadoBusqueda.usuario_id)
            .filter(
                HistorialEstadoBusqueda.empresa_id == empresa_id,
                HistorialEstadoBusqueda.oportunidad_id == oportunidad_id,
            )
            .order_by(HistorialEstadoBusqueda.fecha_cambio.asc(), HistorialEstadoBusqueda.created_at.asc())
            .all()
        )
        resultado = []
        for movimiento, usuario in filas:
            nombre = " ".join(filter(None, [usuario.nombre, usuario.apellido])) if usuario else None
            resultado.append(
                {
                    "id": movimiento.id,
                    "estado_anterior": movimiento.estado_anterior,
                    "estado_nuevo": movimiento.estado_nuevo,
                    "fecha_cambio": movimiento.fecha_cambio,
                    "usuario_id": movimiento.usuario_id,
                    "usuario_nombre": nombre or (usuario.email if usuario else None),
                    "motivo_categoria": movimiento.motivo_categoria,
                    "motivo_descripcion": movimiento.motivo_descripcion,
                    # Ganada sin categoría = cerrada sola al cubrir las vacantes; con categoría, cierre anticipado
                    "cierre": (
                        (CIERRE_ANTICIPADO if movimiento.motivo_categoria else CIERRE_VACANTES_CUBIERTAS)
                        if movimiento.estado_nuevo == ESTADO_GANADA
                        else None
                    ),
                }
            )
        return resultado
