# Recruiting

Migración por pantallas del módulo original (`moduloRecluit/modulo-recluiter`, solo lectura mientras dure la
migración) al Core. Las pantallas se migran de a una y cada ítem del menú lleva su `ruta` recién cuando su pantalla
existe; los pendientes se ven como «Próx.».

Código: `backend/modules/recruiting/` (`models.py`, `routers.py`, `schemas.py`, `services.py`, más
`manager_dashboard.py`, `metricas_dashboard.py`, `pipeline_services.py`, `parametros_services.py`, `headline_cv.py`, `pdf_texto_cv.py`, `historial_cargas_services.py`, `curriculum_services.py`, `curriculum_cv.py` y `curriculum_pdf.py`) y
`frontend/modulos/recruiting/`. Permisos: `recruiting` y `recruiting.<ítem>`; cada endpoint exige el de su ítem.

| Ítem | Estado |
|---|---|
| Dashboard Recruiting (métricas, Vue; Manager Dashboard para el rol Administrador) | migrado (ver abajo) |
| Candidatos | migrado (ver abajo) |
| Búsquedas | migrado (ver abajo) |
| Pipeline | migrado (ver abajo) |
| Parámetros | migrado (ver abajo) |

## Dashboard (`recruiting.dashboard`, `/recruiting/dashboard`)

El ítem «Dashboard Recruiting» abre el **Dashboard de métricas** (pantalla Vue, `/v2/recruiting/dashboard`,
`frontend-vue/src/modules/recruiting/dashboard/`) para todos los perfiles que tienen el ítem. **Qué dashboard ve cada
uno lo decide solo el rol de Dicsys Core** (campo «Rol» de Configuración → Usuarios, `core_usuarios.rol`): rol
**Administrador** → **Manager Dashboard**; rol **Usuario** → **Dashboard normal**. No hay excepciones por email ni por
cuenta (decisión del 2026-11-27, reemplaza la del 2026-11-26). Todo va en una sola pantalla, sin pestañas, con los
filtros arriba. El dashboard anterior (indicadores del día, avisos y revisión de CV duplicados) sigue en Flask en
`/recruiting/dashboard/actividad` («Actividad y avisos»), sin enlace desde el de métricas (se quitó el 2026-11-27).
Las notificaciones de CV duplicado (campana)
enlazan a `/recruiting/dashboard?duplicado=<caso>`: con ese parámetro, `/recruiting/dashboard` lleva a «Actividad y
avisos», que abre el caso (también para las notificaciones ya enviadas).

- **Acceso**: el permiso de siempre, `recruiting.dashboard`, por grupo (Configuración → Permisos); para que lo vean
  todos los perfiles se asigna el ítem a cada grupo. No hay un control aparte. Lo exigen `/recruiting/dashboard`,
  `/recruiting/dashboard/actividad`, `/v2/recruiting/dashboard` y la API.
- **Dashboard Recruiting (rol Usuario, panel operativo, `VistaOperativa`)**: título «Dashboard Recruiting» con la
  etiqueta «Operativo». Cuatro indicadores (postulaciones, tiempo promedio de cierre, tasa de cancelación y aceptación
  de ofertas), el embudo con «Dónde están hoy» al lado, el tiempo de cierre (gráfico por mes cuando el período abarca
  varios) junto a la cancelación, y las postulaciones por mes por etapa alcanzada (con su vista de tabla).
- **Manager Dashboard (rol Administrador, panel de gestión, `VistaManager`)**: otra pantalla, no el panel operativo con
  secciones de más. Título «Manager Dashboard» con la etiqueta «Gestión» y cuatro bloques en orden de lectura
  ejecutiva: «Resultados del período» (búsquedas abiertas con las cerradas con éxito, ingresos concretados, tiempo
  promedio de cierre y tasa de cancelación; los totales suman lo que manda `gerencial`), «Tendencias por mes» (volumen
  de búsquedas: abiertas, cerradas y canceladas, las canceladas por mes de apertura; ingresos concretados; evolución
  del tiempo de cierre y de las tasas del embudo), «Equipo externo» («Usuarios externos»: resumen, alertas y
  comparativa, con su API `GET /manager-dashboard`, que exige el mismo rol) y «Detalle operativo» (embudo, dónde están
  hoy y cancelación).
- **Colores** (los dos dashboards, `dashboard/paleta.ts`, tokens de `docs/Design-Tokens.md`): cada color identifica
  siempre lo mismo, en tarjetas y gráficos. Azul de marca: postulaciones y búsquedas abiertas; celeste: entrevistas y
  usuarios externos; violeta: ofertas y tiempo de cierre; verde 700: ingresos y búsquedas cerradas; naranja:
  cancelaciones, pérdidas y alertas; gris: lo no disponible. Las combinaciones de series se validaron para daltonismo.
- **Qué dashboard se ve**: el backend decide y la pantalla solo lo refleja (mientras carga, el título usa el rol de la
  sesión para no parpadear; el contenido sale de la API). El inicio después del login no cambia: es el de Dicsys Core. El backend decide por el rol del usuario, que lee de la base en
  cada pedido: manda `gerencial` al rol Administrador y `null` al rol Usuario. Cambiar el rol de un usuario cambia su
  dashboard en el pedido siguiente, sin volver a entrar. Los grupos de permisos no cambian: siguen dando el acceso al
  ítem y a las demás funciones. `/recruiting/dashboard/manager` redirige al Dashboard; su pantalla Jinja y su proxy se
  eliminaron.
- **Formato**: porcentajes con un decimal y tiempos en días enteros; sin datos se muestra «Sin datos» (nunca 0 % ni un
  error). La tasa de cancelación lleva una nota: puede deberse a decisiones de otras áreas, no a Recruiting.
- **Alcance**: empresa activa del JWT; el grupo EXTERNOS ve las métricas solo de sus búsquedas asignadas
  (`AlcanceRecruiting`). Los conteos son agregados y no dependen de quién cargó cada candidato (como los contadores del
  embudo de Búsquedas).
- **Filtros** (en la URL, para compartir la consulta): `periodo`, que combina el combo «Mes o trimestre» («Todos los
  meses», los 12 meses siempre y los trimestres T1 a T4) con el combo Año («Todos los años» y los años con datos, del
  primero al actual): `2026-11` (noviembre de 2026), `2026-T4` (4.º trimestre de 2026), `2026` (todo 2026), `todos-11`
  (todos los noviembres), `todos-T4` (los 4.º trimestres de todos los años) y `todos` (todo el historial); sin él, el
  mes actual.
  `area` (las opciones son los departamentos de Nómina de la empresa activa, `nomina_departamentos`, más las áreas de las
  búsquedas que no tienen un departamento equivalente, porque el área de la búsqueda es texto libre: así ninguna búsqueda
  queda fuera del filtro. El filtro compara sin distinguir espacios, mayúsculas ni tildes y nada más: «Operaciones» y
  «Operaciones / IT» son áreas distintas. La normalización vive en `filtros_dashboard.py`, que también usa el análisis de
  externos), `agrupacion` (`mes`, `trimestre` o `anio`: cómo se agrupan las evoluciones del tiempo de cierre y del
  embudo; solo el rol Administrador la elige, con un período que abarque más de un mes) y `seniority` (catálogo
  `recruiting_niveles_seniority`, en su orden: la búsqueda guarda el nombre del nivel, sin clave foránea, y se compara
  sin espacios ni mayúsculas). La pantalla no tiene selector de vistas: muestra todas las métricas en una sola página
  (un `vista` de un enlace anterior se ignora). Con «Todos los años», los gráficos mensuales van del primer dato al
  mes actual.
