# Plane (La Celeste) — reglas de escritura, aplican a TODOS los proyectos

Instancia: `https://plane.plataformaceleste.com` — workspace slug **`proyectos`**.
Acceso: MCP `plane` (remoto, configurado en `~/.claude.json`). Nunca usar la API REST
a mano si una tool del MCP hace el trabajo.

## Regla de oro
En la UI de Plane los humanos **solo consultan**. Toda escritura — proyectos, work items,
módulos, ciclos, estados, comentarios — la hace el agente vía MCP. Si el usuario pide
"cargá esto en Plane", se carga por MCP, no se le pide que lo haga a mano.

## Nunca borrar
No ejecutar jamás una acción `delete` (ni `archive`) sobre proyectos, work items, ciclos,
módulos o estados. Si algo parece que sobra, se mueve a `Cancelled` y se comenta por qué.
Única excepción: que el usuario lo pida explícitamente en ese mismo mensaje.

## Mapa de proyectos (fuente de verdad — el MCP no puede listarlos, ver Limitaciones)
| identifier | nombre | project_id |
|---|---|---|
| `PROYE`      | Prueba                | `ab5809d2-7aae-4caa-a97c-c1bbf8b43f44` |
| `INDICADORC` | Indicador Comercial   | `50b6a643-14f0-48a5-bfb4-a2b0495d2c55` |
| `HELPDESK`   | Helpdesk              | `47d16eea-e5b9-48f7-ac59-32176c31c08d` |
| `PROYECTOEJ` | Proyecto Ejemplo      | `d7e1b968-9684-4dd5-97df-bd6c7c35dd1c` |
| `PROYECTOLI` | Proyecto Liquidacion  | `a1af0647-c207-419d-b8db-dad4323e1999` |
| `MARKETING`  | Marketing             | `4c3ae60c-c0a2-4c8d-b715-b14113ad9fc3` |
| `CONECTOR`   | Conector Plane        | `03e484ab-5933-4858-b248-5ecdfe8f9467` |
| `PINITOS`    | Pinitos Navideños     | `b0f7b299-aa45-466f-9ec9-a25ae72e3ef2` |

Si aparece un proyecto nuevo, agregarlo a esta tabla **en el repo `conector-plane`**
(`shared/CLAUDE.plane.md`) en el mismo momento en que se crea, y avisarle al equipo que
vuelva a correr `scripts/onboard.ps1`.

## Miembros del workspace
| display_name | email | member_id |
|---|---|---|
| `ilinzoain` | ilinzoain@laceleste.com.ar | `994f212e-170a-445e-a6e7-7057a9e199ed` |
| `pbuttie`   | pbuttie@laceleste.com.ar   | `e3edfafd-3551-43f8-b360-aabda0a342b4` |
| `jzuin`     | jzuin@laceleste.com.ar     | `550f5105-6486-4e2b-b4a3-57d91279deab` |
| `tcarrizo`  | tcarrizo@laceleste.com.ar  | `8911b5e4-cb0f-4b6c-8490-be0fce09f8c2` |

El usuario de esta máquina es **{{DISPLAY_NAME}}**. Al crear un work item sin responsable
indicado, asignárselo a esa persona.

## Estados (los 5 por defecto, iguales en todos los proyectos)
`Backlog` (backlog) · `Todo` (unstarted) · `In Progress` (started) · `Done` (completed) ·
`Cancelled` (cancelled). Resolver el `state_id` con `state list` **pasando siempre
project_id**; no hay catálogo a nivel workspace.

## Cómo se escribe un work item
- **Título**: en español, en infinitivo, concreto, sin punto final. Ej: `Migrar el login a OAuth`.
  Nada de títulos vagos tipo `Arreglos varios`.
- **Descripción**: qué hay que hacer y cómo se sabe que está terminado. Si nace de una
  conversación, resumirla ahí — no dejarla solo en el chat.
- **Estado inicial**: `Backlog`, salvo que ya se esté trabajando (`In Progress`).
- Un work item = una unidad de trabajo entregable. Si no entra en un día, partirlo.

## Convención de commits (es el vínculo entre el código y Plane)
Todo commit relacionado a una tarea empieza con su identifier:

    PROYE-12: agregar validacion de email

Para cerrarla en el mismo commit, se agrega un marcador de cierre — `cierra`, `closes`,
`fix` o `fixes`:

    PROYE-12: agregar validacion de email (cierra)

Sin marcador, `/cierre-jornada` la mueve a `In Progress`. Con marcador, a `Done`.
Un commit puede citar varios identifiers.

## Gotchas del MCP de Plane
- **Epics**: no tienen tools propias. Son work items cuyo type se llama `Epic`; resolver
  el type con `workitem_type resolve` (project_id + name="Epic") y pasar `type_id`.
- **Filtros PQL**: llamar `get_pql_reference` ANTES de componer cualquier filtro `pql`.
- **De identifier a id**: usar `workitem retrieve_by_identifier` (ej. `PROYE-12`), no buscar a mano.
- **Crear un proyecto**: `project create` con `description` devuelve **HTTP 400 "Please provide
  valid detail"** PERO EL PROYECTO SE CREA IGUAL. No reintentar (da 409 por nombre duplicado):
  verificar con la API REST y seguir. Pasar solo `name` + `identifier`, y la descripcion aparte.
- **Un proyecto creado por API nace SIN ESTADOS.** Plane no siembra los 5 por defecto. Hay que
  crearlos a mano con `state create` antes de poder cargar work items:
  Backlog `#A3A3A3` backlog seq 15000 default · Todo `#3A3A3A` unstarted 30000 ·
  In Progress `#F59E0B` started 45000 · Done `#16A34A` completed 60000 ·
  Cancelled `#EF4444` cancelled 75000.

## Limitaciones conocidas contra Plane Community 1.3.1
Estas dos llamadas devuelven **HTTP 404** porque el MCP asume una API más nueva:
- `project list` → usar la tabla de proyectos de arriba. `project retrieve` con
  `project_id` sí funciona.
- `state list` **sin** `project_id` (scope workspace) → pasar siempre `project_id`.

Si una tool del MCP tira 404, probar el equivalente con `project_id` explícito antes de
dar por perdida la operación.
