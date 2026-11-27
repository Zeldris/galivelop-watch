# DDD — galivelop-watch (`gvwatch`)

**Borrador 1 · 2026-11-27.** Las once preguntas del borrador (q1–q11) se decidieron el 2026-11-27, todas con la
opción recomendada; ver «Decisiones». Las referencias «(qN)» del texto remiten a esa tabla.

## 1. Propósito y criterios de éxito

`gvwatch` informa de los registros de vigilancia que `gvc` escribe en esta máquina: duración, temperaturas, memoria,
swap, pausas de enfriamiento y cortes, por modelo y por carpeta. Usa solo la biblioteca estándar de Python (3.10 o
posterior, q10) y solo lee. Ningún otro repo depende de él.

La fuente del formato y de los umbrales es `gdev/inference/watch.py` de `galivelop-developer`. `gvwatch` no la
importa: el formato está descrito en §4 y `gvwatch` lo lee por su cuenta.

**Criterios de éxito**
1. Lee los 26 registros reales de esta máquina sin fallar, incluido uno cuyo último bloque quedó sin cerrar.
2. Una línea rota no impide leer las demás, y el informe dice en qué archivo y en qué línea está.
3. Responde por modelo y por carpeta: cuánto duró, cuál fue el pico de temperatura, de potencia y de swap, la memoria
   disponible mínima, cuánto se esperó enfriando y qué cortes hubo.
4. Un script sabe si hubo un corte mirando solo el código de salida.
5. El caso de prueba de §5 da exactamente el JSON esperado.

## 2. Lenguaje

| Término | Significado |
|---|---|
| `Registro` (`WatchLog`) | Archivo JSONL escrito por un monitor de `gvc`: `<AAAAMMDDTHHMMSSZ>-<pid>.jsonl`. Un mismo proceso puede dejar varios (el pid 43095 dejó cuatro). |
| `Carpeta` | La carpeta que contiene los registros (q1). |
| `Evento` (`Event`) | Una línea del registro: un objeto JSON con `event` y `ts`. |
| `ts` | Hora UTC en ISO 8601, con `Z` y resolución de un segundo. |
| `Bloque` (`Block`) | Lo que va de un `start` a su `end`: una carga o una petición a un modelo. |
| `Muestra` (`Sample`) | Lectura de toda la máquina al entrar en un bloque y después cada 5 s: temperaturas, potencia, memoria y swap. |
| `Pausa` (`Cooldown`) | Espera de enfriamiento antes de un bloque. No forma parte de la duración del bloque. |
| `Corte` (`Cut`) | La vigilancia detuvo la corrida. Después, ese monitor ya no admite bloques. |
| `Causa` | Clase de un corte: `memory`, `swap`, `k10temp`, `amdgpu` u `other`. |
| `Bloque abierto` | Un `start` sin su `end`. El proceso seguía vivo o murió antes de escribirlo; el registro no dice cuál de las dos. |
| `Línea rota` | Línea que no se puede convertir en un evento válido (§4, «Lectura»). |
| `Evento desconocido` | Objeto bien formado cuyo `event` no está en la tabla de §4. No es una línea rota. |
| `Huérfano` | Muestra sin ningún bloque abierto, o `end` sin su `start`. |
| `Resumen` (`Summary`) | Los agregados de un modelo o de una carpeta (§4, «Agregados»). |
| `Incidencia` (`Issue`) | Algo que el informe señala sin que detenga la lectura (§4, «Salida `--json`»). |

## 3. Contextos

| Contexto | Qué hace | Dependencias |
|---|---|---|
| **Lectura** | Convierte las líneas de un archivo en eventos y apunta las rotas y las desconocidas | ninguna |
| **Resumen** (núcleo puro) | Agrupa los eventos en bloques y calcula los agregados por modelo y por carpeta | Lectura (solo sus tipos) |
| **Consola** | Argumentos, búsqueda de archivos, tabla, `--json` y código de salida | Lectura, Resumen |

