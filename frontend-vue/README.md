# Dicsys Core - Nueva interfaz (Vue 3) - Piloto

Primera implementacion de la nueva arquitectura frontend. Convive con el frontend actual
(Flask + Jinja + HTMX/Alpine), que no se modifica: cada pantalla nueva vive bajo `/v2/...`.

Pantallas: **Blacklist** (`/v2/recruiting/blacklist`), con datos reales: lista los candidatos con `is_blacklist` por el proxy
`/api/v1` (`GET /recruiting/blacklist`, todas las paginas; busqueda, filtro por motivo y paginacion en el navegador) y
«Reactivar persona» los quita (`DELETE /recruiting/candidatos/<id>/blacklist`). Pruebas de sus reglas:
`node --test tests/blacklist_reglas.test.mjs`.
**Nuevo Candidato** (`/v2/recruiting/candidatos/nuevo`), con datos reales: `/recruiting/candidatos/nuevo` (Flask) redirige
ahi conservando `busqueda_id` y `volver`. Usa el proxy `/api/v1` y, para adjuntar el CV, la ruta multipart de Flask
`/recruiting/candidatos/<id>/cv`. Pruebas de sus reglas: `node --test tests/candidato_nuevo_validacion.test.mjs`.
**Candidatos** (`/v2/recruiting/candidatos`), la grilla, con datos reales y paginacion del servidor: `/recruiting/candidatos`
(Flask) redirige ahi conservando filtros, pagina y tamano (la URL de la SPA usa los mismos nombres: `page`, `limit`,
`busqueda`, `seniority`, `ubicacion`, `puesto`, `categorias`, `skills`, `estado`, `fuente`, `accion`, `volver`). Usa el proxy
`/api/v1` (listado, permisos, catalogos, baja) y las rutas de Flask de siempre para las cargas de CV (multipart), el
detalle del pipeline y asignar a una busqueda. No tiene entrada propia en el menu: se llega por el item Candidatos.
Pruebas de sus reglas: `node --test tests/candidatos_listado.test.mjs`.
**Ficha del candidato** (`/v2/recruiting/candidatos/<id>`), solo lectura y con datos reales: `/recruiting/candidatos/<id>`
(Flask) redirige ahi conservando `volver`. Usa el proxy `/api/v1` (candidato y catalogos de ubicacion). «Editar» lleva a la pantalla de edicion.
**Editar candidato** (`/v2/recruiting/candidatos/<id>/editar`), con datos reales: `/recruiting/candidatos/<id>?editar=1`
(Flask) redirige ahi conservando `volver`. Lee el candidato y los catalogos por el proxy `/api/v1`, guarda con la ruta de
Flask de siempre (`PUT /recruiting/candidatos/<id>`) y reemplaza el CV con la ruta multipart
`/recruiting/candidatos/<id>/cv`. Guardar y Cancelar vuelven a la ficha. Pruebas de sus reglas:
`node --test tests/candidato_editar_formulario.test.mjs`.
«Agregar a Blacklist» pide un motivo del catalogo (`GET /recruiting/blacklist/motivos`) y confirma
(`POST /recruiting/candidatos/<id>/blacklist`); al guardar vuelve a la grilla de Candidatos (la de `?volver=` o la
pagina anterior, con sus filtros y pagina; si no, la general) con `?aviso=blacklist`, que la grilla muestra y limpia.
Un candidato bloqueado muestra «En Blacklist», el motivo y la fecha, y «Quitar de Blacklist» (con confirmacion).
E2E: `e2e/specs/04-ficha-candidato.spec.ts` y `e2e/specs/16-blacklist.spec.ts`.
**Pipeline** (`/v2/recruiting/gestion-busquedas`, vista global o seleccion individual, y
`/v2/recruiting/oportunidades/<id>/pipeline`, el Pipeline de una busqueda), con datos reales: las URLs de Flask de
siempre redirigen ahi conservando `vista`, `alcance_candidatos`, `etapas` y `columna`. Consulta por el proxy `/api/v1`;
mover de etapa, descartar y reingresar (con el adjunto, multipart) usan la ruta de Flask de siempre
(`/recruiting/oportunidades/<id>/candidatos/<id>/etapa`). «Ver Detalles» y «Agregar candidato» siguen en Flask.
Pruebas de sus reglas: `node --test tests/pipeline_reglas.test.mjs`; E2E: `e2e/specs/13-pipeline.spec.ts`.
**Dashboard Recruiting** (`/v2/recruiting/dashboard`), metricas con datos reales: `/recruiting/dashboard` (Flask) redirige
ahi conservando `periodo`, `area` y `seniority`. El rol de Dicsys Core decide el dashboard: Administrador ve el Manager
Dashboard (`VistaManager`: resultados, tendencias, «Usuarios externos» y detalle operativo, segun `gerencial` de la API);
Usuario, el Dashboard Recruiting (`VistaOperativa`, panel operativo). Colores por significado en `dashboard/paleta.ts`.
Periodo: combos Mes o trimestre y Año, cada uno con «Todos» (`periodo=2026-11`, `2026-T4`, `2026`, `todos-11`, `todos-T4` o `todos`); seniority del catalogo de niveles.
Una sola consulta (`GET /api/v1/recruiting/dashboard/metricas`) alimenta toda la pantalla (sin selector de vistas); los graficos
son HTML/CSS y SVG para las lineas (sin dependencias nuevas) con su vista de tabla. Detalle de las metricas en `docs/modulos/recruiting.md`.
Pruebas de sus reglas: `node --test tests/dashboard_metricas.test.mjs`; E2E: `e2e/specs/20-dashboard-metricas.spec.ts`.