- **Fechas**: UTC, como `fecha_creacion` y los filtros del Manager Dashboard.

### API

| Método y ruta | Qué hace |
|---|---|
| `GET /dashboard/metricas` (`recruiting_dashboard_metricas`) | Métricas por `periodo`, `area` y `seniority` (422 con un período mal formado). Exige `recruiting.dashboard`; `gerencial` (volumen e ingresos por mes) solo para el rol Administrador |
| `GET /manager-dashboard` (`recruiting_manager_dashboard`) | Análisis de usuarios externos (rol Administrador); lo usa la sección «Usuarios externos» del Manager Dashboard |

Un valor `null` es «Sin datos» (no hay registros que medir), distinto de 0; una métrica con `disponible: false` no se
puede calcular con el modelo de datos actual. Todo se agrega en la base con un número fijo de consultas.

### Métricas y fuentes

| Métrica | Fórmula | Fuente |
|---|---|---|
| Tiempo promedio de cierre | Promedio de días calendario entre la apertura y el cierre exitoso, filtrado por fecha de cierre | `recruiting_oportunidades.fecha_creacion`; cierre = primer movimiento a Ingreso en `recruiting_historial_pipeline` (es el que pasa la búsqueda a Ganada). Solo búsquedas Ganadas |
| Embudo de conversión | Cohorte de postulaciones (candidato + búsqueda) iniciadas en el período; cada etapa cuenta las que la alcanzaron alguna vez; conversión y pérdida entre etapas y la mayor caída | `recruiting_gestionBusqueda` (una fila por candidato y búsqueda, restricción única) y `recruiting_historial_pipeline` (etapa nueva y anterior de cada movimiento) más la etapa actual |
| Aceptación de ofertas | Ofertas Aceptadas / total de ofertas enviadas (Pendientes, Aceptadas y Rechazadas) × 100. El período es la **fecha de envío** y cada oferta cuenta con su estado de hoy; cada registro vigente cuenta una vez (una postulación puede tener varias). Sin ofertas es «Sin datos», no 0 % | `recruiting_ofertas` (sin las dadas de baja), de las búsquedas que pasan área, seniority y alcance |
| Cancelación de búsquedas | Búsquedas abiertas en el período que hoy están Canceladas o Suspendidas / búsquedas abiertas en el período × 100 | `recruiting_oportunidades.estado` y `fecha_creacion` |

Etapas del embudo: **Postulados** (todas las de la cohorte), **Llegaron a entrevistas** (Entrevista RRHH o
posterior; el sistema no registra que la entrevista se haya realizado), **Ofertas enviadas** (postulaciones con al menos
una oferta registrada en `recruiting_ofertas`, Pendiente, Aceptada o Rechazada, contadas una sola vez; llegar a la etapa
Oferta del Pipeline sin registrarla **no** cuenta) e **Ingresos** (llegaron a Ingreso según el historial; una por
postulación; no hay fecha real de incorporación, se usa el pase a Ingreso). La cohorte es la de las postulaciones
iniciadas en el período; su avance posterior (ofertas, ingresos) se consulta hasta hoy. Si una etapa tiene más
postulaciones que la anterior se muestran los números reales con un aviso, sin forzarlos. Las postulaciones que
llegaron a la etapa Oferta o más allá sin oferta registrada se informan como información histórica no verificable
(`ofertas_historicas_sin_registro`). El desglose Pendientes / Aceptadas / Rechazadas usa la oferta más reciente de cada
postulación. Una postulación descartada o que volvió atrás sigue contando en lo que alcanzó. La «distribución actual»
(dónde está hoy cada postulación) se muestra aparte.

### Ofertas laborales (`recruiting_ofertas`)

- **Modelo `Oferta`**: `empresa_id`, `oportunidad_id` y `candidato_id` (la postulación es ese par), `fecha_envio`,
  `estado` (Pendiente, Aceptada o Rechazada), `fecha_respuesta`, `registrado_por` y `updated_by` (email), `created_at`,
  `updated_at` y `deleted_at`. CHECK: estado válido, respuesta no anterior al envío y respuesta presente si y solo si
  no está Pendiente. Índice único parcial: una sola oferta Pendiente viva por postulación.
- **Historial**: una postulación puede tener varias ofertas; una respondida no se modifica y una nueva solo se registra
  cuando no queda ninguna Pendiente.
- **API** (`/api/v1/recruiting`, ítem Pipeline, EXTERNOS 403): `GET /oportunidades/{id}/ofertas` (las de la búsqueda),
  `GET` y `POST /oportunidades/{id}/candidatos/{candidato_id}/ofertas` (historial y registro; `operation_id`
  `recruiting_ofertas_*`), `PUT /ofertas/{id}/respuesta` (Aceptada o Rechazada con la fecha).
- **Reglas del registro**: la postulación debe estar vigente en la empresa activa; no se registra a un descartado, a un
  candidato en Blacklist ni en una búsqueda Ganada (409); la fecha de envío no puede ser futura ni anterior a la
  postulación (400); la de respuesta no puede ser anterior al envío ni futura (400).
- **Pantalla**: en el Pipeline de la búsqueda, el botón «Registrar oferta» (u «Ofertas» si ya hay) de cada candidato
  abre un modal con el candidato y la búsqueda, el registro, la respuesta y el historial; la fila muestra «Oferta:
  Pendiente / Aceptada / Rechazada».
- **Datos históricos**: no se cargaron ofertas de lo anterior (no hay evidencia): quedan como no verificables.

### Historial de estados, incorporación real y varias vacantes (revisión 0012)

Las estructuras de esta revisión las usa el circuito operativo (Búsquedas, Pipeline y sus servicios; ver «Cómo se usan»
más abajo). **Los Dashboards todavía no las leen**: sus cálculos no cambiaron y se actualizarán en una etapa posterior.
Se agregaron en la revisión `0012_historial_de_estados_de_busqueda_e_incorporacion_real.py` (aditiva: no toca ni mueve datos,
y no completa ningún histórico, porque no hay evidencia de cuándo cambiaron de estado las búsquedas anteriores ni de cuándo
empezaron a trabajar los ya ingresados).

| Estructura | Para qué sirve |
|---|---|
| Tabla `recruiting_historial_estados_busqueda` (`HistorialEstadoBusqueda`) | Cada cambio de estado de una búsqueda (suspensión, reapertura, cancelación, cierre): una fila por cambio, que no se actualiza ni se borra. Permite reconstruir la cronología y, más adelante, medir cancelaciones y suspensiones por la fecha real del cambio. |
| Columnas nuevas de `recruiting_gestionBusqueda` (`GestionBusqueda`) | La incorporación real **de esa postulación** (candidato + búsqueda): `fecha_incorporacion`, `ingreso_confirmado_at` e `ingreso_confirmado_por_id` (cuándo y quién confirmó el ingreso en el sistema) y `fecha_incorporacion_actualizada_at` y `_por_id` (la última actualización de la fecha). Todas nullable: sin confirmar es NULL. |
| Tabla `recruiting_historial_incorporaciones` (`HistorialIncorporacion`) | Auditoría de cada confirmación o corrección de la fecha: fecha anterior (NULL la primera vez), fecha nueva, usuario, fecha y hora, motivo. |