Se sugiere un módulo por contexto: `gvwatch/read.py`, `gvwatch/summary.py` y `gvwatch/cli.py`, además de
`gvwatch/__main__.py` para `python -m gvwatch`.

`gvc` es **upstream** y `gvwatch` se conforma con su formato (*conformist*). No le pide cambios.

```
  gvc (watch.py) ──escribe──▶ watch/*.jsonl ──lee──▶ Lectura ─▶ Resumen ─▶ Consola
```

## 4. Modelo

- **Raíz:** `Report`, con un resumen por modelo, uno por carpeta y las incidencias.
- **Entidades:** `WatchLog` (ruta, eventos, líneas rotas) y `Block` (motor, modelo, inicio, fin o última muestra, estado).
- **Objetos valor:** los eventos, `BrokenLine` (número de línea y motivo), `Cut`, `Summary` e `Issue`.
- **Servicios:**
  - `read_log(path) -> WatchLog`
  - `blocks(log) -> list[Block]`
  - `summarize(logs) -> Report`
- **Eventos de dominio:** ninguno. `gvwatch` no tiene estado.

### Formato de entrada

Comprobado en `watch.py` y en los 26 registros de esta máquina (2671 líneas, 2026-11-27). Todos los eventos llevan
`event` y `ts`.

| `event` | Otros campos | Notas |
|---|---|---|
| `start` | `engine`, `model`, `boot_id`, `pid` | `boot_id` es texto o `null`. `gvwatch` no usa `boot_id` ni `pid` (q8). |
| `sample` | `temps`, `power_w`, `mem_available`, `swap_used` | No lleva modelo. `temps` es `{k10temp, amdgpu, nvme}` en °C; `power_w` en W; memoria y swap son enteros en bytes. Cualquier lectura puede ser `null`. |
| `cooldown` | `engine`, `model`, `seconds`, `temps_before`, `temps`, `capped`, `interrupted` | Va antes de su `start` y puede ser la primera línea. Si se interrumpe (Ctrl+C, SIGTERM), puede no haber `start`. |
| `cut` | `reason` | No lleva modelo. Un registro tiene como mucho uno, porque después el monitor no admite más bloques. |
| `cut_error` | `engine`, `model`, `error` | Falló la función de corte de un motor. Puede ir después del `end`. No aparece en los registros reales. |
| `error` | `error` | Falló el hilo de muestreo. No aparece en los registros reales. |
| `end` | `engine`, `model`, `tripped` | `tripped` es `true` si el corte alcanzó a ese bloque. |

- **Motores** que escribe el código: `ollama`, `llama_server`, `llama_bench` y `aider-<motor>`. En los registros
  reales hay `ollama` y `aider-ollama`.
- **Secuencias del código:**
  - normal: `[cooldown] start sample… end`;
  - corte durante el bloque: `… sample cut end(tripped)`;
  - corte en la primera muestra: `start sample cut end(tripped)`;
  - fallo al entrar en el bloque: `start [sample] end(tripped: false)`.
- **El `reason` de un corte es texto libre.** Sus formas en el código son:
  - `MemAvailable X GiB < Y GiB`;
  - `swap X GiB > Y GiB`;
  - `<k10temp|amdgpu> X C > 85 C, N s`.

  Los registros reales traen además `injected test cut`.
- **Bloques simultáneos:** un monitor los admite en el mismo archivo. En los registros reales nunca hay más de uno
  abierto ni muestras fuera de un bloque.
- **Lo que falta:** el registro no guarda la carpeta de trabajo de la corrida. Una línea puede faltar (si falla la
  escritura, `gvc` sigue) o quedar a medias (si el proceso muere).
- **Registros reales a 2026-11-27:**
  - un único `boot_id`;
  - ninguna lectura `null`;
  - todas las líneas son UTF-8 y terminan en salto de línea.

  `20261127T190736Z-285437.jsonl` termina con un bloque abierto (`start` en la línea 1242, a las 20:46:17Z, y 75
  muestras después); el proceso 285437 ya no existe.