## Stack

Vue 3 (Composition API, `<script setup>`) - TypeScript estricto - Vite - Vue Router -
Tailwind CSS 4 - Pinia (sesion) - TanStack Query (datos de servidor) - iconos Lucide
(los mismos del frontend actual) - PrimeVue 4 como biblioteca de componentes (en prueba).

### PrimeVue 4

- Version fijada en 4.x (`primevue@4` + `@primeuix/themes@2`; la 5 ya existe y no se usa).
- Tema: `src/styles/primevue-preset.ts` (preset Aura con la paleta Dicsys). Los ajustes visuales
  comunes a todos los componentes van ahi, no en cada pantalla.
- Convive con Tailwind por capas CSS (`@layer theme, base, primevue, components, utilities` en
  `main.css` y `cssLayer` en `main.ts`): las utilidades de Tailwind pueden ajustar un componente de PrimeVue.
- Los componentes se importan uno por uno en cada archivo (`import DataTable from 'primevue/datatable'`).
- Patron de listado + detalle: `modules/recruiting/blacklist/components/` (DataTable con seleccion de fila y Dialog).

## Como se integra

- `npm run build` compila la SPA dentro de `frontend/static/vue/`.
- Flask (`frontend/modulos/vue_app/app_module.py`) sirve ese `index.html` en `/v2/<ruta>`,
  detras del mismo `login_required` y la misma sesion de siempre, e inyecta en el HTML los
  datos de sesion (usuario, empresa, menu) en `<script id="dicsys-bootstrap">`.
- El acceso en el menu lateral actual es un item del registry del backend (con su permiso por grupo) cuya `ruta` es un
  endpoint de Flask que exige el permiso y redirige a `/v2` (como Blacklist: `recruiting.blacklist`); con el endpoint en
  `ENDPOINTS_MIGRADOS_A_VUE` se dibuja en `core/base.html` con el estandar visual de pantallas Vue: fondo verde suave y
  linea verde. `PANTALLAS_VUE` (hoy vacio) es solo para accesos sin permiso propio. Los items de siempre cuya pantalla ya es Vue
  (por ejemplo «Candidatos») usan ese mismo verde cuando estan activos (la grilla y la ficha); lo decide `AppSidebar.vue`
  comparando la url del item con la ruta de la SPA, asi que una pantalla migrada nueva no necesita configuracion.

## Comandos

```bash
npm install        # una vez
npm run build      # chequeo de tipos + compilacion hacia frontend/static/vue
npm run build:watch  # recompila al guardar (para ver los cambios en http://localhost/v2/...)
npm run dev        # servidor de desarrollo aislado: http://localhost:5173/v2/recruiting/blacklist
```

`npm run dev` no pasa por Flask: usa una sesion y un menu de demostracion.

## Estructura

```
src/
  core/            base comun: bootstrap de sesion, stores Pinia, layout (encabezado y menu)
  modules/<modulo>/<pantalla>/
    api/           contrato de datos (repository) y su implementacion
    composables/   consultas TanStack Query
    components/    componentes de la pantalla
  router/          rutas de la SPA (base /v2/)
  styles/main.css  tokens de diseno (mismos colores y tipografia que core/base.html)
```

## Agregar una pantalla

1. Crear `src/modules/<modulo>/<pantalla>/` y registrar la ruta en `src/router/index.ts`.
2. Para el menu y el permiso, como Blacklist: item en el registry del modulo (`backend/modules/<modulo>/__init__.py`),
   endpoint de Flask con `require_permiso` que redirige a `/v2`, ruta especifica con el mismo permiso en
   `frontend/modulos/vue_app/app_module.py` y el endpoint en `ENDPOINTS_MIGRADOS_A_VUE`.
3. `npm run build`.

## Pendiente de definir

- Despliegue: `frontend/static/vue/` debe existir en el servidor (versionar el compilado o compilar en la imagen Docker).
- Permisos: hoy la pantalla solo exige sesion iniciada.

## Nuevo Candidato: pruebas manuales pendientes

Sin Playwright y sin crear registros reales, quedan para probar a mano en el ambiente de test (con un usuario del
grupo habitual y otro sin el item Candidatos):

1. `/recruiting/candidatos/nuevo` abre la pantalla Vue; con `?busqueda_id=<uuid>&volver=/recruiting/...` los conserva.
2. Acceso directo a `/v2/recruiting/candidatos/nuevo` sin el item Candidatos: responde 403 (con sesion y permiso: abre).
3. Provincias, puestos, seniority, skills y competencias cargan; la ciudad se habilita al elegir provincia y se limpia al cambiarla.
4. Obligatorios (nombres, apellido, email, telefono), fecha (DD-MM-AAAA, 1900-2010) y formato del email; limpiar el Puesto y guardar.
5. Alta con y sin CV; con CV invalido (formato o mas de 2 MB); alta que el backend rechaza (se muestra su mensaje).
6. Alta desde una busqueda asignada (grupo EXTERNOS).
7. Doble clic en Guardar crea un solo candidato; Volver y Cancelar llevan al origen; revisar el aspecto a distintos anchos.