`recruiting_historial_estados_busqueda`: `id`, `empresa_id` (FK `core_empresas`), `oportunidad_id` (FK `recruiting_oportunidades`),
`estado_anterior` (NULL si no se conoce), `estado_nuevo`, `fecha_cambio` (fecha y hora exactas, UTC), `usuario_id` (FK
`core_usuarios`, NULL si no se conoce), `motivo_categoria`, `motivo_descripcion` y `created_at`.
- Restricciones: `estado_nuevo` y `estado_anterior` son uno de los cinco estados de una búsqueda (Abierta, Pre-ingreso,
  Suspendida, Ganada, Cancelada); un cambio cambia de verdad (`estado_anterior <> estado_nuevo`); y `motivo_categoria`, si
  está, es una de las seis categorías, guardadas como clave sin tildes: `decision_cliente` (decisión del cliente o del área
  solicitante), `cambio_prioridades` (de prioridades del negocio), `presupuesto`, `cubierta_otro_medio` (la posición se cubrió
  por otro medio), `decision_recruiting` y `otros`.
- Índices: `(oportunidad_id, fecha_cambio)` para la cronología de una búsqueda, y `empresa_id` y `usuario_id`.
- Una reapertura es un cambio de Suspendida a Abierta; una búsqueda tiene tantos movimientos como cambios tuvo.

`recruiting_gestionBusqueda`: la fecha y su confirmación van juntas (CHECK `(fecha_incorporacion IS NULL) =
(ingreso_confirmado_at IS NULL)`), los dos usuarios son FK a `core_usuarios` y hay un índice parcial `(empresa_id,
fecha_incorporacion)` para los ingresos por mes. La fecha real es independiente de cuándo la postulación llegó a la etapa
Ingreso del Pipeline.

`recruiting_historial_incorporaciones`: `id`, `empresa_id`, `gestion_id` (FK `recruiting_gestionBusqueda`: la postulación),
`fecha_anterior`, `fecha_nueva`, `usuario_id`, `fecha_modificacion` y `motivo`. CHECK: la fecha cambia de verdad. Índice
`(gestion_id, fecha_modificacion)`.

**Varias vacantes.** No hace falta nada más que el campo `recruiting_oportunidades.vacantes` que ya existía: cada persona tiene
su propia postulación (única por candidato y búsqueda) con su fecha de incorporación. Las vacantes cubiertas son las
postulaciones vigentes de la búsqueda con `fecha_incorporacion`, y las pendientes, `vacantes` menos esas: no hay un contador
aparte que se pueda desincronizar.

#### Cómo se usan

Toda la lógica vive en el backend (`estados_busqueda_services.py` e `incorporaciones_services.py`); las pantallas solo
consumen los endpoints. No hay otra forma de cambiar el estado de una búsqueda ni de confirmar una incorporación.

- **Historial de estados.** `EstadoBusquedaService` es el único que cambia `recruiting_oportunidades.estado`: valida, cambia
  el estado y agrega la fila del historial (empresa, búsqueda, estado anterior y nuevo, fecha y hora UTC, usuario de la
  sesión, categoría y descripción del motivo) **en la misma transacción** del que lo llama: si falla el historial no cambia
  el estado, y al revés. Un cambio al mismo estado no registra nada. Lo usan el alta (`POST /oportunidades`: primer
  movimiento, sin estado anterior), la edición (`PUT /oportunidades/{id}` con `estado`, junto con los demás datos) y las
  incorporaciones (cierre automático). No se puede dar de alta una búsqueda Ganada (400: solo se llega por las incorporaciones o el cierre anticipado); en
  cualquier otro estado el alta registra ese estado inicial, sin motivo. Una Ganada está cerrada (409).
- **Suspender y cancelar** piden `motivo_categoria` (obligatoria; una de las seis, con la clave sin tildes que acepta
  PostgreSQL: `decision_cliente`, `cambio_prioridades`, `presupuesto`, `cubierta_otro_medio`, `decision_recruiting`,
  `otros`) y `motivo_descripcion` (opcional, hasta 1000 caracteres). En la pantalla, un modal pide ambas; el listado y la
  ficha lo usan igual. **Reabrir** (Suspendida → Abierta) agrega otro movimiento y no pisa el motivo de la suspensión.
  `GET /oportunidades/{id}/historial-estados` devuelve la cronología con el nombre de quien hizo cada cambio (no para
  EXTERNOS: 403); la ficha la muestra en la sección «Historial de estados».
- **Incorporación real.** Llegar a la etapa Ingreso del Pipeline **no** cierra la búsqueda ni cubre una vacante: la persona
  figura con «incorporación pendiente». Desde el Pipeline («Confirmar incorporación») se confirma la fecha real
  (`POST /oportunidades/{id}/candidatos/{cid}/incorporacion`): guarda `fecha_incorporacion`, `ingreso_confirmado_at` y
  `ingreso_confirmado_por_id` (el usuario de la sesión) y agrega la fila de `recruiting_historial_incorporaciones`
  (`fecha_anterior` NULL), todo en una transacción. Reglas: solo quien está en Ingreso, una sola vez por postulación (409,
  también con doble clic o pedidos simultáneos), fecha no futura ni anterior a la apertura de la búsqueda, no en una búsqueda
  Cancelada ni Ganada, y no con el candidato en Blacklist. **Corregir** (`PUT` a la misma ruta) exige el motivo, cambia
  `fecha_incorporacion` y `fecha_incorporacion_actualizada_at`/`_por_id`, conserva quién y cuándo la confirmó y agrega una
  fila a la auditoría sin tocar las anteriores; se puede corregir aunque la búsqueda esté Ganada. `GET` a la misma ruta
  devuelve el estado de la confirmación, sus correcciones y las vacantes. Quien ocupa una vacante no se descarta,
  desvincula ni rechaza (409).
- **Varias vacantes.** La búsqueda se cierra como Ganada, en la misma transacción de la última confirmación, cuando las
  incorporaciones confirmadas igualan a `vacantes`; el movimiento queda en el historial de estados con el usuario que
  confirmó, sin categoría de motivo («Cierre automático: se cubrieron todas las vacantes»). Con menos no se cierra, y no se
  pueden confirmar más incorporaciones que vacantes (409). Las confirmaciones de una búsqueda se hacen de a una: se bloquea
  su fila (`FOR UPDATE`) y las vacantes cubiertas se cuentan con el bloqueo tomado. Se pueden tener varias personas en
  Ingreso a la vez. Bajar `vacantes` por debajo de las confirmadas es 400; bajarlas hasta las confirmadas cierra la
  búsqueda como al confirmar la última.
- **Cierre anticipado.** Pasar a Ganada a mano (ficha: «Cerrar anticipadamente») exige la categoría del motivo, al menos una
  incorporación confirmada y vacantes todavía pendientes. Una Ganada se distingue por `cierre` en la respuesta de la
  búsqueda: `vacantes_cubiertas` (cerrada sola) o `anticipado` (con vacantes pendientes). `OportunidadResponse` trae
  además `vacantes_cubiertas` y `vacantes_pendientes`, calculadas desde las incorporaciones.
- **Permisos.** Confirmar y corregir exigen el ítem Pipeline y no ser del grupo EXTERNOS (`puede_confirmar_incorporacion`
  de `GET /pipeline-permisos`); el historial de estados, el ítem Búsquedas y no ser EXTERNOS. Todo se filtra por la empresa
  activa del JWT.
- **Limpieza de datos** (Parámetros): borra también estas dos tablas y `recruiting_ofertas`, dependientes primero.

### Cómo se actualiza el esquema (Docker)

La fuente de verdad del esquema es el repositorio: los modelos (`backend/modules/*/models.py`, registrados en
`backend/models_registry.py`) y las revisiones de Alembic versionadas en `backend/migraciones/versions`. Nadie crea columnas
a mano. El servicio `migraciones` del `docker-compose.yml` corre `alembic upgrade head` con la imagen del backend, y el
backend y el scheduler no arrancan hasta que termina bien. Los detalles, el release y la vuelta atrás están en
[Migraciones](../Migraciones.md).