### Umbrales de `gvc` (solo informativos: `gvwatch` no decide cortes)

| Constante | Valor | Efecto en `gvc` |
|---|---|---|
| `INTERVAL` | 5 s | Periodo de muestreo |
| `HOT_C`, `HOT_SECONDS` | 85 °C, 30 s | Corta si `k10temp` o `amdgpu` siguen por encima de 85 °C durante 30 s |
| `MIN_AVAILABLE` | 1 GiB | Corta con una sola muestra por debajo |
| `MAX_SWAP` | 2 GiB | Corta con una sola muestra por encima |
| `COOL_C`, `COOL_CAP`, `COOL_POLL` | 70 °C, 300 s, 5 s | Pausa mientras un sensor de corte lea 70 °C o más, como mucho 300 s, mirando cada 5 s |

`nvme` y la potencia solo se registran. 1 GiB = 1024³ bytes.

### Lectura

- Se lee el archivo en bytes y se separa por `\n`. Una línea vacía o solo con espacios se ignora.
- **Línea rota:**
  - no es UTF-8 válido, no es JSON (incluido un `RecursionError`) o no es un objeto;
  - no tiene `event` de texto;
  - su `ts` no es una fecha válida con la forma `AAAA-MM-DDTHH:MM:SSZ`;
  - es un evento conocido al que le falta uno de los campos que usa `gvwatch` o que lo trae de otro tipo.

  Esos campos son:

  | `event` | Campos y tipos |
  |---|---|
  | `start` | `engine` y `model`, texto |
  | `sample` | `temps`, objeto; `power_w`, número o `null`; `mem_available` y `swap_used`, entero ≥ 0 o `null` |
  | `cooldown` | `engine` y `model`, texto; `seconds`, número ≥ 0; `capped` e `interrupted`, booleanos |
  | `cut` | `reason`, texto |
  | `cut_error` | `engine` y `model`, texto |
  | `error` | `error`, texto |
  | `end` | `engine` y `model`, texto; `tripped`, booleano |

  Un número es un `int` o un `float` finito, nunca un booleano. Dentro de `temps`, cada sensor es un número o `null`;
  si falta, cuenta como `null`, y un sensor desconocido se ignora.
- **Campos de más:** se ignoran. `boot_id`, `pid`, `temps_before` y los `temps` de una pausa no se validan.

### Bloques

- **Emparejado:** un `end` cierra el bloque abierto más reciente con el mismo `engine` y `model`. Si no hay ninguno, es
  un huérfano: se apunta como incidencia y no cierra nada.
- **Muestras:** cada una cuenta una vez para cada modelo con un bloque abierto en ese momento, y una vez para la carpeta
  (q4). Una muestra sin bloque abierto solo cuenta para la carpeta y se apunta como huérfana.
- **Duración de un bloque cerrado:** `end.ts − start.ts` en segundos enteros. Si sale negativa (por un cambio de reloj),
  cuenta 0.
- **Duración de un bloque abierto:** desde su `start` hasta su última muestra, o 0 si no tiene ninguna. Se cuenta
  también en `open_blocks` (q5).
- **Duración de un modelo o de una carpeta:** la suma de las duraciones de sus bloques. Con bloques simultáneos, puede
  superar el tiempo de reloj (q4).
- **Pausas:** cuentan para el `model` de su línea, tengan o no un `start` detrás.
- **Modelos del informe:** todos los que aparecen en un `start`, `end`, `cooldown` o `cut_error` legible. Un modelo
  puede tener 0 bloques; por ejemplo, si solo tiene una pausa interrumpida.

### Cortes

- **Origen:** cada línea `cut` legible es un corte. Si un archivo tiene algún `end` con `tripped: true` y ninguna
  línea `cut` legible, cuenta un corte deducido: causa `other`, `reason` nulo, y `ts` y `line` los del primer de esos
  `end`. El corte deducido se apunta como incidencia.
