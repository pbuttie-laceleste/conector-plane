# Conector Plane ↔ Claude

Conecta Claude a la instancia self-hosted de Plane de La Celeste para **consultar y operar**
work items, proyectos, ciclos y módulos desde el chat.

No hay servidor propio: usamos el MCP oficial de Plane,
[`makeplane/plane-mcp-server`](https://github.com/makeplane/plane-mcp-server), desplegado en
nuestra infraestructura.

> **Estado: en producción.** El servidor está arriba y verificado end-to-end.
> Claude Code y Claude Desktop están conectados. Falta claude.ai web (ver
> [Pendientes](#pendientes)).

## Datos de la instancia

| | |
|---|---|
| Plane | `https://plane.plataformaceleste.com` — workspace `proyectos` |
| Versión | 1.3.1, edición `PLANE_COMMUNITY`, self-managed |
| Endpoint MCP | `https://mcp.plataformaceleste.com/http/api-key/mcp` |
| Autenticación | headers: `Authorization: Bearer <PAT>` + `x-workspace-slug: proyectos` |

---

## Arquitectura

**Un solo modo: remoto.** El MCP corre siempre en el servidor, detrás de TLS, y **todos** los
clientes se conectan a la misma URL con **su propio PAT**. No hay daemons locales ni procesos
por repositorio.

```
Claude Code (VS Code) ─┐
Claude Desktop ────────┼─► https://mcp.plataformaceleste.com ─► Traefik ─► 10.10.10.109:8211
claude.ai (web) ───────┘         (cada cliente manda su propio PAT por header)
                                                                      │
                                                                      ▼
                                                   plane.plataformaceleste.com (API de Plane)
```

**Por qué remoto y nada más:** claude.ai web no puede alcanzar `localhost`, así que el servidor
remoto hace falta igual; sostener además daemons locales duplicaría infraestructura sin ningún
beneficio. Y el PAT por persona mantiene la autoría y los permisos correctos dentro de Plane.

### Dónde vive

| | |
|---|---|
| Host | CT **109** del Proxmox (el mismo que Plane) |
| Carpeta | `/opt/stacks/plane-mcp` — `docker-compose.yaml` + `variables.env` |
| Contenedores | `plane-mcp-mcp-1` (v0.3.1) y `plane-mcp-valkey-1` — `restart: always` |
| Regla de Traefik | `/home/laceleste/stacks/traefik/dynamic/mcp.yml` |
| Deploy | `scripts/deploy_mcp.py` — 3 etapas con confirmación, reutilizable |

`docker-compose.yml` de este repo es la copia versionada de lo que corre en el servidor.

---

## Regla de negocio

**En la UI de Plane los humanos solo consultan.** Toda escritura — proyectos, work items,
módulos, ciclos, estados, comentarios — la hace el agente vía MCP. Nadie carga tareas a mano.

Esto implica que los PAT necesitan permiso de escritura, y que las convenciones tienen que ser
estrictas para que el agente escriba siempre igual. Esas convenciones viven en el
`CLAUDE.md` global de cada máquina (ver [Capa de automatización](#capa-de-automatización)).

---

## Conectar una máquina nueva (onboarding)

### 0. Generar tu PAT (lo hace cada persona, una sola vez)

En Plane: **Profile Settings → API Tokens → Add access token**. Copialo en el momento — no se
vuelve a mostrar. Nunca lo pegues en un chat ni lo commitees.

### 1. Correr el script

Con [Claude Code](https://claude.com/claude-code) ya instalado y sesión iniciada:

```powershell
git clone https://github.com/pbuttie-laceleste/conector-plane.git
cd conector-plane
powershell -ExecutionPolicy Bypass -File .\scripts\onboard.ps1
```

El `-ExecutionPolicy Bypass` hace falta: por defecto Windows no ejecuta scripts `.ps1`.

El script pide el usuario de Plane y el PAT (oculto al tipear) y hace las tres cosas:

1. `claude mcp add --scope user` del server `plane` — queda disponible en **todos** tus repos.
2. Inserta las reglas de Plane en tu `~/.claude/CLAUDE.md`, **entre marcadores**: si ya tenías
   reglas propias ahí, no se tocan.
3. Copia el skill `/cierre-jornada` a `~/.claude/skills/`.

Y verifica el handshake contra el servidor. Es **idempotente**: cuando cambien las reglas o
aparezca un proyecto nuevo, `git pull` y volvé a correrlo — con `-SkipMcp` si no querés volver
a tipear el PAT.

Después: reiniciar Claude Code, `/mcp` tiene que decir `plane ✓ Connected`.

### 2. Verificar

Preguntale a Claude "listame las tareas abiertas de Helpdesk". Si contesta, está listo.

---

## Configuración manual (si el script no aplica: Mac, Linux, Claude Desktop)

### Claude Code

```bash
claude mcp add --scope user --transport http plane \
  https://mcp.plataformaceleste.com/http/api-key/mcp \
  --header "Authorization: Bearer <tu-PAT>" \
  --header "x-workspace-slug: proyectos"
```

`--scope user` es importante: lo deja disponible en **todos** tus proyectos, no solo en este
repo. Verificá con `/mcp` → `plane ✓ Connected`.

### Claude Desktop

En `%APPDATA%\Claude\claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "plane": {
      "type": "http",
      "url": "https://mcp.plataformaceleste.com/http/api-key/mcp",
      "headers": {
        "Authorization": "Bearer <tu-PAT>",
        "x-workspace-slug": "proyectos"
      }
    }
  }
}
```

Reiniciar Claude Desktop después de editarlo.

### claude.ai (web)

Todavía no resuelto — ver [Pendientes](#pendientes).

---

## Capa de automatización

Dos archivos, **globales en cada máquina** (no viven en este repo porque aplican a todos los
proyectos, no solo a este):

> Ambos se versionan en este repo, en [`shared/`](shared/), y `scripts/onboard.ps1` los
> instala. La copia del repo es la fuente de verdad: si cambia una regla, se edita ahí,
> se commitea, y cada uno hace `git pull` + `onboard.ps1 -SkipMcp`.

### `~/.claude/CLAUDE.md` — las reglas

Claude las lee solo, al arrancar cualquier sesión. Fijan: la regla de negocio de arriba, la
prohibición absoluta de borrar en Plane, el mapa de proyectos con sus IDs, los miembros del
workspace, los estados, el formato de los títulos y los gotchas del MCP.

### `~/.claude/skills/cierre-jornada/SKILL.md` — el cierre del día

El comando `/cierre-jornada` lee los commits del día, encuentra las tareas citadas y las
actualiza en Plane (comentario con lo hecho + cambio de estado), sin pedir confirmación.

**Convención de commits** — es el vínculo entre el código y Plane:

```
PROYE-12: agregar validacion de email            → mueve la tarea a In Progress
PROYE-12: agregar validacion de email (cierra)   → mueve la tarea a Done
```

Marcadores de cierre válidos: `cierra`, `closes`, `close`, `fix`, `fixes`. Un commit puede citar
varias tareas. Los commits sin tarea no se pierden: aparecen en el resumen para que decidas si
les falta una.

Nunca reabre una tarea que ya está en `Done` o `Cancelled`, y nunca crea tareas que no existan.

---

## Qué se puede hacer

El MCP expone **30 tools consolidadas**. `project`, `workitem`, `cycle`, `module` y `state`
tienen todas `create` / `update` / `delete`. Además hay `milestone`, `initiative`, `page`,
`template`, `work_log`, `label`, `member`, `intake`, `workitem_relation`, `workitem_comment`.

No hizo falta escribir un wrapper sobre la API REST — la cobertura del MCP oficial alcanza.

### Gotchas

- **Epics**: no tienen tools propias. Son work items cuyo type se llama `Epic`; resolver con
  `workitem_type resolve` y pasar el `type_id`.
- **Filtros PQL**: llamar `get_pql_reference` antes de componer cualquier filtro `pql`.
- **Sin token** el endpoint devuelve `401` con un `www-authenticate` propio del MCP. Ojo: un
  `GET` simple da `403` y confunde — para probar a mano hay que usar `POST`.
- **La imagen no tiene tag `latest`** — los tags reales son `stable` y `vX.Y.Z`.

### Limitaciones contra Plane Community 1.3.1

El MCP v3.2.0 asume una API más nueva que la nuestra. Dos llamadas devuelven **HTTP 404**:

| Llamada | Workaround |
|---|---|
| `project list` | Usar el mapa de proyectos del `CLAUDE.md`. `project retrieve` con `project_id` sí funciona. |
| `state list` sin `project_id` | Pasar siempre `project_id`. No hay catálogo de estados a nivel workspace. |

Regla general: si una tool tira 404, probar el equivalente con `project_id` explícito antes de
darla por perdida. La API REST de Plane (`/api/v1/workspaces/proyectos/...`) responde bien a
las dos cosas, si alguna vez hace falta el dato a mano.

---

## Verificación

- **Handshake**: un `POST` de `initialize` al endpoint debe devolver `200` y
  `serverInfo: "Plane MCP Server (header-http)"`.
- **Lectura**: "listame las tareas abiertas de Helpdesk".
- **Escritura**: en un work item de `Prueba` (`PROYE`), cambiar estado, fechas y responsable, y
  confirmarlo en la UI.
- **Creación**: crear un work item nuevo en `Prueba`.

## Seguridad

- `.env` y `variables.env` están en `.gitignore` — nunca se commitean.
- Cada persona genera su propio PAT. **No se comparten tokens.**
- El PAT viaja como header en cada request: el endpoint va siempre detrás de TLS.
- El PAT vive en la config del cliente (`~/.claude.json`, `claude_desktop_config.json`), no en
  archivos de este repo.
- Si se rota o revoca un PAT, hay que actualizarlo en cada cliente de esa persona.

## Pendientes

1. **claude.ai (web)** — el endpoint de API-key necesita headers personalizados; hay que
   confirmar si el conector custom de claude.ai los acepta. Si no, el camino es el endpoint
   OAuth `/http/mcp`, que ya está montado y publica descubrimiento válido con registro dinámico
   de clientes — pero requiere reemplazar los `PLANE_OAUTH_PROVIDER_*` dummy de
   `variables.env` por credenciales reales de una app registrada en Plane. Falta verificar que
   Plane Community 1.3.1 permita registrar apps OAuth.
2. **Onboarding de empleados** — el tooling ya está (`scripts/onboard.ps1` + `shared/`);
   falta correrlo en las máquinas de `pbuttie` y `jzuin`. Solo Windows: para Mac/Linux hoy hay
   que seguir la [configuración manual](#configuración-manual-si-el-script-no-aplica-mac-linux-claude-desktop).

## Archivos obsoletos

Estos scripts corresponden a los modos local y por-repo, **descartados**. Se conservan solo por
referencia histórica; no los uses:

- `scripts/run-mcp-http-daemon.ps1`, `scripts/install-daemon-autostart.ps1`,
  `scripts/uninstall-daemon-autostart.ps1` — daemon local en `localhost:8211`.
- `scripts/run-mcp-stdio.ps1`, `.env`, `.env.example` — modo stdio por repositorio.