- **Una computadora que ya tiene el proyecto:** `git pull` y `docker compose up -d --build`. Antes de arrancar el backend, el
  servicio `migraciones` aplica las revisiones pendientes (para esta, de la 0011 a la 0012) sobre la base existente, sin perder
  datos. Para migrar sin levantar nada más: `docker compose run --rm migraciones`; y para comprobar que base y modelos
  coinciden: `docker compose run --rm migraciones alembic check` («No new upgrade operations detected»).
- **Una instalación nueva desde cero:** `git clone`, completar `.env` y `docker compose up -d --build`. El servicio
  `migraciones` crea toda la estructura desde una base vacía (de la 0001 a la última revisión).
- **Producción (release):** primero `docker compose -f docker-compose.yml run --rm migraciones`, después `up -d`, como indica
  Migraciones. Esta revisión se aplicó en la base de desarrollo local; en producción la aplica el release.
- **Crear una revisión nueva (devs):** cambiar los modelos y correr `docker compose run --rm migraciones alembic revision
  --autogenerate -m "..."`; se lee y se corrige a mano lo que autogenerate no ve (CHECK, claves foráneas sin nombre) y la
  revisión viaja en el mismo commit que los modelos.

### Limitaciones del modelo de datos

- **Aceptación de ofertas**: solo hay ofertas desde que existe `recruiting_ofertas`; las anteriores no se pueden
  reconstruir, así que un período anterior al registro da «Sin datos». La tarjeta está en el Dashboard Operativo (el
  Manager Dashboard no la incluye).
- **Evoluciones por mes, trimestre o año**: el tiempo de cierre agrupa por la **fecha del cierre** (el primer pase a
  Ingreso) y promedia los cierres de cada tramo (promedio ponderado, no promedio de promedios); el embudo agrupa por la
  **fecha en que la postulación entró al proceso** (la cohorte). Un tramo sin datos queda vacío. El volumen y los ingresos
  del Manager Dashboard siguen siendo mensuales.
- **Volumen de búsquedas**: abiertas, cerradas, canceladas y suspendidas por mes. Canceladas y suspendidas son estados
  actuales distintos (una búsqueda está en uno solo), ubicados en el mes de apertura porque no se guarda la fecha del
  cambio de estado, y forman parte de las abiertas del mes. La tasa de cancelación sigue siendo (canceladas +
  suspendidas) / búsquedas abiertas en el período.
- **Equipo externo**: respeta el período (de un año o de todos), el área y el seniority de la búsqueda con el mismo
  criterio que el resto; sigue acotado a la empresa activa y al rol Administrador.
- **Ingresos y vacantes**: el circuito operativo ya guarda la fecha real de incorporación por postulación y cierra la
  búsqueda al cubrir todas sus vacantes, pero **el Dashboard todavía no lo lee**: sigue usando el pase a Ingreso del
  historial del Pipeline y no aplica `vacantes`. Se actualiza en la etapa final.
- **Cancelación**: el Dashboard todavía no usa el historial de estados (`recruiting_historial_estados_busqueda`), que se
  llena desde la revisión 0012 y no tiene datos anteriores, así que no mide cuántas se cancelaron *dentro* del período ni
  su evolución: el valor es el estado actual de las búsquedas abiertas en el período. No existe el estado «Congelada»: el
  que corresponde es «Suspendida».
- **Cierre**: el Dashboard toma como cierre el primer movimiento a Ingreso del historial del Pipeline; una búsqueda Ganada
  sin ese movimiento (por ejemplo, cerrada anticipadamente) no tiene fecha de cierre: no se promedia y se informa la
  cantidad.
- **Embudo**: una postulación que cambió de etapa sin dejar historial queda fuera de la conversión (se informa); si
  ninguna del período tiene historial, la conversión no se calcula y solo se muestra la distribución actual.

## Candidatos (`recruiting.candidatos`, `/recruiting/candidatos`)

Pantallas: listado con filtros y paginación del servidor, alta, ficha (ver y editar), baja lógica, carga de CV
individual (con modal de comparación si el email ya existe con otro CV), carga masiva en segundo plano (CV sueltos,
`.zip` o `.rar`) y subida de CV a un candidato existente.

### API (`/api/v1/recruiting`, `operation_id` `recruiting_candidatos_<acción>`)

| Método y ruta | Qué hace |
|---|---|
| `GET /candidatos` | Listado paginado (`pagina`, `por_pagina`) con `busqueda`, `estado`, `fuente`, `seniority`, `ubicacion`, `puesto`, `categorias`, `skills` |
| `POST /candidatos` | Alta; con el email de uno existente actualiza esa ficha (400 si la cargó otro usuario) |
| `GET/PUT/DELETE /candidatos/{id}` | Ficha, edición y baja lógica |
| `GET /candidatos/{id}/curriculum` (`recruiting_candidatos_curriculum`) | Currícula del candidato en PDF, descarga directa (`Curriculum - Nombre Apellido.pdf`). Mismo acceso que la ficha |
| `POST /candidatos/{id}/cv` | Sube el CV (PDF, DOC o DOCX, hasta 2 MB) |
| `POST /candidatos/cargar-cv`, `/actualizar-cv` | Carga un CV, extrae los datos y crea (o actualiza) el candidato; 409 con `requiere_comparacion` si el email existe con un CV distinto |
| `POST /candidatos/cargar-cv-masivo` | Carga masiva sincrónica (API; la pantalla usa la de segundo plano). Siempre 200: un problema del lote llega con `ok` en false y el motivo en `errores` |
| `POST /candidatos/cargar-cv-masivo/iniciar`, `GET .../{lote}/estado`, `POST .../{lote}/cancelar` | Carga masiva en segundo plano y su avance |
| `GET /candidatos/permisos`, `GET /candidatos/perfiles-puesto` | Acciones habilitadas del usuario y perfiles para el combo «Puesto» |
| `GET /skills`, `/habilidades`, `/niveles-seniority`, `/provincias`, `/ciudades` | Catálogos de solo lectura para los combos (su ABM es de Parámetros) |
| `POST /candidatos/{id}/blacklist` (`recruiting_candidatos_blacklist_agregar`) | Ingresa el candidato a la Blacklist con `motivo_blacklist_id` (400 si el motivo no existe, 409 si ya estaba) |
| `DELETE /candidatos/{id}/blacklist` (`recruiting_candidatos_blacklist_quitar`) | Lo reactiva; conserva el motivo del último ingreso (409 si no estaba). Candidatos o Blacklist |
| `GET /blacklist` (`recruiting_blacklist_listar`) | Candidatos en Blacklist, paginado, con `busqueda` (también por teléfono) y `motivo_id`. Exige `recruiting.blacklist` |
| `GET /blacklist/motivos` | Catálogo de motivos (Candidatos, Pipeline o Blacklist); su ABM es de Parámetros |

### Reglas

- **Empresa activa del JWT**: toda consulta filtra por `empresa_id`; un candidato de otra empresa responde 404.
- **Visibilidad** (`aplicar_filtro_ownership_candidatos`): administradores y grupos de Recruiting (nombre con
  «recruit», «reclut» o «recluit») ven todos los candidatos; cualquier otro usuario, el grupo EXTERNOS incluido, solo
  los que cargó él (`creador_id`). Otro usuario recibe 403 al abrir una ficha ajena.
