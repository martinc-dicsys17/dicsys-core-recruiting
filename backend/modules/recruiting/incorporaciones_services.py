"""Incorporación real de una postulación de Recruiting: cuándo la persona empezó a trabajar.

Llegar a la etapa Ingreso del Pipeline no es haber empezado: la incorporación se confirma aparte, con su fecha real, sobre
la postulación (la fila de recruiting_gestionBusqueda: candidato + búsqueda). Cada confirmación o corrección deja su fila
en recruiting_historial_incorporaciones, con el usuario de la sesión.

Con varias vacantes, cada postulación lleva su propia fecha; las vacantes cubiertas son las postulaciones con fecha
confirmada. La búsqueda se cierra como Ganada, en la misma transacción, al confirmar la última vacante; no se pueden
confirmar más incorporaciones que vacantes. Las confirmaciones de una misma búsqueda se hacen de a una (se bloquea su
fila), así dos pedidos simultáneos no pasan el cupo ni confirman dos veces la misma postulación.

Las puede hacer cualquier usuario de Recruiting con el ítem Pipeline salvo el grupo EXTERNOS (como mover de etapa). Todo
se valida acá, además de lo que valide la pantalla.
"""

import uuid
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.core.utils import utc_now
from backend.modules.recruiting.estados_busqueda_services import (
    ESTADO_CANCELADA,
    EstadoBusquedaService,
)
from backend.modules.recruiting.models import GestionBusqueda, HistorialIncorporacion, Solicitud, fecha_hoy
from backend.modules.recruiting.pipeline_services import PipelineService
from backend.modules.recruiting.schemas import IncorporacionConfirmar, IncorporacionCorregir
from backend.modules.recruiting.services import CandidatoService, OportunidadService
from backend.modules.usuarios.models import Usuario

MENSAJE_EXTERNOS = "Los usuarios del grupo EXTERNOS no pueden confirmar ni corregir incorporaciones"


def _es_ingreso(etapa: Optional[str]) -> bool:
    return PipelineService.normalizar_nombre_etapa(etapa) == "Ingreso"


def _nombre(usuario: Optional[Usuario]) -> Optional[str]:
    if usuario is None:
        return None
    return " ".join(filter(None, [usuario.nombre, usuario.apellido])) or usuario.email