- **Causa:** según cómo empieza `reason`:
  - `MemAvailable ` → `memory`;
  - `swap ` → `swap`;
  - `k10temp ` → `k10temp`;
  - `amdgpu ` → `amdgpu`;
  - cualquier otro → `other`, incluido `injected test cut` (q6).
- **Modelos de un corte:** los de los `end` con `tripped: true` de ese archivo. Si no hay ninguno legible, los de los
  bloques abiertos al leer el corte. El corte aparece en la lista de cada uno de esos modelos y una sola vez en su
  carpeta.

### Agregados

Los extremos de las muestras de un modelo o de una carpeta (q7). Una lectura `null` no entra en el cálculo; si no hay
ninguna lectura, el agregado es `null` (en JSON) o `-` (en la tabla).

### Entrada

- `gvwatch [RUTA…] [--json]`, también con `python -m gvwatch`.
- Una ruta puede ser:
  - una carpeta: se leen sus `*.jsonl`, sin entrar en subcarpetas;
  - un archivo: se lee con cualquier extensión, y su carpeta es la carpeta que lo contiene.
- Las rutas se guardan absolutas (`os.path.abspath`) y un mismo archivo se lee una sola vez.
- **Sin rutas** (q2), la carpeta es `watch/` dentro del estado de `gvc`, resuelto como lo hace `gvc`:
  1. `GVC_STATE_HOME`, si no está vacía;
  2. `XDG_STATE_HOME/galivelop-code`, si `XDG_STATE_HOME` es una ruta absoluta;
  3. `~/.local/state/galivelop-code`.

  Dentro del Flatpak de VS Code, `XDG_STATE_HOME` apunta a la carpeta de los registros reales. Fuera de él, la ruta por
  defecto no existe en esta máquina y la orden sale con código 2.

### Salida en tabla (por defecto)

- **Por stdout**, dos tablas: «Por modelo» y «Por carpeta». Después va la lista «Cortes», una línea por corte con hora,
  causa, modelos, archivo y línea.
- **Las tablas:**
  - las filas van ordenadas por modelo o por ruta, y las columnas, separadas por dos espacios y alineadas;
  - columnas por modelo: Modelo, Motores, Bloques, Abiertos, Muestras, Duración, k10temp, amdgpu, nvme, W, Mem mín,
    Swap máx, Pausas, En pausa y Cortes;
  - por carpeta, la primera columna es la ruta y la segunda, el número de registros, en lugar de Modelo y Motores.
- **Formato de los valores:**
  - duraciones en `H:MM:SS`;
  - temperaturas y vatios con un decimal;
  - memoria y swap en GiB con dos decimales;
  - `null` como `-`.
- **Por stderr**, cada incidencia en una línea: `aviso: <archivo>:<línea>: <detalle>`.
- Los textos van en español; los identificadores, en inglés (q11).

### Salida `--json` (`gvwatch.report/0`, q9)

`--json` escribe en stdout un solo documento, con `json.dumps(report, ensure_ascii=False, indent=2)`, un salto de línea
al final y las claves en el orden de estas tablas. Las incidencias van también en el documento, no por stderr. Los
números conservan el tipo con el que se leyeron. Los segundos de pausa se suman y se redondean a 3 decimales.

**Documento**

| Clave | Tipo | Contenido |
|---|---|---|
| `schema` | texto | Siempre `"gvwatch.report/0"` |
| `models` | lista de `Model` | Ordenada por `model` (punto de código) |
| `folders` | lista de `Folder` | Ordenada por `path` |
| `issues` | lista de `Issue` | Ordenada por `file` (`null` primero), `line` (`null` primero) y `kind` |

**Agregados comunes** (en `Model` y en `Folder`, en este orden y después de sus claves propias)

