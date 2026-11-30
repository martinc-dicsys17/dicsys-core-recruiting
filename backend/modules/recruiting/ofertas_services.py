"""Ofertas laborales de Recruiting: el registro de las que realmente se enviaron (tabla recruiting_ofertas).

La postulación es el par búsqueda + candidato (GestionBusqueda). Una postulación puede tener varias ofertas, pero solo
una Pendiente a la vez; las ya respondidas no se tocan, así queda el historial. Las puede registrar y responder
cualquier usuario de Recruiting con el ítem Pipeline salvo el grupo EXTERNOS (como mover de etapa). Todo se valida
acá, además de lo que valide la pantalla.
"""

import uuid
from typing import List, Optional

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.utils import utc_now
from backend.modules.recruiting.models import GestionBusqueda, Oferta, fecha_hoy
from backend.modules.recruiting.schemas import OfertaCrear, OfertaResponder
from backend.modules.recruiting.services import CandidatoService, OportunidadService
from backend.modules.usuarios.models import Usuario

MENSAJE_EXTERNOS = "Los usuarios del grupo EXTERNOS no pueden registrar ni consultar ofertas"


class OfertaService:
    @staticmethod
    def _consulta(db: Session, empresa_id: uuid.UUID):
        return db.query(Oferta).filter(Oferta.empresa_id == empresa_id, Oferta.deleted_at.is_(None))

    @staticmethod
    def _acceso(db: Session, empresa_id: uuid.UUID, oportunidad_id: uuid.UUID, current_user: Usuario):
        """La búsqueda de la empresa activa a la que el usuario puede acceder (404 si no existe o es de otra empresa)."""
        OportunidadService.exigir_no_externo(db, empresa_id, current_user, MENSAJE_EXTERNOS)
        return OportunidadService.get_by_id(db, empresa_id, oportunidad_id, current_user=current_user)

    @staticmethod
    def de_la_busqueda(db: Session, empresa_id: uuid.UUID, oportunidad_id: uuid.UUID, current_user: Usuario) -> List[Oferta]:
        """Todas las ofertas de la búsqueda, de la más reciente a la más antigua."""
        solicitud = OfertaService._acceso(db, empresa_id, oportunidad_id, current_user)
        return (
            OfertaService._consulta(db, empresa_id)
            .filter(Oferta.oportunidad_id == solicitud.id)
            .order_by(Oferta.fecha_envio.desc(), Oferta.created_at.desc())
            .all()
        )

    @staticmethod
    def historial(
        db: Session, empresa_id: uuid.UUID, oportunidad_id: uuid.UUID, candidato_id: uuid.UUID, current_user: Usuario
    ) -> List[Oferta]:
        """Ofertas de una postulación, de la más reciente a la más antigua (también si fue descartada después)."""
        solicitud = OfertaService._acceso(db, empresa_id, oportunidad_id, current_user)
        candidato = CandidatoService.get_by_id(db, empresa_id, str(candidato_id), current_user=current_user)
        return (
            OfertaService._consulta(db, empresa_id)
            .filter(Oferta.oportunidad_id == solicitud.id, Oferta.candidato_id == candidato.id)
            .order_by(Oferta.fecha_envio.desc(), Oferta.created_at.desc())
            .all()
        )

    @staticmethod
    def registrar(
        db: Session,
        empresa_id: uuid.UUID,
        oportunidad_id: uuid.UUID,
        candidato_id: uuid.UUID,
        datos: OfertaCrear,
        current_user: Usuario,
    ) -> Oferta:
        solicitud = OfertaService._acceso(db, empresa_id, oportunidad_id, current_user)
        OportunidadService.validar_no_ganada(solicitud)
        candidato = CandidatoService.validar_operable(db, empresa_id, str(candidato_id), current_user=current_user)
        CandidatoService.exigir_fuera_de_blacklist(
            candidato, "No se puede registrar una oferta a un candidato que está en Blacklist"
        )
        postulacion = (
            db.query(GestionBusqueda)
            .filter(
                GestionBusqueda.empresa_id == empresa_id,
                GestionBusqueda.oportunidad_id == solicitud.id,
                GestionBusqueda.candidato_id == candidato.id,
                GestionBusqueda.activo.is_(True),
                GestionBusqueda.deleted_at.is_(None),
            )
            .first()
        )
        if postulacion is None:
            raise HTTPException(status_code=404, detail="El candidato no tiene una postulación vigente en esta búsqueda.")
        if (postulacion.estado or "").strip().lower() == "descartado" or (
            (postulacion.etapa_actual or "").strip().lower() in ("descartado", "descartados")
        ):
            raise HTTPException(status_code=409, detail="No se puede registrar una oferta a un candidato descartado.")
        if datos.fecha_envio > fecha_hoy():
            raise HTTPException(status_code=400, detail="La fecha de envío no puede ser futura.")
        if postulacion.created_at and datos.fecha_envio < postulacion.created_at.date():
            raise HTTPException(
                status_code=400, detail="La fecha de envío no puede ser anterior a la postulación del candidato."
            )
        pendiente = (
            OfertaService._consulta(db, empresa_id)
            .filter(
                Oferta.oportunidad_id == solicitud.id, Oferta.candidato_id == candidato.id, Oferta.estado == "Pendiente"
            )
            .first()
        )
        if pendiente is not None:
            raise HTTPException(
                status_code=409,
                detail="Ya hay una oferta pendiente para esta postulación: registrá su respuesta antes de cargar otra.",
            )

        email = getattr(current_user, "email", None)
        oferta = Oferta(
            empresa_id=empresa_id,
            oportunidad_id=solicitud.id,
            candidato_id=candidato.id,
            fecha_envio=datos.fecha_envio,
            estado="Pendiente",
            registrado_por=email,
            updated_by=email,
        )
        db.add(oferta)
        try:
            db.commit()
        except IntegrityError:
            # Dos pedidos a la vez: el índice único de «una Pendiente por postulación» corta al segundo
            db.rollback()
            raise HTTPException(status_code=409, detail="Ya hay una oferta pendiente para esta postulación.")
        db.refresh(oferta)
        return oferta

    @staticmethod
    def responder(
        db: Session, empresa_id: uuid.UUID, oferta_id: uuid.UUID, datos: OfertaResponder, current_user: Usuario
    ) -> Oferta:
        oferta: Optional[Oferta] = OfertaService._consulta(db, empresa_id).filter(Oferta.id == oferta_id).first()
        if oferta is None:
            raise HTTPException(status_code=404, detail="La oferta no existe.")
        OfertaService._acceso(db, empresa_id, oferta.oportunidad_id, current_user)
        if oferta.estado != "Pendiente":
            raise HTTPException(
                status_code=409, detail=f"La oferta ya fue {oferta.estado.lower()}: no se puede modificar su respuesta."
            )
        if datos.fecha_respuesta < oferta.fecha_envio:
            raise HTTPException(status_code=400, detail="La fecha de respuesta no puede ser anterior al envío de la oferta.")
        if datos.fecha_respuesta > fecha_hoy():
            raise HTTPException(status_code=400, detail="La fecha de respuesta no puede ser futura.")
        oferta.estado = datos.estado
        oferta.fecha_respuesta = datos.fecha_respuesta
        oferta.updated_by = getattr(current_user, "email", None)
        oferta.updated_at = utc_now()
        db.commit()
        db.refresh(oferta)
        return oferta
