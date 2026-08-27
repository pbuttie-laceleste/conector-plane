"""
Despliega el servidor MCP de Plane (el "traductor" entre Claude y Plane) en la
infraestructura de La Celeste, y lo publica en https://mcp.plataformaceleste.com

Que hace, en orden:
  ETAPA 1 — escribe /opt/stacks/plane-mcp/{docker-compose.yaml,variables.env}
            dentro del CT 109 (donde ya vive Plane) y levanta el stack.
  ETAPA 2 — agrega el dominio `mcp` a Traefik apuntando a http://10.10.10.109:8211,
            reutilizando las funciones del repo scripts_servidor (hace backup solo).
  ETAPA 3 — verifica que el endpoint publico responda.

Cada etapa pide confirmacion antes de tocar nada. Todo es reversible:
  - bajar el stack : pct exec 109 -- bash -c 'cd /opt/stacks/plane-mcp && docker compose down -v'
  - quitar el link : python menu.py -> Manejar links -> Eliminar dominio

Uso:
    python scripts/deploy_mcp.py

Requisitos: paramiko, python-dotenv, pyyaml (ya instalados por scripts_servidor).
"""

import os
import sys
import textwrap
from pathlib import Path

import paramiko
from dotenv import load_dotenv

# ── configuracion ─────────────────────────────────────────────────────────────

SCRIPTS_SERVIDOR = Path(r"C:\Users\PCLOC\OneDrive\Documents\GitHub\scripts_servidor")

CT_PLANE      = "109"                      # LXC donde vive Plane
CT_IP         = "10.10.10.109"             # IP interna de ese LXC
MCP_PORT      = "8211"
MCP_DIR       = "/opt/stacks/plane-mcp"
MCP_IMAGE     = "makeplane/plane-mcp-server:v0.3.1"   # OJO: no existe tag `latest`
SUBDOMINIO    = "mcp"
PLANE_URL     = "https://plane.plataformaceleste.com"
MCP_URL       = "https://mcp.plataformaceleste.com"

COMPOSE = textwrap.dedent(f"""\
    # Generado por conector-plane/scripts/deploy_mcp.py
    name: plane-mcp
    services:
      mcp:
        image: {MCP_IMAGE}
        restart: always
        ports:
          - "{MCP_PORT}:{MCP_PORT}"
        env_file:
          - variables.env
        environment:
          REDIS_HOST: valkey
          REDIS_PORT: "6379"
        depends_on:
          valkey:
            condition: service_healthy

      valkey:
        image: valkey/valkey:8-alpine
        restart: always
        volumes:
          - valkey-data:/data
        healthcheck:
          test: ["CMD", "valkey-cli", "ping"]
          interval: 5s
          timeout: 3s
          retries: 5

    volumes:
      valkey-data:
    """)

# El PAT NO va aca: cada cliente lo manda por header en cada conexion.
# Las 3 variables OAuth son obligatorias para que el proceso arranque aunque
# solo se use el endpoint /http/api-key/mcp — valores dummy alcanzan.
VARIABLES_ENV = textwrap.dedent(f"""\
    # Generado por conector-plane/scripts/deploy_mcp.py
    PLANE_BASE_URL={PLANE_URL}
    PLANE_OAUTH_PROVIDER_CLIENT_ID=dummy
    PLANE_OAUTH_PROVIDER_CLIENT_SECRET=dummy
    PLANE_OAUTH_PROVIDER_BASE_URL={MCP_URL}
    """)

BOLD, DIM, GREEN, RED, YELLOW, CYAN, RESET = (
    "\033[1m", "\033[2m", "\033[92m", "\033[91m", "\033[93m", "\033[96m", "\033[0m"
)


def titulo(txt):
    print(f"\n{CYAN}{BOLD}{'=' * 62}{RESET}")
    print(f"{CYAN}{BOLD}  {txt}{RESET}")
    print(f"{CYAN}{'=' * 62}{RESET}")


def confirmar(msg):
    return input(f"\n  {BOLD}{msg} (s/N):{RESET} ").strip().lower() == "s"


# ── conexion al host Proxmox ──────────────────────────────────────────────────

def conectar_proxmox(cfg):
    cli = paramiko.SSHClient()
    cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    cli.connect(
        cfg["SSH_HOST"],
        username=cfg["SSH_USER"],
        port=int(cfg.get("SSH_PORT", 22)),
        password=cfg.get("SSH_PASSWORD", ""),
        timeout=30,
    )
    return cli