| Clave | Tipo | Contenido |
|---|---|---|
| `blocks` | entero | Bloques cerrados |
| `open_blocks` | entero | Bloques abiertos |
| `samples` | entero | Muestras contadas (§4, «Bloques») |
| `duration_s` | entero | Suma de duraciones, con los abiertos incluidos |
| `max_k10temp_c` | número o `null` | °C |
| `max_amdgpu_c` | número o `null` | °C |
| `max_nvme_c` | número o `null` | °C |
| `max_power_w` | número o `null` | W |
| `min_mem_available_bytes` | entero o `null` | Bytes |
| `max_swap_used_bytes` | entero o `null` | Bytes |
| `cooldowns` | entero | Pausas |
| `cooldown_s` | número | Segundos en pausa |
| `cooldowns_capped` | entero | Pausas que llegaron al tope |
| `cooldowns_interrupted` | entero | Pausas interrumpidas |
| `cuts` | lista de `Cut` | Ordenada por `ts`, `file` y `line` |

**`Model`:** `model` (texto) y `engines` (lista de textos ordenada), y después los agregados.

**`Folder`:** `path` (texto, absoluta), `files` (entero: registros leídos), `broken_lines` (entero), `unknown_events`
(entero) y `models` (lista de textos ordenada), y después los agregados.

**`Cut`**

| Clave | Tipo | Contenido |
|---|---|---|
| `cause` | texto | `memory`, `swap`, `k10temp`, `amdgpu` u `other` |
| `reason` | texto o `null` | El de la línea `cut`; `null` si el corte es deducido |
| `ts` | texto | Tal como viene en el registro |
| `file` | texto | Ruta absoluta del registro |
| `line` | entero | Línea del `cut`, o del `end` si el corte es deducido |
| `models` | lista de textos | Ordenada |

**`Issue`**

| Clave | Tipo | Contenido |
|---|---|---|
| `kind` | texto | Uno de la tabla siguiente |
| `file` | texto o `null` | Ruta absoluta |
| `line` | entero o `null` | Número de línea, empezando en 1 |
| `detail` | texto | Explicación en español. Los tests no lo comparan |

| `kind` | Cuándo | ¿Da código 2? |
|---|---|---|
| `broken_line` | Línea rota | no |
| `unknown_event` | Evento desconocido | no |
| `open_block` | Bloque abierto (línea de su `start`) | no |
| `orphan_sample` | Muestra sin bloque abierto | no |
| `orphan_end` | `end` sin su `start` | no |
| `inferred_cut` | Corte deducido de un `end` | no |
| `cut_error` | Línea `cut_error` | no |
| `sampler_error` | Línea `error` | no |
| `unreadable` | Ruta que no existe o no se puede leer | sí |
| `no_logs` | Carpeta sin ningún `*.jsonl` (`file` es la carpeta y `line`, `null`) | sí |

### Código de salida (q6)

| Código | Cuándo |
|---|---|
| 1 | Hay algún corte, aunque también haya errores |
| 2 | No hay cortes y hay un error de uso, alguna incidencia `unreadable` o `no_logs`, o ningún registro leído |
| 0 | En cualquier otro caso |

Las líneas rotas, los bloques abiertos y el resto de incidencias se informan sin cambiar el código. Ante un error de
uso, `argparse` sale con 2 y no escribe JSON. La carpeta real contiene cortes, así que leerla entera da 1.

## 5. Invariantes (cada una con su test)

1. **Solo lectura:** `gvwatch` no crea, cambia ni borra nada en las carpetas que lee.
   - Test: comparar nombres, bytes y `mtime` de una carpeta temporal antes y después de ejecutar la orden.
2. **Solo la biblioteca estándar**, sin red y sin importar `gdev`.
   - Test: revisar con `ast` que cada `import` es de `sys.stdlib_module_names` o de `gvwatch`, y ejecutar con `socket`
     bloqueado.
3. **Una línea rota no detiene la lectura** y queda apuntada con su número.
   - Test: una línea cortada, texto suelto, `[1]`, `{}`, bytes que no son UTF-8, un anidamiento que provoca
     `RecursionError`, `"seconds": true` y `"ts": "ayer"`. Las líneas buenas de alrededor se leen.
