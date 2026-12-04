"""Aviso al líder en «Entrevista Líder Dicsys»: a quién se le avisa, para mostrarlo en la UI antes de confirmar.

Usa la misma búsqueda de líder que el mail (`PipelineService._email_del_lider`), así lo que se muestra y lo que se envía no
pueden diferir. Esa función devuelve None sin decir por qué; este módulo solo agrega el motivo.
"""

import uuid
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from backend.modules.recruiting.models import RecruitingLider
from backend.modules.recruiting.pipeline_services import PipelineService
from backend.modules.recruiting.services import OportunidadService
from backend.modules.usuarios.models import Usuario


class AvisoLiderResponse(BaseModel):
    """`con_email`: se envía; `sin_lider`: la búsqueda no tiene líder asignado; `no_en_catalogo`: tiene un nombre que no
    está en el catálogo de líderes; `sin_email`: el líder no tiene email; `ambiguo`: el nombre coincide con más de un
    líder del catálogo."""

    model_config = ConfigDict(extra="forbid")

    estado: Literal["con_email", "sin_lider", "no_en_catalogo", "sin_email", "ambiguo"]
    lider_nombre: Optional[str] = None
    lider_email: Optional[str] = None


def _clave(nombre: Optional[str]) -> str:
    return " ".join((nombre or "").split()).lower()


class AvisoLiderService:
    @staticmethod
    def consultar(
        db: Session, empresa_id: uuid.UUID, oportunidad_id: uuid.UUID, current_user: Usuario
    ) -> AvisoLiderResponse:
        """Resuelve el aviso de la búsqueda (404 si no existe o es de otra empresa; 403 al grupo EXTERNOS, que no mueve
        etapas y no ve los datos de los líderes)."""
        OportunidadService.exigir_no_externo(
            db, empresa_id, current_user, "Los usuarios del grupo EXTERNOS no pueden consultar al líder de la búsqueda"
        )
        solicitud = OportunidadService.get_by_id(db, empresa_id, oportunidad_id, current_user=current_user)
        nombre = solicitud.lider_nombre
        lider = PipelineService._email_del_lider(db, nombre)
        if lider is not None:
            return AvisoLiderResponse(estado="con_email", lider_nombre=lider[0], lider_email=lider[1])

        # None: sin nombre, fuera del catálogo, nombre ambiguo o líder sin email. Se distingue solo para informar.
        clave = _clave(nombre)
        coinciden = (
            [lider_cat for lider_cat in db.query(RecruitingLider).all() if _clave(lider_cat.nombre) == clave]
            if clave
            else []
        )
        if len(coinciden) > 1:
            return AvisoLiderResponse(estado="ambiguo", lider_nombre=nombre)
        if len(coinciden) == 1:
            return AvisoLiderResponse(estado="sin_email", lider_nombre=coinciden[0].nombre)
        if not clave:
            return AvisoLiderResponse(estado="sin_lider")
        return AvisoLiderResponse(estado="no_en_catalogo", lider_nombre=nombre.strip())