- **EXTERNOS**: no elimina candidatos ni carga CV desde el listado general (solo desde una búsqueda asignada, que se
  migra con Búsquedas).
- **Ubicación**: provincia y ciudad salen del catálogo; la ciudad debe ser de la provincia elegida y arma el texto
  `Ciudad, Provincia`.
- **Datos nuevos sin tildes** (provincias, ciudades, localidades detectadas en un CV).
- **Disponibilidad y observaciones** (revisión 0010, `recruiting_candidatos.disponibilidad` y `.observaciones`, nulas):
  se guardan en el alta y la edición. Disponibilidad: «Inmediata», «2 semanas», «1 mes» o «A convenir» (422 con otro
  valor); observaciones hasta 2000 caracteres. En la edición un `null` explícito las vacía y si no llegan no cambian.
  Los candidatos anteriores las tienen vacías y la ficha los muestra como «Inmediata» y sin observaciones.
- **Currícula en PDF** (botón «Generar Currícula» de la ficha, a la izquierda de «Agregar a Blacklist»): la arma el
  backend con PyMuPDF (`pymupdf.Story`, ya es dependencia; sin librerías nuevas) y se descarga directo. La fuente
  principal es el **CV adjunto**: se descarga del storage y se extrae su texto con el mismo mecanismo de la carga de CV
  (`CandidatoService._extraer_texto_de_archivo`: texto digital del PDF en orden de lectura, OCR de las páginas
  escaneadas, DOCX y DOC). `curriculum_cv.analizar_cv` lo separa en título y presentación (perfil técnico),
  experiencias (empresa, puesto, período, detalle y tareas; la más reciente primero cuando todas tienen fecha),
  proyectos, formación (institución, título, período), formación complementaria, idiomas y conocimientos. Reconoce los
  títulos de sección en castellano e inglés (también en mayúsculas o con letras espaciadas) y las fechas en los formatos
  habituales; lo que no puede ubicar con seguridad no lo inventa (una experiencia sin fechas va sin encabezado, un puesto
  que el CV no dice queda vacío). De la ficha salen el contacto, «Ciudad, Provincia» (o el texto libre), LinkedIn, el
  puesto (título principal del perfil técnico; el título del CV se suma solo si dice algo distinto: no se repiten
  traducciones, sinónimos ni títulos genéricos como «Software Engineer» frente a «Desarrollador Backend»), el
  seniority, las skills (agrupadas por la categoría del catálogo) y las
  habilidades; una tecnología del CV que ya está en la ficha (por nombre o sinónimo del catálogo) no se repite. Sin CV,
  o si no se puede leer o analizar, sale solo con la ficha. Los valores de relleno («Otros», «No identificada», «-») y
  las secciones vacías se omiten. **No lleva** DNI, fecha de nacimiento, pretensión salarial, fuente, estado,
  blacklist, observaciones, modalidad ni identificadores, y el analizador descarta esos renglones del CV (también CUIL,
  domicilio, estado civil). El texto extraído no se guarda en la base: un caché en memoria por contenido (32 archivos)
  evita repetir el OCR en pedidos seguidos. El acceso, la empresa activa y la visibilidad son los de la ficha
  (404/403); un fallo del dibujo responde 500 con un mensaje genérico y queda en el log. Flask pasa el
  `Content-Disposition` del backend en el proxy `/api/v1` para conservar el nombre del archivo, y para este endpoint
  espera hasta 120 s (el resto, 10 s) porque un CV escaneado pasa por OCR.
- **CV**: se guardan en `recruiting/cv/…` del storage; los archivos de un lote se archivan en
  `cv_procesados_ok`, `cv_errores` y `cv_duplicados` (carpeta `CV_STORAGE_DIR`, `/data/cv`, volumen `./data/cv`), y cada carga queda en `recruiting_historial_cargas_cv`.

### Blacklist

Personas no entrevistables. Esquema: `recruiting_candidatos.is_blacklist` (NOT NULL, default false),
`blacklist_date` y `motivo_blacklist_id` (FK a `recruiting_motivos_blacklist`, `ON DELETE RESTRICT`), revisiones 0008 y
0009; el catálogo de motivos es la 0007. Código: `BlacklistService` (`services.py`).

- **Ingreso y salida**: el acceso es el de la ficha (empresa activa y visibilidad; un EXTERNOS solo opera sobre los
  candidatos que cargó). `blacklist_date` registra el último movimiento (ingreso o salida); al salir se conserva el
  motivo del último ingreso. Un motivo en uso no se puede borrar del catálogo (409).
- **Exclusión**: un candidato bloqueado no aparece en la grilla general (`GET /candidatos`) ni en Smart Matching
  (`GET /oportunidades/{id}/candidatos-compatibles`, filtrado antes del tope de 100), y no recibe búsquedas elegibles
  (`GET /candidatos/{id}/busquedas-elegibles` responde vacío). Se ve en su ficha y en la pantalla Blacklist.
- **Vistas operativas**: no aparece en el Pipeline de una búsqueda (`pipeline-candidatos`), en las columnas ni en el
  resumen de la vista global, ni en los contadores (`pipeline-contadores` y los del embudo de cada búsqueda). En el
  Dashboard de Recruiting no cuenta en «Total candidatos», «En proceso» ni en los avisos de candidatos nuevos; en el
  Manager Dashboard no figura como estancado. Lo histórico (avisos de cambios de etapa, postulaciones y tiempos del
  Manager) y los «Candidatos asignados» de la búsqueda lo siguen mostrando. Al reactivarlo vuelve con la gestión que
  tenía.
- **Operaciones bloqueadas** (409): asignarlo a una búsqueda (`CandidatosDeBusquedaService.asignar`) y moverlo,
  descartarlo o reingresarlo en el pipeline (`PipelineService._mover`). Sus postulaciones y gestiones anteriores quedan
  como estaban.
- **CV y altas con su email** (409, sin crear otro candidato, sin asociarlo y sin tocar su CV ni su ficha): la carga
  individual, «actualizar-cv», la carga desde una búsqueda asignada y la masiva (`procesar_cv_bytes`, antes de guardar
  nada; en la masiva solo se rechaza ese archivo, como error de validación, y el lote sigue), el alta manual con su
  email (también desde una búsqueda), la subida de CV a su ficha y «actualizar» un caso de CV duplicado.
- **Pantallas Vue**: la ficha pide el motivo y, al guardar, vuelve a la grilla con sus filtros y página; la pantalla
  Blacklist (`/v2/recruiting/blacklist`) lista, busca, filtra por motivo y reactiva.
- **Permiso**: la pantalla es el ítem `blacklist` del registry (`recruiting.blacklist`): se asigna por grupo en
  Configuración → Permisos, el menú la muestra solo con ese permiso y lo exigen `/recruiting/blacklist` (la URL del
  menú, que redirige a `/v2`), `/v2/recruiting/blacklist` y `GET /blacklist`. Ingresar a la Blacklist sigue siendo de
  la ficha (`recruiting.candidatos`).

### Dependencias propias de la carga de CV

`python-docx` (texto de `.docx`), `rarfile` más `unrar-free` en la imagen (`.rar`), `rapidocr` + `onnxruntime` (OCR de
las páginas escaneadas de un PDF; el modelo de reconocimiento se descarga y verifica por SHA256 al construir la
imagen) y `libreoffice-writer` (vista previa en PDF de un CV Word, `GET/POST /storage/preview-pdf`). Si falta una,
la carga sigue con lo que tenga: el OCR y la vista previa nunca hacen fallar una carga.

### Acciones de Candidatos que viven en Pipeline