4. **Nada se pierde en silencio:** líneas = en blanco + eventos conocidos + eventos desconocidos + líneas rotas.
   - Test: comprobar la suma en un archivo mezclado.
5. **`null` no es cero:** una lectura nula no entra en máximos ni mínimos.
   - Test: un registro con todas las lecturas nulas da `null` y `-`; otro con algunas nulas da el extremo de las demás.
6. **Un bloque abierto se cuenta y se señala**, no se descarta.
   - Test: un registro que termina tras un `start` y dos muestras separadas 5 s da `open_blocks: 1`, `duration_s: 5` y
     una incidencia `open_block`.
7. **Ningún corte legible se pierde, y ninguno cuenta dos veces.**
   - Test: con `cut` y `end(tripped)`, solo con `cut`, solo con `end(tripped)` (corte deducido) y con un corte en la
     primera muestra. Cada caso da un solo corte.
8. **Una pausa no suma a la duración.**
   - Test: el mismo registro con y sin su línea `cooldown` da el mismo `duration_s`.
9. **Determinista:** los mismos archivos dan la misma salida byte a byte, en cualquier orden de argumentos.
   - Test: invertir los argumentos y variar `PYTHONHASHSEED`, con tabla y con `--json`.
10. **El código de salida sigue la tabla de §4.**
    - Test: un caso por fila, con y sin `--json`, incluido uno con corte y una ruta ilegible, que da 1.
11. **`--json` escribe en stdout un único documento JSON, y nada más.**
    - Test: `json.loads` de todo stdout con un registro que tiene líneas rotas; `schema` vale `"gvwatch.report/0"`.
12. **Ningún campo de la salida contiene `boot_id` ni `pid`** (q8). Los nombres y rutas de archivo sí aparecen, tal
    cual.
    - Test: valores centinela en `boot_id` y `pid`, en un archivo cuyo nombre no los contiene. No aparecen ni en la
      tabla ni en `--json`.

### Caso de prueba

Extracto de `20261127T183203Z-152156.jsonl`, líneas 87–90 y 108–111: un bloque real cortado por swap.
- Faltan las líneas 91–107 del bloque, así que los agregados son los del extracto, no los del bloque completo.
- `boot_id` y `pid` son falsos.
- El archivo de prueba se llama `20261127T183203Z-1000.jsonl`, porque el nombre real lleva el pid.
- Las demás líneas son idénticas a las originales.

```jsonl
{"event": "cooldown", "engine": "ollama", "model": "ministral-3:8b", "seconds": 5.011, "temps_before": {"k10temp": 72.5, "amdgpu": 65.0, "nvme": 59.85}, "temps": {"k10temp": 65.125, "amdgpu": 62.0, "nvme": 59.85}, "capped": false, "interrupted": false, "ts": "2026-11-27T18:38:40Z"}
{"event": "start", "engine": "ollama", "model": "ministral-3:8b", "boot_id": "00000000-0000-4000-8000-000000000000", "pid": 1000, "ts": "2026-11-27T18:38:40Z"}
{"temps": {"k10temp": 65.125, "amdgpu": 61.0, "nvme": 56.85}, "power_w": 2.778, "mem_available": 2048876544, "swap_used": 1239613440, "event": "sample", "ts": "2026-11-27T18:38:40Z"}
{"temps": {"k10temp": 71.875, "amdgpu": 74.0, "nvme": 58.85}, "power_w": 10.342, "mem_available": 1635176448, "swap_used": 1360494592, "event": "sample", "ts": "2026-11-27T18:38:45Z"}
{"temps": {"k10temp": 73.625, "amdgpu": 71.0, "nvme": 60.85}, "power_w": 9.951, "mem_available": 1083854848, "swap_used": 1991528448, "event": "sample", "ts": "2026-11-27T18:40:16Z"}
{"temps": {"k10temp": 73.125, "amdgpu": 73.0, "nvme": 58.85}, "power_w": 10.008, "mem_available": 1244561408, "swap_used": 2395467776, "event": "sample", "ts": "2026-11-27T18:40:21Z"}
{"event": "cut", "reason": "swap 2.23 GiB > 2.00 GiB", "ts": "2026-11-27T18:40:21Z"}
{"event": "end", "engine": "ollama", "model": "ministral-3:8b", "tripped": true, "ts": "2026-11-27T18:40:21Z"}
```

