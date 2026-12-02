<!-- galivelop-workflow v0.10.0 -->
# Bitácora (traspaso)

> Léela entera al empezar cualquier sesión. Lo que no está subido no existe: commit + push en cada punto estable,
> con esta bitácora actualizada en el mismo commit. El flujo nunca la sobrescribe una vez creada.

## Estado actual

| Campo | Valor |
|---|---|
| **Rama** | `local-feat/gvwatch-h1` |
| **Fase / tarea** | gvwatch-H1 hecha (esqueleto del paquete, commit «feat: esqueleto del paquete gvwatch (gvwatch-H1)»); flujo Galivelop-workflow 0.10.0 aplicado (commit «chore: flujo Galivelop-workflow v0.10.0») |
| **Último punto estable** | 94e90c5, flujo Galivelop-workflow v0.10.0 sobre el esqueleto de H1; check en verde en local |
| **Siguiente paso** | gvwatch-H2 según `docs/ddd.md` §7: lectura en `gvwatch/read.py` (`read_log`, `WatchLog`, `BrokenLine`) |
| **Check** | `python3 -m unittest discover -s tests -t .`: verde en local |

## Para la próxima publicación

_(lo que va a `main` a continuación, y a qué espera)_

## Hecho (5 últimas)

1. _(fecha — qué se cerró, en dos líneas como mucho: el detalle está en el commit; la más antigua sale cuando hay más
   de 5, el historial está en git)_

## Pendiente

Lo pendiente está en el archivo de `pendingFile` (`.claude/gw.json`; por defecto `docs/records/pending.md`): decisiones de la persona que bloquean algo, problemas conocidos, ideas sin planificar. Se añade y se quita allí; `handoff.py move-pending` rehace esta línea y `handoff.py add-pending "texto"` añade sin leer el archivo.

## Comprobar el estado

- Últimos commits: `git fetch origin <rama> && git log --oneline -5 origin/<rama>`.
- El check: `python3 -m unittest discover -s tests -t .`.
- Flujo bien montado: `python3 .claude/gw/scripts/doctor.py`.
- Estado de la bitácora tal como lo recibe una sesión nueva: `python3 .claude/gw/scripts/recover.py --state`.
