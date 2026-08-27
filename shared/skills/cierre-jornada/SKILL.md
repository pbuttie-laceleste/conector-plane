---
name: cierre-jornada
description: Cierre de jornada — lee los commits del día en el repo actual, encuentra las tareas de Plane citadas en los mensajes y las actualiza (comentario + estado) vía el MCP `plane`. Usar cuando el usuario dice "cerrá la jornada", "cierre del día", "actualizá Plane con lo de hoy", o invoca /cierre-jornada. Acepta un día distinto como argumento (ej. "ayer" o "2026-08-26").
---

# Cierre de jornada

Convierte los commits del día en actualizaciones de Plane. **Escribe directo, sin pedir
confirmación** — al final se le muestra al usuario el resumen de lo que se hizo.

Las reglas generales de Plane (mapa de proyectos, miembros, estados, convención de
commits, gotchas) están en el `CLAUDE.md` global. Este skill las asume.

## 1. Juntar los commits

Rango por defecto: desde la medianoche de hoy. Si el usuario pasó un día (`ayer`,
`2026-08-26`), usar ese día completo con `--since` / `--until`.

```bash
git log --since=midnight --author="$(git config user.email)" --pretty=format:'%h%x09%s%x09%b%x1e'
```

Notas:
- Correr esto en el repo actual. Si el usuario nombra otro repo, `cd` primero.
- Si no hay commits en el rango: decirlo en una línea y terminar. No inventar actividad
  ni escribir nada en Plane.
- Si `git log` sale vacío pero hay commits de otros autores en el día, avisarlo — puede
  ser que `user.email` esté mal configurado.

## 2. Extraer las tareas citadas

En cada mensaje de commit (asunto + cuerpo) buscar identifiers de Plane con el patrón
`\b(PROYE|INDICADORC|HELPDESK|PROYECTOEJ|PROYECTOLI|MARKETING|CONECTOR)-(\d+)\b`.
Los prefijos válidos son los de la tabla de proyectos del `CLAUDE.md` global; si ahí hay
un proyecto nuevo, incluirlo también.

Agrupar los commits **por identifier**. Un commit que cita varias tareas cuenta para todas.

Marcar la tarea como **a cerrar** si alguno de sus commits contiene, sin distinguir
mayúsculas, `cierra`, `closes`, `close`, `fixes` o `fix`.

Los commits que no citan ninguna tarea **no se descartan en silencio**: van al resumen
final bajo "sin tarea asociada", para que el usuario los vea.

## 3. Actualizar Plane

Para cada identifier agrupado:

1. `workitem retrieve_by_identifier` con el identifier (ej. `PROYE-12`) → obtener
   `work item id`, `project_id` y estado actual.
   - Si devuelve 404 / no existe: no crear nada. Anotarlo como error en el resumen y seguir
     con las demás.
2. `workitem_comment create` con el detalle del día. Formato del comentario:

   ```
   Cierre de jornada — <fecha YYYY-MM-DD>
   - <hash corto> <asunto del commit>
   - <hash corto> <asunto del commit>
   ```

3. `state list` con ese `project_id` → resolver el `state_id` por nombre, y
   `workitem update` para mover la tarea:
   - marcada a cerrar → **`Done`**
   - si no → **`In Progress`**, pero **solo si hoy está en `Backlog` o `Todo`**.
   - Si ya está en `Done` o `Cancelled`: **no tocar el estado**, solo dejar el comentario,
     y anotarlo en el resumen. Nunca reabrir una tarea cerrada automáticamente.

Nunca ejecutar `delete` ni `archive`. Si algo no encaja, se comenta y se informa.

## 4. Resumen final

Mostrar una tabla compacta y nada más:

| Tarea | Commits | Estado |
|---|---|---|
| PROYE-12 | 3 | Backlog → Done |
| HELPDESK-4 | 1 | In Progress (sin cambio) |

Debajo, si corresponde:
- **Sin tarea asociada**: los commits que no citaban ningún identifier, para que el usuario
  decida si les falta una tarea.
- **Errores**: identifiers que no existen en Plane o llamadas que fallaron.

Si hubo escrituras y la máquina tiene Engram disponible (tools `mem_*`), guardar el cierre
con `mem_save` (qué tareas se movieron y por qué). Si no las tiene, omitir este paso.