def run(cli, cmd, timeout=600):
    _, out, err = cli.exec_command(cmd, timeout=timeout)
    code = out.channel.recv_exit_status()
    return code, out.read().decode(errors="replace").strip(), err.read().decode(errors="replace").strip()


def escribir_en_ct(cli, ruta, contenido):
    """Escribe un archivo dentro del CT via heredoc con delimitador citado."""
    cmd = f"pct exec {CT_PLANE} -- bash -c \"cat > {ruta} <<'__EOF__'\n{contenido}__EOF__\""
    return run(cli, cmd)


# ── etapas ────────────────────────────────────────────────────────────────────

def etapa1(cli):
    titulo("ETAPA 1 — instalar el traductor dentro del CT 109")
    print(f"  Carpeta : {MCP_DIR}  (dentro del CT {CT_PLANE})")
    print(f"  Imagen  : {MCP_IMAGE}")
    print(f"  Puerto  : {CT_IP}:{MCP_PORT}")
    print(f"  {DIM}No toca el stack de Plane: es una carpeta y una red docker aparte.{RESET}")

    if not confirmar("¿Escribir los archivos y levantar el stack?"):
        print(f"  {DIM}Etapa 1 salteada.{RESET}")
        return False

    print(f"\n  Creando {MCP_DIR}...")
    code, _, err = run(cli, f"pct exec {CT_PLANE} -- mkdir -p {MCP_DIR}")
    if code != 0:
        print(f"  {RED}Fallo creando la carpeta: {err}{RESET}")
        return False

    for ruta, contenido in [
        (f"{MCP_DIR}/docker-compose.yaml", COMPOSE),
        (f"{MCP_DIR}/variables.env", VARIABLES_ENV),
    ]:
        code, _, err = escribir_en_ct(cli, ruta, contenido)
        estado = f"{GREEN}ok{RESET}" if code == 0 else f"{RED}FALLO: {err}{RESET}"
        print(f"  Escrito {ruta}: {estado}")
        if code != 0:
            return False

    print(f"\n  Levantando el stack (baja imagenes, puede tardar un par de minutos)...")
    code, out, err = run(cli, f"pct exec {CT_PLANE} -- bash -c 'cd {MCP_DIR} && docker compose up -d'")
    print(textwrap.indent((out or err)[-2500:], "    "))
    if code != 0:
        print(f"  {RED}El stack no levanto (exit {code}).{RESET}")
        return False

    print(f"\n  Estado de los contenedores:")
    print(textwrap.indent(run(cli, f"pct exec {CT_PLANE} -- bash -c 'cd {MCP_DIR} && docker compose ps'")[1], "    "))

    # El contenedor tarda unos segundos en atender: reintentar antes de dar por muerto.
    print(f"\n  Probando el puerto desde adentro del CT...")
    out = ""
    for intento in range(1, 11):
        _, out, _ = run(
            cli,
            f"pct exec {CT_PLANE} -- bash -c "
            f"'curl -s -o /dev/null -w \"%{{http_code}}\" -X POST http://127.0.0.1:{MCP_PORT}/http/api-key/mcp'",
        )
        out = out.strip()
        print(f"    intento {intento}: HTTP {out or '(sin respuesta)'}")
        # 401 = el traductor atiende y rechaza por falta de token: correcto.
        if out.isdigit() and out != "000":
            break
        import time as _t
        _t.sleep(3)

    if not (out.isdigit() and out != "000"):
        print(f"  {YELLOW}El traductor no contesta todavia. Log:{RESET}")
        print(textwrap.indent(run(cli, f"pct exec {CT_PLANE} -- bash -c 'cd {MCP_DIR} && docker compose logs --tail 40 mcp'")[1], "    "))
        return False

    print(f"\n  {GREEN}{BOLD}Etapa 1 lista: el traductor esta prendido.{RESET}")
    return True