**Salida esperada** de `gvwatch --json <C>/20261127T183203Z-1000.jsonl`, con código de salida 1. `<C>` es la carpeta
absoluta del archivo; el test la sustituye.

```json
{
  "schema": "gvwatch.report/0",
  "models": [
    {
      "model": "ministral-3:8b",
      "engines": [
        "ollama"
      ],
      "blocks": 1,
      "open_blocks": 0,
      "samples": 4,
      "duration_s": 101,
      "max_k10temp_c": 73.625,
      "max_amdgpu_c": 74.0,
      "max_nvme_c": 60.85,
      "max_power_w": 10.342,
      "min_mem_available_bytes": 1083854848,
      "max_swap_used_bytes": 2395467776,
      "cooldowns": 1,
      "cooldown_s": 5.011,
      "cooldowns_capped": 0,
      "cooldowns_interrupted": 0,
      "cuts": [
        {
          "cause": "swap",
          "reason": "swap 2.23 GiB > 2.00 GiB",
          "ts": "2026-11-27T18:40:21Z",
          "file": "<C>/20261127T183203Z-1000.jsonl",
          "line": 7,
          "models": [
            "ministral-3:8b"
          ]
        }
      ]
    }
  ],
  "folders": [
    {
      "path": "<C>",
      "files": 1,
      "broken_lines": 0,
      "unknown_events": 0,
      "models": [
        "ministral-3:8b"
      ],
      "blocks": 1,
      "open_blocks": 0,
      "samples": 4,
      "duration_s": 101,
      "max_k10temp_c": 73.625,
      "max_amdgpu_c": 74.0,
      "max_nvme_c": 60.85,
      "max_power_w": 10.342,
      "min_mem_available_bytes": 1083854848,
      "max_swap_used_bytes": 2395467776,
      "cooldowns": 1,
      "cooldown_s": 5.011,
      "cooldowns_capped": 0,
      "cooldowns_interrupted": 0,
      "cuts": [
        {
          "cause": "swap",
          "reason": "swap 2.23 GiB > 2.00 GiB",
          "ts": "2026-11-27T18:40:21Z",
          "file": "<C>/20261127T183203Z-1000.jsonl",
          "line": 7,
          "models": [
            "ministral-3:8b"
          ]
        }
      ]
    }
  ],
  "issues": []
}
```

**Variante rota** (sintética): se añade al final, sin salto de línea, `{"temps": {"k10temp": 73.0, "amd`. La salida
solo cambia en dos sitios: `broken_lines` vale 1 e `issues` tiene un elemento con `kind` `"broken_line"`, `file` el
archivo y `line` 9. El código de salida sigue siendo 1.

**Carpeta real** (referencia para H3, copia del 2026-11-27; crecerá):

| Dato | Valor |
|---|---|
| Registros y líneas | 26 y 2671; 0 líneas rotas |
| Bloques | 113 cerrados y 1 abierto (`qwen3.5:9b`) |
| Muestras | 2376 |
| Cortes | 9: 6 `other` (`injected test cut`, `qwen2.5:1.5b-instruct`), 2 `k10temp` (`granite4.2:8b`) y 1 `swap` (`ministral-3:8b`) |
| Modelos | `granite4.2:8b`, `mellum2.1:12b-mxfp4`, `ministral-3:8b`, `qwen2.5:1.5b-instruct` (motores `aider-ollama` y `ollama`) y `qwen3.5:9b` |
| Código de salida | 1 |

## 6. Alcance