class IncorporacionService:
    # ---- acceso -----------------------------------------------------------------------------------------------------

    @staticmethod
    def _busqueda(
        db: Session, empresa_id: uuid.UUID, oportunidad_id: uuid.UUID, current_user: Usuario, bloquear: bool = False
    ) -> Solicitud:
        """La búsqueda de la empresa activa a la que el usuario puede acceder (404 si no existe o es de otra empresa)."""
        OportunidadService.exigir_no_externo(db, empresa_id, current_user, MENSAJE_EXTERNOS)
        return OportunidadService.get_by_id(db, empresa_id, oportunidad_id, current_user=current_user, bloquear=bloquear)

    @staticmethod
    def _postulacion(
        db: Session,
        empresa_id: uuid.UUID,
        solicitud: Solicitud,
        candidato_id: uuid.UUID,
        current_user: Usuario,
        bloquear: bool = False,
    ) -> GestionBusqueda:
        """La postulación vigente del candidato en la búsqueda (404 si no la tiene)."""
        candidato = CandidatoService.validar_operable(db, empresa_id, str(candidato_id), current_user=current_user)
        consulta = db.query(GestionBusqueda).filter(
            GestionBusqueda.empresa_id == empresa_id,
            GestionBusqueda.oportunidad_id == solicitud.id,
            GestionBusqueda.candidato_id == candidato.id,
            GestionBusqueda.activo.is_(True),
            GestionBusqueda.deleted_at.is_(None),
        )
        if bloquear:
            consulta = consulta.with_for_update(of=GestionBusqueda).populate_existing()
        gestion = consulta.first()
        if gestion is None:
            raise HTTPException(status_code=404, detail="El candidato no tiene una postulación vigente en esta búsqueda.")
        return gestion

    # ---- validaciones -----------------------------------------------------------------------------------------------

    @staticmethod
    def _validar_fecha(fecha, solicitud: Solicitud) -> None:
        """La incorporación ya ocurrió (no puede ser futura) y no es anterior a la apertura de la búsqueda."""
        if fecha > fecha_hoy():
            raise HTTPException(status_code=400, detail="La fecha de incorporación no puede ser futura.")
        if solicitud.fecha_creacion and fecha < solicitud.fecha_creacion:
            raise HTTPException(
                status_code=400, detail="La fecha de incorporación no puede ser anterior a la apertura de la búsqueda."
            )

    @staticmethod
    def _cubiertas(db: Session, solicitud: Solicitud) -> int:
        return EstadoBusquedaService.vacantes_cubiertas(db, solicitud.empresa_id, [solicitud.id])[solicitud.id]

    # ---- consulta ---------------------------------------------------------------------------------------------------

    @staticmethod
    def _respuesta(
        db: Session, solicitud: Solicitud, gestion: GestionBusqueda, cerrada_por_esta_operacion: bool = False
    ) -> dict:
        historial = (
            db.query(HistorialIncorporacion, Usuario)
            .outerjoin(Usuario, Usuario.id == HistorialIncorporacion.usuario_id)
            .filter(
                HistorialIncorporacion.empresa_id == solicitud.empresa_id,
                HistorialIncorporacion.gestion_id == gestion.id,
            )
            .order_by(HistorialIncorporacion.fecha_modificacion.asc(), HistorialIncorporacion.id.asc())
            .all()
        )
        ids_usuarios = {gestion.ingreso_confirmado_por_id, gestion.fecha_incorporacion_actualizada_por_id} - {None}
        nombres = {
            u.id: _nombre(u) for u in db.query(Usuario).filter(Usuario.id.in_(ids_usuarios)).all()
        } if ids_usuarios else {}
        vacantes = EstadoBusquedaService.vacantes_de(solicitud)
        cubiertas = IncorporacionService._cubiertas(db, solicitud)
        confirmada = gestion.fecha_incorporacion is not None
        ganada = (solicitud.estado or "").strip().casefold() == "ganada"
        return {
            "gestion_id": gestion.id,
            "oportunidad_id": solicitud.id,
            "candidato_id": gestion.candidato_id,
            "etapa_actual": gestion.etapa_actual,
            "confirmable": (
                _es_ingreso(gestion.etapa_actual)
                and not confirmada
                and not ganada
                and solicitud.estado != ESTADO_CANCELADA
                and cubiertas < vacantes
            ),
            "confirmada": confirmada,
            "fecha_incorporacion": gestion.fecha_incorporacion,
            "ingreso_confirmado_at": gestion.ingreso_confirmado_at,
            "ingreso_confirmado_por_id": gestion.ingreso_confirmado_por_id,
            "ingreso_confirmado_por": nombres.get(gestion.ingreso_confirmado_por_id),
            "fecha_incorporacion_actualizada_at": gestion.fecha_incorporacion_actualizada_at,
            "fecha_incorporacion_actualizada_por_id": gestion.fecha_incorporacion_actualizada_por_id,
            "fecha_incorporacion_actualizada_por": nombres.get(gestion.fecha_incorporacion_actualizada_por_id),
            "historial": [
                {
                    "id": h.id,
                    "fecha_anterior": h.fecha_anterior,
                    "fecha_nueva": h.fecha_nueva,
                    "usuario_id": h.usuario_id,
                    "usuario_nombre": _nombre(u),
                    "fecha_modificacion": h.fecha_modificacion,
                    "motivo": h.motivo,
                }
                for h, u in historial
            ],
            "busqueda_estado": solicitud.estado,
            "vacantes": vacantes,
            "vacantes_cubiertas": cubiertas,
            "vacantes_pendientes": max(0, vacantes - cubiertas),
            "busqueda_cerrada_por_esta_operacion": cerrada_por_esta_operacion,
        }

    @staticmethod
    def obtener(
        db: Session, empresa_id: uuid.UUID, oportunidad_id: uuid.UUID, candidato_id: uuid.UUID, current_user: Usuario
    ) -> dict:
        """Estado de la incorporación de la postulación, con su historial de confirmación y correcciones."""
        solicitud = IncorporacionService._busqueda(db, empresa_id, oportunidad_id, current_user)
        gestion = IncorporacionService._postulacion(db, empresa_id, solicitud, candidato_id, current_user)
        return IncorporacionService._respuesta(db, solicitud, gestion)

    # ---- confirmar y corregir -----------------------------------------------------------------------------------------

    @staticmethod
    def confirmar(
        db: Session,
        empresa_id: uuid.UUID,
        oportunidad_id: uuid.UUID,
        candidato_id: uuid.UUID,
        datos: IncorporacionConfirmar,
        current_user: Usuario,
    ) -> dict:
        """Confirma por primera vez la incorporación: guarda la fecha real, quién y cuándo la confirmó, y su fila de
        auditoría; y si con ella quedan cubiertas todas las vacantes, cierra la búsqueda como Ganada. Todo en una
        transacción. 409 si ya estaba confirmada, el candidato no está en Ingreso, la búsqueda está cerrada o cancelada, o
        ya no quedan vacantes."""
        solicitud = IncorporacionService._busqueda(db, empresa_id, oportunidad_id, current_user, bloquear=True)
        gestion = IncorporacionService._postulacion(db, empresa_id, solicitud, candidato_id, current_user, bloquear=True)
        CandidatoService.exigir_fuera_de_blacklist(
            gestion.candidato, "No se puede confirmar la incorporación de un candidato que está en Blacklist"
        )

        if not _es_ingreso(gestion.etapa_actual):
            raise HTTPException(
                status_code=409,
                detail="Solo se puede confirmar la incorporación de un candidato que llegó a la etapa Ingreso.",
            )
        if gestion.fecha_incorporacion is not None:
            raise HTTPException(
                status_code=409,
                detail="La incorporación ya está confirmada. Para cambiar la fecha usá la corrección.",
            )
        vacantes = EstadoBusquedaService.vacantes_de(solicitud)
        cubiertas = IncorporacionService._cubiertas(db, solicitud)
        if cubiertas >= vacantes:
            raise HTTPException(
                status_code=409,
                detail=f"La búsqueda ya tiene confirmadas todas sus vacantes ({cubiertas} de {vacantes}): "
                "no se pueden registrar más incorporaciones.",
            )
        OportunidadService.validar_no_ganada(solicitud)
        if solicitud.estado == ESTADO_CANCELADA:
            raise HTTPException(
                status_code=409, detail="La búsqueda está Cancelada: no se pueden confirmar incorporaciones."
            )
        IncorporacionService._validar_fecha(datos.fecha_incorporacion, solicitud)

        ahora = utc_now()
        motivo = " ".join((datos.motivo or "").split()) or None
        try:
            gestion.fecha_incorporacion = datos.fecha_incorporacion
            gestion.ingreso_confirmado_at = ahora
            gestion.ingreso_confirmado_por_id = current_user.id
            gestion.updated_at = ahora
            gestion.updated_by = current_user.email
            db.add(
                HistorialIncorporacion(
                    empresa_id=empresa_id,
                    gestion_id=gestion.id,
                    fecha_anterior=None,
                    fecha_nueva=datos.fecha_incorporacion,
                    usuario_id=current_user.id,
                    fecha_modificacion=ahora,
                    motivo=motivo,
                )
            )
            db.flush()
            cierre = EstadoBusquedaService.cerrar_si_cubrio_las_vacantes(db, solicitud, current_user)
            db.commit()
        except Exception:
            db.rollback()
            raise
        db.refresh(gestion)
        db.refresh(solicitud)
        return IncorporacionService._respuesta(db, solicitud, gestion, cerrada_por_esta_operacion=cierre is not None)

    @staticmethod
    def corregir(
        db: Session,
        empresa_id: uuid.UUID,
        oportunidad_id: uuid.UUID,
        candidato_id: uuid.UUID,
        datos: IncorporacionCorregir,
        current_user: Usuario,
    ) -> dict:
        """Corrige la fecha de una incorporación confirmada: el motivo es obligatorio. Se conserva quién y cuándo la
        confirmó; se actualiza la fecha vigente y quién y cuándo la corrigió, y se agrega una fila de auditoría (la
        anterior no se toca). Se puede corregir aunque la búsqueda ya esté Ganada: no cambia las vacantes cubiertas."""
        solicitud = IncorporacionService._busqueda(db, empresa_id, oportunidad_id, current_user)
        gestion = IncorporacionService._postulacion(db, empresa_id, solicitud, candidato_id, current_user, bloquear=True)
        if gestion.fecha_incorporacion is None:
            raise HTTPException(
                status_code=409, detail="La incorporación todavía no está confirmada: confirmala antes de corregirla."
            )
        if datos.fecha_incorporacion == gestion.fecha_incorporacion:
            raise HTTPException(status_code=400, detail="La fecha es la misma que ya está confirmada.")
        IncorporacionService._validar_fecha(datos.fecha_incorporacion, solicitud)

        ahora = utc_now()
        try:
            anterior = gestion.fecha_incorporacion
            gestion.fecha_incorporacion = datos.fecha_incorporacion
            gestion.fecha_incorporacion_actualizada_at = ahora
            gestion.fecha_incorporacion_actualizada_por_id = current_user.id
            gestion.updated_at = ahora
            gestion.updated_by = current_user.email
            db.add(
                HistorialIncorporacion(
                    empresa_id=empresa_id,
                    gestion_id=gestion.id,
                    fecha_anterior=anterior,
                    fecha_nueva=datos.fecha_incorporacion,
                    usuario_id=current_user.id,
                    fecha_modificacion=ahora,
                    motivo=datos.motivo,
                )
            )
            db.commit()
        except Exception:
            db.rollback()
            raise
        db.refresh(gestion)
        return IncorporacionService._respuesta(db, solicitud, gestion)