def etapa2(cli, cfg):
    titulo("ETAPA 2 — publicar el dominio en Traefik")
    print(f"  {SUBDOMINIO}.{cfg['BASE_DOMAIN']}  ->  http://{CT_IP}:{MCP_PORT}")
    print(f"  {DIM}Usa las funciones de scripts_servidor/manejar_links (hace backup solo).{RESET}")

    sys.path.insert(0, str(SCRIPTS_SERVIDOR))
    from manejar_links.modules.steps import add_domain, open_infra_ssh, scan_domains  # noqa: E402
    from manejar_links.modules.ssh import SSH  # noqa: E402

    host_ssh = SSH(
        host=cfg["SSH_HOST"],
        user=cfg["SSH_USER"],
        port=int(cfg.get("SSH_PORT", 22)),
        password=cfg.get("SSH_PASSWORD", ""),
        key_path=cfg.get("SSH_KEY_PATH", ""),
    )
    vm_ssh = open_infra_ssh(host_ssh, cfg)
    try:
        dominio = f"{SUBDOMINIO}.{cfg['BASE_DOMAIN']}"
        existentes = scan_domains(vm_ssh, cfg)

        print(f"\n  Dominios ya configurados ({len(existentes)}):")
        for d in existentes:
            print(f"    {d['domain']:<45} {d['url']}")

        if any(d["domain"] == dominio for d in existentes):
            print(f"\n  {YELLOW}'{dominio}' ya existe. No lo toco.{RESET}")
            print(f"  {DIM}Si apunta a otro lado, cambialo con: python menu.py -> Manejar links -> Modificar.{RESET}")
            return True

        if not confirmar(f"¿Agregar {dominio}?"):
            print(f"  {DIM}Etapa 2 salteada.{RESET}")
            return False

        add_domain(vm_ssh, cfg, dominio, f"http://{CT_IP}:{MCP_PORT}")
        print(f"\n  {GREEN}{BOLD}Etapa 2 lista.{RESET}")
        return True
    finally:
        vm_ssh.close()
        host_ssh.close()


def etapa3():
    titulo("ETAPA 3 — verificar desde afuera")
    import time
    import urllib.error
    import urllib.request

    url = f"{MCP_URL}/http/api-key/mcp"
    print(f"  Probando {url}")
    print(f"  {DIM}(Traefik toma el archivo nuevo solo, pero puede tardar unos segundos){RESET}\n")

    for intento in range(1, 7):
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=15) as r:
                code = r.status
        except urllib.error.HTTPError as e:
            code = e.code
        except Exception as e:
            code = f"error: {e}"

        print(f"  intento {intento}: {code}")
        # 4xx = el traductor contesta y rechaza la request sin credenciales: correcto.
        if isinstance(code, int) and code != 404:
            print(f"\n  {GREEN}{BOLD}El traductor responde publicamente.{RESET}")
            print(f"  {DIM}Un 400/401/406 aca es lo esperado: falta el token, que cada cliente manda.{RESET}")
            return True
        time.sleep(5)

    print(f"\n  {YELLOW}Sigue sin responder. Revisar el .yml de Traefik y los logs del CT 109.{RESET}")
    return False


def main():
    env_path = SCRIPTS_SERVIDOR / ".env"
    if not env_path.exists():
        print(f"{RED}No encontre {env_path}{RESET}")
        return 1
    load_dotenv(env_path)
    cfg = dict(os.environ)

    faltan = [k for k in ("SSH_HOST", "SSH_USER", "BASE_DOMAIN", "TRAEFIK_DYNAMIC_DIR", "VM_INFRA_HOST") if not cfg.get(k)]
    if faltan:
        print(f"{RED}Faltan variables en {env_path}: {', '.join(faltan)}{RESET}")
        return 1

    titulo("Desplegar el traductor Claude <-> Plane")
    print(f"  Proxmox : {cfg['SSH_HOST']}:{cfg.get('SSH_PORT', 22)}")
    print(f"  Destino : CT {CT_PLANE} ({CT_IP}) — junto a Plane")
    print(f"  Publica : {MCP_URL}")

    cli = conectar_proxmox(cfg)
    print(f"\n  {GREEN}Conectado al host Proxmox.{RESET}")
    try:
        if not etapa1(cli):
            print(f"\n{YELLOW}Se corto en la etapa 1. Nada quedo publicado hacia afuera.{RESET}")
            return 1
    finally:
        cli.close()

    cli = conectar_proxmox(cfg)
    try:
        if not etapa2(cli, cfg):
            print(f"\n{YELLOW}Se corto en la etapa 2.{RESET}")
            return 1
    finally:
        cli.close()

    etapa3()

    titulo("Listo")
    print(f"  Direccion del traductor : {MCP_URL}/http/api-key/mcp")
    print(f"  Headers que manda cada cliente:")
    print(f"    Authorization  : Bearer <tu PAT de Plane>")
    print(f"    x-workspace-slug: proyectos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