- **Asignar a una búsqueda** desde el listado (`GET /candidatos/{id}/busquedas-elegibles`): búsquedas Abiertas
  compatibles por skills (70 %) y seniority (30 %), sin las ya asignadas; 403 para EXTERNOS.
- **Ver detalles** del pipeline de un candidato (`GET /candidatos/{id}/pipelines`, solo los que ya tienen movimientos);
  `tiene_pipeline` viene en cada fila del listado.
- `GET /candidatos/{id}/postulaciones`, `GET /candidatos/{id}/historial` (auditoría de las postulaciones, sin responsable
  ni observaciones para EXTERNOS) y `POST /postulaciones/{id}/rechazar` (motivo obligatorio; 409 si la búsqueda está
  Ganada). Son API: el original no tiene pantalla que los use.

## Búsquedas (`recruiting.oportunidades`, `/recruiting/oportunidades`)

La tabla es `recruiting_oportunidades` (modelo `Solicitud`, alias `Oportunidad`); no hubo cambios de esquema.

Pantallas: listado con filtros (texto, estado, tipo) y paginación del servidor, alta, ficha (ver y editar en el
lugar) y, dentro de la ficha, asignar reclutador (del catálogo de Parámetros) o tomar y liberar la búsqueda, asignar o
quitar el usuario externo, los candidatos de la búsqueda y las sugerencias de Smart Matching con el botón de postular.
Cancelar una búsqueda es pasarla al estado Cancelada (nunca se borra).

**Área / Negocio** (`recruiting_oportunidades.area`, texto libre, sin catálogo todavía): se carga en el alta (arranca
con «Operaciones / IT», que es también lo que se guarda si queda vacía) y se edita en la ficha junto con Descripción y
Skills deseadas (el resto de los datos sigue bloqueado). Un área nueva se guarda con los espacios colapsados y sin
tildes; en la edición, vacía o sin cambios no modifica la guardada (las históricas se conservan como están). El filtro
Área del Dashboard la toma de las búsquedas, así que un área nueva aparece sola.

### Frontend (Vue)

Las tres pantallas son Vue (`frontend-vue/src/modules/recruiting/busquedas/`, `busqueda-nueva/`, `busqueda-detalle/`) y
hablan con `/api/v1/recruiting`. Las URLs de siempre (`/recruiting/oportunidades`, `/nueva`, `/<id>`, `/<id>/editar`)
redirigen a `/v2/...` conservando los parámetros, con el ítem `recruiting.oportunidades` validado en Flask y en la API.
Los avisos que antes daba el «flash» de Flask (sin permiso de crear, búsqueda inexistente o no asignada) viajan al
listado por `sessionStorage` (`busquedas/aviso.ts`).

Estados con motivo: «Cancelar búsqueda» del listado, y suspender o cancelar desde la edición de la ficha, abren el modal
`busquedas/components/ModalMotivoEstado.vue` (categoría obligatoria y descripción opcional; las categorías y sus
etiquetas están en `busquedas/motivos.ts`); reabrir no pide motivo. La ficha muestra las vacantes totales, cubiertas y
pendientes, el aviso de cierre (por vacantes cubiertas o anticipado), el botón «Cerrar anticipadamente» (con al menos una
incorporación confirmada y vacantes pendientes) y la sección «Historial de estados» (`HistorialEstados.vue`, no para
EXTERNOS).

Lo que sigue en Flask, y por qué:

- `POST /recruiting/oportunidades/<id>/cargar-cv` y `/actualizar-cv`: la carga de CV desde una búsqueda asignada
  (EXTERNOS) es multipart y el proxy `/api/v1` no lo soporta. El equivalente de la API es
  `POST /oportunidades/{id}/candidatos/cargar-cv`. Se puede eliminar si el proxy pasa a aceptar archivos.
- `POST /recruiting/oportunidades/<id>/candidatos` (y `/oportunidades/<id>/agregar-candidato`): los usa
  `oportunidad_agregar_candidato.html`, del Pipeline. Se eliminan al migrar Pipeline.
- `POST|PUT /recruiting/oportunidades...` de asignar, editar, reclutador y externo: ya no los usa ninguna
  plantilla ni pantalla Vue (verificado con una búsqueda en `templates/`); quedan sin uso y se pueden borrar junto con
  sus tests de `test_recruiting_oportunidades.py`.

### API (`/api/v1/recruiting`, `operation_id` `recruiting_oportunidades_<acción>`)

| Método y ruta | Qué hace |
|---|---|
| `GET /oportunidades` | Listado paginado (`pagina`, `por_pagina`) con `busqueda`, `estado`, `cliente`, `tipo` |
| `POST /oportunidades` | Alta (403 para EXTERNOS; 400 si el estado o el puesto no son válidos o ya existe el título para el cliente) |
| `GET/PUT /oportunidades/{id}` | Ficha y edición parcial (409 si está Ganada). El cambio de `estado` lleva `motivo_categoria` (obligatoria al suspender, cancelar o cerrar anticipadamente) y `motivo_descripcion`, y queda en el historial de estados |
| `GET /oportunidades/{id}/historial-estados` | Cronología de los cambios de estado (quién, cuándo y por qué); 403 para EXTERNOS |
| `POST /oportunidades/{id}/asignar`, `/desasignar` | El reclutador toma la búsqueda o la libera |
| `POST /oportunidades/{id}/reclutador` | Asigna o reasigna el reclutador con un nombre activo del catálogo |
| `PUT/DELETE /oportunidades/{id}/externo` | Asigna, reemplaza o quita el usuario externo (admin y grupos de Recruiting) |
| `GET /oportunidades/{id}/candidatos` | Candidatos del pipeline de la búsqueda (anónimos los que un EXTERNOS no presentó) |
| `GET /oportunidades/{id}/candidatos-compatibles` | Smart Matching (`q` opcional); 403 para EXTERNOS |
| `POST /oportunidades/{id}/candidatos` | Suma un candidato a una búsqueda Abierta (postulación y pipeline) |
| `DELETE /oportunidades/{id}/candidatos/{candidato_id}` | Lo quita de la búsqueda sin tocar su ficha |
| `GET /oportunidades/permisos`, `/externos-disponibles`, `/lideres`, `/reclutadores`, `/config` | Acciones habilitadas y catálogos de solo lectura (el umbral de Smart Matching se edita en Parámetros) |

### Reglas

- **Empresa activa del JWT**: una búsqueda de otra empresa responde 404.
- **Visibilidad**: todos los usuarios con el ítem ven todas las búsquedas; el grupo EXTERNOS solo las que tiene
  asignadas (`externo_id`, 403 al abrir otra) y solo las de tipo Efectiva. No crea, edita (ningún dato: 403 en
  `PUT /oportunidades/{id}`; la ficha no muestra «Editar» ni entra en edición por `/editar` o `?edit=true`, según
  `puede_editar_busquedas` de `GET /oportunidades/permisos`), cancela ni asigna candidatos ni reclutadores, y no ve el
  líder, el tipo ni Smart Matching.
- **Búsqueda Ganada = cerrada**: no admite cambios, asignaciones ni candidatos (409). Pasa a Ganada sola al confirmarse la
  incorporación de su última vacante, o a mano con el cierre anticipado (ver «Cómo se usan»); llegar a Ingreso ya no la
  cierra.
