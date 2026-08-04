# Conector Plane ↔ Claude

Conecta un agente de Claude a tu instancia self-hosted de Plane (`https://plane.plataformaceleste.com`, workspace `proyectos`) para consultar y operar issues: estado, fechas, responsables, descripciones, y creación de tareas.

No escribimos un servidor MCP propio: usamos el oficial de Plane, [`makeplane/plane-mcp-server`](https://github.com/makeplane/plane-mcp-server) (Python + FastMCP, 100+ tools). Este repo contiene la configuración para conectarlo de 3 formas distintas, según quién lo use:

| Modo | Para quién | Transporte |
|---|---|---|
| [1. Daemon local persistente](#1-daemon-local-persistente---para-vos-en-esta-pc) | Vos, en esta PC, desde cualquier proyecto/sesión de Claude | HTTP en `localhost:8211` |
| [2. Template stdio por-repo](#2-template-stdio-por-repo---para-tus-empleados) | Cada empleado, en su propia PC, con su propio PAT | stdio (proceso por sesión) |
| [3. Self-hosted remoto](#3-self-hosted-remoto---para-claudeai-web) | Acceso desde claude.ai (web), sin depender de tu PC | HTTP en un servidor propio con TLS |

Los 3 modos usan el mismo paquete (`plane-mcp-server` vía `uvx`/Docker) y las mismas credenciales de Plane (PAT personal) — lo único que cambia es dónde corre el proceso y cómo se conecta cada cliente.

## 0. Generar tu Personal Access Token (PAT) en Plane

1. Entrá a tu Plane → **Profile Settings → API Tokens** (o **Workspace Settings → Access Tokens**).
2. **Add access token**, ponele un nombre, generalo.
3. Copiá el token — no se vuelve a mostrar.

Datos ya confirmados de esta instancia:
- `PLANE_BASE_URL=https://plane.plataformaceleste.com`
- `PLANE_WORKSPACE_SLUG=proyectos`

### Requisitos comunes
- [`uv`](https://docs.astral.sh/uv/) instalado (trae `uvx`).
- **Nota Windows + OneDrive:** si tu carpeta de usuario está sincronizada con OneDrive, `uv` puede fallar al instalar paquetes por un problema de hardlinks (error `os error 396`). Todos los scripts de este repo ya fijan `UV_LINK_MODE=copy` para evitarlo.

---

## 1. Daemon local persistente — para vos, en esta PC

Un único proceso HTTP corriendo en `http://localhost:8211`, arrancado automáticamente al iniciar sesión de Windows. Cualquier instancia de Claude en esta PC (Claude Code en cualquier repo, Claude Desktop) se conecta al mismo proceso en vez de que cada sesión lance su propio `uvx` — arranque más rápido y un solo lugar donde vive la config.

### Setup (ya hecho en esta PC)
1. `variables.env` (copiado de `variables.env.example`, gitignored) con `PLANE_BASE_URL` y credenciales OAuth dummy — **el modo HTTP del server monta siempre la app OAuth además de la de API-key, así que esas 3 variables son obligatorias para que el proceso arranque**, aunque no se use el login OAuth.
2. `scripts/run-mcp-http-daemon.ps1` carga `variables.env` y ejecuta `uvx plane-mcp-server http`.
3. `scripts/install-daemon-autostart.ps1` registró una Scheduled Task (`PlaneMcpDaemon`) que corre ese script al iniciar sesión, oculta, con reintento automático. Para desinstalarla: `scripts\uninstall-daemon-autostart.ps1`.
4. Registrado en Claude Code a **nivel usuario** (no solo este repo), disponible en cualquier proyecto:
   ```
   claude mcp add --scope user --transport http plane-daemon http://localhost:8211/http/api-key/mcp \
     --header "Authorization: Bearer <tu-PAT>" \
     --header "x-workspace-slug: proyectos"
   ```
   Verificado con `claude mcp list` → `plane-daemon ... ✓ Connected`.

### Claude Desktop
Agregá esto a tu `claude_desktop_config.json`:
```json
{
  "mcpServers": {
    "plane-daemon": {
      "type": "http",
      "url": "http://localhost:8211/http/api-key/mcp",
      "headers": {
        "Authorization": "Bearer <tu-PAT>",
        "x-workspace-slug": "proyectos"
      }
    }
  }
}
```

### Notas
- El servidor escucha en `0.0.0.0:8211` (todas las interfaces, hardcodeado por el propio server) — o sea que también es alcanzable desde tu red local, no solo desde `localhost`. Si no querés eso, bloqueá el puerto 8211 entrante en el Firewall de Windows.
- El PAT vive en la config de Claude (`~/.claude.json` / `claude_desktop_config.json`), no en un archivo de este repo.
- Reiniciar el daemon manualmente: matá el proceso `plane-mcp-server`/`uvx` y volvé a correr `scripts\run-mcp-http-daemon.ps1`, o simplemente reiniciá sesión (la Scheduled Task lo levanta).

---

## 2. Template stdio por-repo — para tus empleados

Cada empleado clona este repo en su propia PC, genera su propio PAT (paso 0) y corre su propia copia local — sin depender de tu PC ni de un servidor central. Esto es lo que arma `.mcp.json` + `scripts/run-mcp-stdio.ps1`.

### Onboarding de un nuevo empleado
1. Cloná este repo (o copiá estos archivos: `.mcp.json`, `scripts/run-mcp-stdio.ps1`, `.env.example`, `.gitignore`).
2. Generá tu propio PAT en Plane (paso 0 de este README).
3. Copiá `.env.example` a `.env` y completá tus 3 valores:
   ```
   PLANE_API_KEY=tu_token_personal
   PLANE_WORKSPACE_SLUG=proyectos
   PLANE_BASE_URL=https://plane.plataformaceleste.com
   ```
4. Abrí el repo en Claude Code — detecta `.mcp.json` automáticamente. Confirmá con `/mcp` que "plane" está conectado.
5. **Claude Desktop** (opcional): mismo bloque que en la sección 1 pero con `command`/`args` (stdio) en vez de `type: http` — ver `.mcp.json` de este repo como referencia, apuntando el `-File` al path absoluto en su PC.

Cada empleado solo puede ver/operar lo que su propio usuario de Plane tiene permitido — no hay credenciales compartidas.

---

## 3. Self-hosted remoto — para claude.ai (web)

El gateway hosteado de Plane (`mcp.plane.so`) solo sirve Plane Cloud, no instancias self-hosted — así que para usar el conector desde claude.ai (no Claude Code/Desktop) hay que self-hostear el transporte HTTP en un servidor propio con TLS (no tu PC personal).

### Setup
1. Copiá `variables.env.example` a `variables.env` en el servidor (gitignored). Con `PLANE_BASE_URL` + las 3 variables OAuth (dummy alcanza si solo vas a usar el endpoint de API-key) es suficiente para arrancar.
2. `docker compose up -d` — levanta `mcp` (puerto `8211`) y `valkey` (cache/sesiones, requerido por el server).
3. Poné el puerto `8211` detrás de tu reverse proxy con TLS (Nginx/Traefik/Caddy) en un subdominio propio, ej. `https://mcp.plataformaceleste.com`. Eso queda fuera de este repo — depende de tu infraestructura.
4. Verificá logs: `docker compose logs mcp` sin errores, y que el endpoint HTTPS responda.

### Registrar el conector en claude.ai
**Settings → Connectors → Add custom connector**:
- **URL**: `https://mcp.plataformaceleste.com/http/api-key/mcp`
- **Headers personalizados**:
  - `Authorization`: `Bearer <tu-PAT>`
  - `x-workspace-slug`: `proyectos`

Este modo (PAT por header, validado contra la API de Plane en cada request) es el más simple para arrancar — no requiere registrar una OAuth app real en Plane, solo los valores dummy de `variables.env` para que el proceso levante. Si más adelante lo va a usar más de una persona desde claude.ai, conviene migrar al endpoint OAuth real (`/http/mcp`), que requiere registrar una app en **Plane → Workspace Settings → Integrations → Build your own** (3 redirect URIs: `/callback`, `/http/auth/callback`, `/auth/callback`, scopes read+write) y reemplazar los valores dummy de `PLANE_OAUTH_PROVIDER_CLIENT_ID/SECRET/BASE_URL` por los reales — así cada persona se autentica con su propia cuenta de Plane en vez de compartir un token por header.

---

## Verificación (cualquier modo)

- **Lectura**: pedile al agente "listame las tareas abiertas del proyecto X" y confirmá que trae datos reales de Plane.
- **Escritura**: en un issue de prueba, pedile que cambie el estado, la fecha (`start_date`/`target_date`), el responsable y la descripción; confirmá los cambios en la UI de Plane.
- **Creación**: pedile que cree un issue nuevo en un proyecto de prueba.

## Seguridad

- `.env` y `variables.env` están en `.gitignore` — nunca se commitean. Cada quien genera su propio PAT; no se comparten tokens entre personas.
- El endpoint remoto (modo 3) debe ir siempre detrás de TLS: el PAT viaja en cada request como header.
- Si rotás o revocás un PAT, actualizá el `.env` local correspondiente y/o las credenciales del connector en claude.ai / Claude Desktop.
- El daemon local (modo 1) escucha en todas las interfaces de red (`0.0.0.0:8211`); restringilo por Firewall si tu PC está en una red compartida y no querés que sea alcanzable desde otros equipos.