**Dentro**
- Leer los siete eventos de §4 y tolerar líneas rotas y eventos desconocidos.
- Resumir por modelo y por carpeta.
- Orden `gvwatch [RUTA…] [--json]` y `python -m gvwatch`, con la entrada por defecto de §4.
- Pruebas con `unittest` (`python -m unittest`), sin dependencias (q10).

**Fuera**
- Cambiar `gvc`, `gdev` o el formato del registro.
- Vigilar la máquina, cortar corridas o recalcular si un corte debía ocurrir.
- Saber si el proceso de un bloque abierto sigue vivo.
- Seguir un registro en vivo, gráficas, HTML o base de datos.
- Medias y percentiles (q7).
- Catálogo de idiomas (q11).
- Borrar, rotar o reparar registros.
- Filtros por fecha o por modelo.
- Publicar el paquete.

## 7. Hitos

| Hito | Contenido | Invariantes | Terminado cuando |
|---|---|---|---|
| gvwatch-H1 | Leer un registro: eventos tipados, líneas rotas y eventos desconocidos (`read_log`) | 1–4 | Lee el caso de prueba y su variante rota con los números de línea correctos |
| gvwatch-H2 | Bloques, cortes y resumen por modelo y por carpeta (`blocks`, `summarize`) | 5–9 | `summarize` da los valores de la salida esperada de §5 |
| gvwatch-H3 | Orden `gvwatch` con tabla, `--json` y código de salida | 10–12, y 1, 2 y 9 sobre la orden | El caso de prueba da exactamente la salida esperada, y la carpeta real da los datos de su tabla y el código 1 |

Orden: **H1 → H2 → H3**.

## 8. Preguntas abiertas

Ninguna. Las once del borrador se decidieron el 2026-11-27 y están en «Decisiones». Las nuevas preguntas se numeran
desde la 12.

## Decisiones

| Id | Decisión | Estado |
|---|---|---|
| d1 | El paquete y la orden son `gvwatch` | dada en el encargo |
| d2 | Solo la biblioteca estándar de Python | dada en el encargo |
| d3 | Ningún otro repo depende de `gvwatch` | dada en el encargo |
| q1 | «Por carpeta» es la carpeta que contiene los registros. Descartadas: la carpeta de trabajo (exige cambiar `gvc`) y una fila por archivo | aceptada (2026-11-27) |
| q2 | Sin rutas, se lee `watch/` en el estado de `gvc`, resuelto como él. Una carpeta se lee sin recursión. Descartada: ruta obligatoria | aceptada (2026-11-27) |
| q3 | «Por modelo» agrupa por `model`, con los motores en una columna. Descartada: por `engine` y `model` | aceptada (2026-11-27) |
| q4 | Una muestra cuenta para cada modelo abierto, una vez por modelo, y una vez para la carpeta. La duración es la suma de las de los bloques. Descartadas: solo el más reciente; «compartida» | aceptada (2026-11-27) |
| q5 | Un bloque abierto dura hasta su última muestra y se cuenta aparte como abierto. Descartadas: no suma; hasta ahora | aceptada (2026-11-27) |
| q6 | Salida 0 sin cortes, 1 con corte (aunque haya errores) y 2 con error y sin corte. Los cortes de prueba cuentan. Las líneas rotas, los bloques abiertos, `error` y `cut_error` no cambian el código | aceptada (2026-11-27) |
| q7 | Solo extremos: máximos de temperatura, potencia y swap, y mínimo de memoria disponible. Descartados: medias y percentiles | aceptada (2026-11-27) |
| q8 | Sin `boot_id` ni `pid` en los datos, con el nombre y la ruta reales de cada archivo. Descartadas: ocultar también el nombre; mostrarlo todo | aceptada (2026-11-27) |
| q9 | `--json` sigue `gvwatch.report/0`, con las claves fijadas en §4 | aceptada (2026-11-27) |
| q10 | Python 3.10 o posterior, con `unittest`. Descartado: exigir 3.14 | aceptada (2026-11-27) |
| q11 | Textos en español; identificadores y claves JSON en inglés. Descartado: catálogo es/en | aceptada (2026-11-27) |