- **Blacklist**: Smart Matching no sugiere candidatos bloqueados y asignar uno responde 409 (ver Candidatos).
- **Contadores del embudo** (`candidatos_pipeline`, `coordinando_entrevista`...): salen del Pipeline real
  (`recruiting_gestionBusqueda`), no dependen de quién consulta, no cuentan descartados y el listado y el detalle los
  calculan al responder. Se persisten al sumar, quitar, mover o descartar un candidato. Coordinando = Candidato y
  Screening; Entrevistados RRHH = Entrevista RRHH; Presentación al líder = Entrevista Líder Dicsys; Feedback líder =
  Validación Administración; Presentación al cliente = Entrevista Cliente; «Candidatos en Pipeline» y Q Activos = todos
  los que no están descartados.
- **Modalidad y prioridad** se guardan sin tildes (`Hibrido`, `Critica`) y la pantalla las muestra con su tilde.
- **Dependencia de permisos**: los combos del formulario (skills, habilidades, perfiles de puesto) salen de los
  catálogos de Candidatos, así que quien usa Búsquedas necesita también `recruiting.candidatos`.

## Pipeline (`recruiting.gestion_busquedas`, `/recruiting/gestion-busquedas`)

Código: `backend/modules/recruiting/pipeline_services.py` (`PipelineService`, `MotivoDescarteService`,
`PostulacionService`, `AltaEnBusquedaService`, `CandidatoDuplicadoService`). No hubo cambios de esquema: usa
`recruiting_gestionBusqueda`, `recruiting_historial_pipeline`, `recruiting_etapa_archivos`, `recruiting_etapas`,
`recruiting_motivos_descarte*` y `recruiting_candidatos_duplicados`.

Pantallas: vista global (una fila por búsqueda Abierta con los candidatos por columna y el detalle al pasar el mouse),
selección individual, Pipeline de una búsqueda (tabla por etapa, mover de etapa con adjunto, descartar con motivo,
reingresar), ficha del pipeline de un candidato (historial y adjuntos), «Agregar candidato» y, en el Dashboard, la
revisión de CV duplicados. El filtro «Candidatos: Todos / Propios» aplica a las tres vistas.

### Frontend (Vue)

La vista global, la selección individual y el Pipeline de una búsqueda son Vue
(`frontend-vue/src/modules/recruiting/pipeline/`: `PipelinePage.vue` y `PipelineBusquedaPage.vue`). Las URLs de siempre
(`/recruiting/gestion-busquedas`, `/asignar-candidato` y `/oportunidades/<id>/pipeline`) redirigen a `/v2/...`
conservando sus parámetros (`vista`, `alcance_candidatos`, `etapas`, `columna`), con el ítem
`recruiting.gestion_busquedas` validado en Flask (también en `/v2`) y en la API. Las consultas van por el proxy
`/api/v1/recruiting`. Una búsqueda que no se puede abrir vuelve a Pipeline con el aviso (`busquedas/aviso.ts`). El ítem
del menú apunta a `/recruiting/asignar-candidato` (la URL que arma `url_for` para ese endpoint): la ruta Vue la tiene
como alias, y `/v2/recruiting/asignar-candidato` exige el mismo permiso. En el Pipeline de una búsqueda se resalta
«Pipeline», no «Búsquedas» (`meta.itemMenu` de la ruta).

Incorporación real: en la tabla, una persona en Ingreso muestra «Ingreso: incorporación pendiente» o «Incorporado el
dd/mm/aaaa». El botón «Confirmar incorporación» (o «Incorporación», si ya está confirmada) abre `ModalIncorporacion.vue`:
confirma la fecha real, la corrige con motivo y muestra quién y cuándo, el historial y las vacantes. La cabecera muestra
las vacantes cubiertas y pendientes. El botón sale con `puede_confirmar_incorporacion` de `GET /pipeline-permisos`; la
ficha del pipeline de un candidato («Ver Detalles») muestra el estado de la incorporación de solo lectura.

Lo que sigue en Flask, y por qué:

- `PUT|POST /recruiting/oportunidades/<id>/candidatos/<cid>/etapa`: mover, descartar y reingresar. Con un adjunto es
  multipart (el proxy `/api/v1` no lo soporta): guarda el cambio y después el archivo, con las mismas validaciones.
- La ficha del pipeline de un candidato («Ver Detalles», `candidato_pipeline_detalle.html`) y «Agregar candidato»
  (`oportunidad_agregar_candidato.html`) siguen siendo pantallas Flask: la Vue enlaza a ellas como antes.
- `GET /recruiting/motivos-descarte` y `/oportunidades/<id>/pipeline-columna/<columna>`: ya no los usa ninguna pantalla
  (la Vue va a la API). `pipeline.html`, `asignar_candidato_hub.html` y sus parciales `_pipeline_*.html` quedan sin uso;
  se borran junto con esas rutas cuando se confirme la migración.

### API (`/api/v1/recruiting`, `operation_id` `recruiting_pipeline_<acción>`)

| Método y ruta | Qué hace |
|---|---|
| `GET /pipeline-permisos` | Acciones habilitadas (la usan Pipeline, Candidatos, Búsquedas y Dashboard) |
| `GET /pipeline-resumen` | Vista global: candidatos por columna (`estado`, `alcance_candidatos`) |
| `GET /oportunidades/{id}/pipeline-candidatos`, `/pipeline-contadores` | Tabla y contadores por etapa (`etapa`, `alcance_candidatos`) |
| `GET /oportunidades/{id}/pipeline-columna/{columna}` | Candidatos de una columna de la vista global |
| `GET /motivos-descarte?etapa=` | Motivos de descarte de la etapa (sin motivos propios, los de Screening) |
| `PUT /oportunidades/{id}/candidatos/{cid}/etapa` | Mover, descartar o reingresar |
| `GET /oportunidades/{id}/aviso-lider` | A quién se le avisa al pasar a Entrevista Líder Dicsys: `estado` (`con_email`, `sin_lider`, `no_en_catalogo`, `sin_email`, `ambiguo`), nombre y email del líder (403 al grupo EXTERNOS) |
| `GET /oportunidades/{id}/candidatos/{cid}/historial` | Movimientos del candidato en la búsqueda |
| `GET/POST/PUT /oportunidades/{id}/candidatos/{cid}/incorporacion` | Estado de la incorporación real (con su auditoría y las vacantes), confirmarla (201) y corregir su fecha con motivo |
| `POST/GET /oportunidades/{id}/candidatos/{cid}/archivos-etapa`, `GET /archivos-etapa/{id}/descargar` | Adjuntos de etapa (hasta 10 MB) |
| `POST /oportunidades/{id}/candidatos/cargar-cv`, `/actualizar-cv`, `/nuevo` | Alta desde la búsqueda asignada (solo EXTERNOS) |
| `GET /candidatos-duplicados`, `GET .../{id}`, `POST .../{id}/resolver` | Revisión de CV duplicados (solo internos) |

Permisos: cada endpoint exige `recruiting.gestion_busquedas`, salvo los que comparten pantalla (ficha del pipeline,
historial y adjuntos: Pipeline o Candidatos; permisos: cualquiera de Pipeline, Candidatos, Búsquedas o Dashboard; alta
desde la búsqueda: Búsquedas; duplicados: Dashboard).

### Reglas

- **Flujo**: Candidato → Screening → Entrevista RRHH → Entrevista Líder Dicsys → Validación Administración → Entrevista
  Cliente → Oferta → Examen Médico Preocupacional → Ingreso. Se avanza a la etapa siguiente o a un salto permitido
  (Líder → Cliente, Validación → Oferta, Cliente → Examen); no hay retrocesos. Los nombres viejos (Postulado, Entrevista
  Técnica) se normalizan.
- **Descarte** desde cualquier etapa activa, con un motivo del catálogo de esa etapa. Un descartado solo reingresa a
  Entrevista RRHH, con el motivo de reingreso obligatorio.
- **Pretensión salarial bruta** (entero positivo, ARS) obligatoria al pasar de Entrevista RRHH a Entrevista Líder Dicsys.
- **Aviso al líder**: al pasar un candidato a Entrevista Líder Dicsys (no si ya estaba) se le manda un mail al líder de la
  búsqueda, siempre a su email real del catálogo `recruiting_lideres` en cualquier ambiente (no aplica
  `MAIL_DESTINATARIO_PRUEBA`). El líder se busca por nombre sin distinguir mayúsculas ni espacios; si no hay líder, no está
  en el catálogo, no tiene email o el nombre es ambiguo, no se envía. El envío es en segundo plano, con 2 reintentos, y un
  fallo solo queda en el log: nunca rompe el movimiento. Mover Etapa muestra a quién se avisa (o por qué no) con
  `GET .../aviso-lider`, que usa la misma búsqueda que el envío.
- **Observación** de un movimiento: hasta 50 caracteres (el descarte no tiene límite).
- **Ingreso no cierra la búsqueda**: deja a la persona con la incorporación pendiente (se pueden tener varias a la vez). La
  incorporación se confirma aparte y la búsqueda pasa a Ganada al confirmar la última vacante. Una Ganada no admite
  movimientos ni adjuntos (409); el adjunto del movimiento a Ingreso se sube con la búsqueda todavía abierta.
- **Quien tiene la incorporación confirmada** no se descarta (409).
- **Cada movimiento** deja su fila en `recruiting_historial_pipeline`.
- **Blacklist**: un candidato bloqueado no se mueve, descarta ni reingresa (409), y no aparece en la tabla, las columnas,
  el resumen ni los contadores; su gestión queda intacta y vuelve al reactivarlo.
- **EXTERNOS**: ven la tabla de sus búsquedas asignadas con los candidatos que no presentaron anónimos; no mueven,
  descartan, adjuntan ni ven adjuntos, motivos, responsables ni salarios.
- **Alta de EXTERNOS desde su búsqueda**: crea la ficha a su nombre y la asocia (la búsqueda debe estar Abierta). Con el
  email de un candidato existente y el mismo CV asocia la ficha; con un CV distinto la asocia, guarda el CV nuevo en
  `recruiting/cv_duplicados` y avisa por la campana a los grupos de Recruiting; Recruiting compara y conserva el CV
  actual o actualiza la ficha.

### Diferencias con el original

- «Agregar candidato» y la asignación desde Candidatos usan `POST /oportunidades/{id}/candidatos` (postulación y fila del
  pipeline); el original también tenía `POST /oportunidades/{id}/pipeline-candidatos` (solo la fila), que no se migró.
- No se migró `PUT /postulaciones/{id}/etapa` ni `GET /oportunidades/{id}/pipeline` (métricas del embudo): ninguna
  pantalla los usa.
- Los listados de `GET /candidatos/{id}/postulaciones` no crean una postulación de ejemplo cuando el candidato no tiene
  (el original lo hacía al consultar).
- El modal «Postular a Búsqueda» de la ficha del candidato era una simulación sin llamada real; no se migró.
- Alta de EXTERNOS: el original aceptaba cualquier búsqueda no Ganada; el Core exige Abierta, como el resto de las
  asignaciones.

## Parámetros (`recruiting.parametros`, `/recruiting/parametros`)

Código: `backend/modules/recruiting/parametros_services.py` (catálogos, Smart Matching, carpetas de CV, limpieza e
historial), `backup_services.py` e `importacion_backup_services.py` (respaldo y restauración) y `backup_schemas.py`. No
hubo cambios de esquema. Todos los endpoints exigen `recruiting.parametros` y excluyen al grupo EXTERNOS (403); los de
alcance global o destructivos, además, rol administrador.

Pantallas (pestañas): Porcentaje de aceptación (Smart Matching), Skills / Tecnologías, Habilidades / Competencias,
Provincias, Ciudades, Líderes, Reclutadores, Perfiles profesionales, Archivos de CV e Historial de cargas de CV
(administradores).

### API (`/api/v1/recruiting/parametros`, `operation_id` `recruiting_parametros_<catálogo>_<acción>`)

| Método y ruta | Qué hace |
|---|---|
| `GET/PUT /config` | Porcentaje mínimo de Smart Matching de la empresa (1 a 100, por defecto 50) |
| `GET/POST /skills`, `/habilidades`, `/lideres`, `/reclutadores`, `/perfiles-puesto`; `PUT/DELETE .../{id}` | ABM con baja lógica (`activo_only`, `q`) |
| `GET/POST /provincias`, `/ciudades`; `PUT/DELETE .../{id}` | ABM con borrado físico (409 si tiene ciudades o está en uso) |
| `GET /archivos-cv`, `GET /archivos-cv/{carpeta}` | Cantidad y tamaño por carpeta; archivos con `pagina`, `por_pagina` (hasta 200) y `buscar` |
| `GET /archivos-cv/{carpeta}/descargar`, `.../descargar-todos` | Un CV original o la carpeta completa en ZIP |
| `POST /archivos-cv/limpiar-bd` | Limpia candidatos, búsquedas, pipeline y CV (administradores, con confirmación) |
| `POST /archivos-cv/backup/iniciar`, `GET .../{id}/estado`, `GET .../{id}/descargar` | Backup completo (base y CV) en segundo plano (administradores) |
| `POST /archivos-cv/importar/subir`, `GET .../{id}/estado`, `POST .../{id}/confirmar`, `DELETE .../{id}` | Validar y restaurar un backup (administradores) |
| `GET /historial-cargas-cv`, `GET /historial-cargas-cv/{id}` | Auditoría de las cargas de CV de la empresa activa (administradores) |

### Reglas

- **Catálogos globales**: skills, habilidades, líderes, reclutadores, perfiles, provincias y ciudades no llevan `empresa_id`
  (como en el original). Smart Matching y el historial sí son por empresa.
- **Nombres únicos** sin distinguir mayúsculas (provincias y ciudades, también sin tildes). **Los nombres nuevos o
  editados se guardan sin tildes** (la ñ se conserva); uno sin cambios se deja como estaba.
- **Baja lógica** de skills, habilidades, líderes, reclutadores y perfiles: los candidatos y las búsquedas guardan el nombre
  como texto, así que desactivar no los altera.
- **Carpetas de CV** (`cv_procesados_ok`, `cv_duplicados`, `cv_errores` en `CV_STORAGE_DIR`): globales y de solo lectura; el
  cliente nunca manda una ruta, solo la carpeta (lista fija) y un nombre simple de archivo regular.
- **Limpiar, respaldar e importar** abarcan todas las tablas `recruiting_*` y las carpetas de CV de todas las empresas, por
  eso son de administradores. La restauración reemplaza los datos de Recruiting, exige texto de confirmación y aceptar las
  limitaciones, y revierte ante cualquier error.

### Diferencias con el original

- «Solo admin@admin.com» pasa a «rol administrador» (limpiar, respaldar, importar e historial).
- La restauración solo crea las empresas y usuarios que faltan (sin secretos: el usuario creado no puede ingresar hasta
  que se le resetee la clave) y no restaura grupos ni accesos. Un backup de RECLUIT se rechaza si su `core_usuarios` o
  `core_empresas` tiene columnas que el Core no tiene.
- Las rutas del ABM pasaron de `/recruiting/skills`... a `/recruiting/parametros/skills`...: las de solo lectura que usan
  los combos de Candidatos y Búsquedas no cambian.
- `GET /recruiting/api/dashboard`, `/areas` y el resto de lo que no es Parámetros no se tocaron.
