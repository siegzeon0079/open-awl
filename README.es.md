[English](README.md) | Español

# open-awl

> **Desarrollo inicial (0.x):** Este proyecto está en una fase inicial de desarrollo; las funciones y las interfaces pueden cambiar.

[![CI](https://github.com/siegzeon0079/open-awl/actions/workflows/ci.yml/badge.svg)](https://github.com/siegzeon0079/open-awl/actions/workflows/ci.yml)
[![Pages](https://github.com/siegzeon0079/open-awl/actions/workflows/pages.yml/badge.svg)](https://github.com/siegzeon0079/open-awl/actions/workflows/pages.yml)
[![Licencia: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python >=3.11](https://img.shields.io/badge/Python-%3E%3D3.11-blue.svg)](pyproject.toml)
[![Dependencias: Cero](https://img.shields.io/badge/Dependencies-Zero-brightgreen.svg)](pyproject.toml)
[![Aplicación Web](https://img.shields.io/badge/Live_Web_App-GitHub_Pages-2ea44f.svg)](https://siegzeon0079.github.io/open-awl/)

Herramienta *clean-room* en Python 3.11+ sin dependencias externas en tiempo de ejecución para inspeccionar y rescatar proyectos offline de STEP 7 Clásico (`.s7p`) hacia archivos `.awl` (STL/AWL) importables en TIA Portal, fuentes `.scl` originales, tablas CSV/XML e informes HTML interactivos bilingües.

**Inspector en el Navegador (100% en cliente, Pyodide WASM):** https://siegzeon0079.github.io/open-awl/

> **Aviso de No Afiliación:** `open-awl` es un proyecto independiente de código abierto (*clean-room*) y no está afiliado ni respaldado por Siemens AG, OMRON Corporation ni PLCopen. Siemens, SIMATIC, STEP 7, TIA Portal, OMRON, Sysmac Studio y PLCopen son marcas comerciales de sus respectivos propietarios.

![Inspector web de open-awl en el navegador (Pyodide WASM)](docs/assets/isa101_web_ui.png)
*Inspector web cliente en Pyodide WASM (`open-awl ui` / GitHub Pages) ejecutando demos sintéticos clean-room de STEP 7.*

![Informe HTML ISA-101 bilingüe de open-awl](docs/assets/isa101_dossier.png)
*Informe HTML ISA-101 autocontenido con búsqueda global, pestaña principal S7-GRAPH SFC, Explorador de Bloques, Tabla de Símbolos (`SYMLIST`), Referencias Cruzadas y Diagnóstico estático.*

![Visor SFC S7-GRAPH clean-room de open-awl](docs/assets/isa101_s7graph_sfc.png)
*Diagrama SFC S7-GRAPH reconstruido de forma clean-room desde la topología, nombres y tablas de salto `JL` de `SUBBLK.DBF`.*

## Entradas y Salidas Soportadas

- **Entradas:**
  - Directorios `.s7p` extraídos
  - Archivos `.zip` que contengan un proyecto `.s7p`
- **Salidas:**
  - `awl/*.awl` — archivos de fuente externa importables en TIA Portal (`ORGANIZATION_BLOCK`, `FUNCTION`, `FUNCTION_BLOCK`, `DATA_BLOCK`) con sustitución simbólica de operandos
  - `sources/*` — archivos fuente `.SCL` / `.AWL` copiados textualmente desde `s7asrcom/`
  - `symbols.csv` — tabla de símbolos IEC normalizada exportada desde `SYMLIST.DBF`
  - `tags_tia.xml` — tabla de variables SimaticML importable en TIA Portal
  - `plcopen.xml` — exportación PLCopen TC6 XML (`tc6_0201`) con cuerpos ST IEC 61131-3 y `<globalVars>` (vía `--plcopen` o botón de Pages)
  - `variables.csv` y `st/*.st` — CSV de variables UTF-8 compatible con Sysmac Studio y archivos ST IEC 61131-3 (vía `--sysmac-dir`)
  - `graph/*.svg`, `graph/*.md`, `graph/graph_all.svg` — diagramas SFC S7-GRAPH individuales y hoja combinada *clean-room*
  - `dossier.html` — informe HTML ISA-101 bilingüe (`EN / ES`) autocontenido (al usar `--html` u `open-awl dossier`)
  - `migration_report.json` y `README_EXPORT.md` — resumen de cobertura de decodificación por bloque y bloques marcados

## Características

- **Cero dependencias en tiempo de ejecución** — utiliza únicamente la biblioteca estándar de Python 3.11+.
- **Lector dBase IV y Memo (`open_awl.dbf`)** — analizador puro en Python para `.DBF` y bloques memo `.DBT` de 512 bytes con decodificación CP1252/Latin-1 y omisión automática de registros eliminados (`*`).
- **Tabla de Símbolos (`open_awl.symbols`)** — convierte `SYMLIST.DBF` a direcciones IEC canónicas (`I 0.0`, `Q 0.0`, `M 0.0`, `T 0`, `C 0`, `FC 1`, `FB 1`, `DB 1`, etc.) con exportación a CSV.
- **Desensamblador MC7 *clean-room* (`open_awl.mc7`)** — decodifica lógica de bits, temporizadores/contadores, carga/transferencia, variables locales/parámetros, aritmética/comparaciones enteras y reales, control de flujo y llamadas, con respaldo seguro `// UNKNOWN_MC7: <hex>` y métricas de cobertura.
- **Cargador de proyectos (`open_awl.project`)** — detecta `SYMLIST.DBF`, `SUBBLK.DBF`/`.DBT` bajo `ombstx/offline/` y fuentes `.SCL`/`.AWL` bajo `s7asrcom/`, recorta el bytecode a `MC5LEN` y marca bloques `S7-GRAPH` para su reconstrucción SFC *clean-room*.
- **Reconstructor SFC S7-GRAPH *clean-room* (`open_awl.graph`)** — reconstruye diagramas Sequential Function Chart (pasos, transiciones, bifurcaciones, bucles, nombres/comentarios y condiciones `JL` + acciones de paso decodificadas) con resúmenes limpios sin *boilerplate* `DIX`, hoja combinada `graph/graph_all.svg` y clasificación `RUNTIME` para bloques de biblioteca Siemens (`FC 72` / `FC 73` `SFMULTI`).
- **Referencias Cruzadas Unificadas (`open_awl.xref`)** — correlaciona lecturas/escrituras de etiquetas entre `.awl`, `.scl` originales y S7-GRAPH en una tabla unificada (Markdown o JSON).
- **Diff Semántico y Analizador Estático PLC (`open_awl.diff`, `open_awl.linter`)** — calcula diferencias semánticas entre dos proyectos y ejecuta seis reglas de análisis estático (`OA001`–`OA006`) con exportación a Markdown, JSON y SARIF 2.1.0.
- **Decodificador de Valores Iniciales/Actuales de DB STEP 7 (`open_awl.db_decoder`)** — decodifica de forma recursiva diseños DB big-endian con alineación par por sección, `STRUCT`/`ARRAY` anidados, tipos escalares (`BOOL`, `BYTE`, `CHAR`, `WORD`, `INT`, `DWORD`, `DINT`, `REAL`, `TIME`, `S5TIME`, `DATE`, `TOD`, `DT`, `STRING[n]`) y respaldo a la interfaz del FB padre para DB de instancia.
- **Exportación de Fuentes SCL Originales (`open_awl.st_export`, `open_awl.plcopen`)** — incluye fuentes `s7asrcom/*.scl` originales en el ST Sysmac combinado, copias SCL individuales del paquete, `sysmac_program.st` del informe HTML y cuerpos POU de PLCopen TC6 XML con cabeceras limpias y nombres POU saneados.
- **Exportación ST IEC 61131-3, Sysmac y PLCopen TC6 XML (`open_awl.st_export`, `open_awl.plcopen`)** — traduce redes gráficas a Structured Text IEC 61131-3 (`render_network_st`, `render_block_st`, respaldo honesto STL comentado para redes no gráficas), exporta paquetes Sysmac Studio con CSV de variables + `.st` (`--sysmac-dir`), y genera PLCopen TC6 XML válido (`tc6_0201`) vía `--plcopen` y el botón `plcopen.xml` en Pages.
- **Informe HTML Bilingüe e Inspectores Web (`open_awl.html_dossier`, `open_awl.web_ui`)** — genera informes HTML ISA-101 `EN / ES` independientes con modos de diseño **`Clásico | Compacto`** (Explorador de Bloques o barra lateral compacta de `220px` con `.kpi-grid` y tarjetas apiladas de ancho completo), visualización intercambiable por bloque **`LAD | FBD | ST | AWL`**, selector global adaptable **`Por defecto | Todo LAD | Todo FBD | Todo ST | Todo AWL`**, pestañas dedicadas **`Sysmac Migration`** (subpestañas de ST, CSV de variables y lista de migración) y **`PLCopen XML`**, tablas DB decodificadas con encabezados **`Dirección | Nombre | Tipo | Inicial | Actual`** (resaltando diferencias entre actual e inicial) y exportación opcional `db_values.csv`, y renderizado SVG LAD/FBD adaptado a modo oscuro con rieles de bobina rectos en ramas `Or` (`open_awl.logic_ast`, `open_awl.logic_svg` con soporte para lógica de bits, temporizadores con pines opcionales `R`/`Q`, `CounterBox`, `EdgeContact`, `CompareBox`, y bloques `MoveBox`, `MathBox` y `ConvertBox` incondicionales/con `EN`/`ENO`, exportación nativa ST IEC y PLCopen TC6 XML, y respaldo honesto `Solo STL` para redes con punteros/saltos). Ofrece un inspector local sin dependencias (`open-awl ui`) y alimenta el inspector 100% cliente en GitHub Pages (Pyodide WASM) con Diff Semántico de 2 archivos y descargas de `dossier.html` / `graph_all.svg` / `lint.sarif` / `plcopen.xml` / `sysmac_migration.zip` / `export.zip` (incluido el botón de la barra Pages `#dl-sysmac-zip`). El aviso bilingüe unificado de Siemens/OMRON/PLCopen se comparte entre Pages y los informes independientes, mientras que el pie interno del informe se omite cuando se muestra dentro del iframe de Pages.

## Instalación

```bash
pip install -e ".[dev]"
```

## Uso por Línea de Comandos (CLI)

```bash
# Inspeccionar un directorio .s7p o archivo .zip
open-awl inspect ruta/al/proyecto.zip

# Exportar un proyecto a .awl, .scl, symbols.csv, tags_tia.xml e informe (--html, --sysmac-dir, --plcopen opcionales)
open-awl export ruta/al/proyecto.zip -o out/proyecto --html --sysmac-dir out/sysmac --plcopen out/plcopen.xml

# Generar un informe HTML ISA-101 bilingüe EN/ES independiente
open-awl dossier ruta/al/proyecto.zip -o out/informe.html --lang es

# Generar referencias cruzadas unificadas AWL+SCL (Markdown o JSON)
open-awl xref ruta/al/proyecto.zip --format md -o out/xref.md

# Abrir el inspector local en el navegador (sin dependencias externas)
open-awl ui --port 8765

# Calcular un diff semántico entre dos proyectos (Markdown o JSON)
open-awl diff proyecto_v1.zip proyecto_v2.zip --format md -o out/diff.md

# Ejecutar el analizador estático PLC (Markdown, JSON o SARIF 2.1.0)
open-awl lint ruta/al/proyecto.zip --format sarif -o out/lint.sarif --fail-on-error

# Reconstruir un diagrama S7-GRAPH SFC (Markdown+Mermaid, JSON o SVG)
open-awl graph ruta/al/proyecto.zip --block FB1 --format svg -o out/fb1.svg

# Convertir por lotes una carpeta con archivos .zip y directorios .s7p
open-awl batch ruta/a/proyectos -o out/lote
```

## Analizador Estático PLC

`open-awl lint` ejecuta seis reglas *clean-room* sobre bloques de usuario no marcados y fuentes `.scl`, con exportación opcional a SARIF 2.1.0:

| Regla | Nombre | Severidad | Descripción |
| --- | --- | --- | --- |
| `OA001` | `DuplicateCoilWrite` | `ERROR` | Mismo bit o símbolo escrito por múltiples bobinas `=`. |
| `OA002` | `SetResetImbalance` | `WARNING` | Bit escrito con `S` (Set) sin `R` (Reset) correspondiente, o viceversa. |
| `OA003` | `DuplicateFbInstanceDb` | `WARNING` | Mismo DB de instancia (`DBn`) reutilizado en múltiples llamadas `CALL FBx, DBy`. |
| `OA004` | `UnresolvedMc7Opcode` | `INFO` | Instrucción MC7 no decodificada en un bloque de usuario no marcado. |
| `OA005` | `SclCaseMissingElse` | `WARNING` | Sentencia `CASE ... OF` en `.scl` sin rama `ELSE`. |
| `OA006` | `SclUnboundedLoop` | `WARNING` | Bucle `WHILE TRUE` o `REPEAT ... UNTIL FALSE` en `.scl` sin `EXIT` ni `RETURN`. |

## Limitaciones Actuales

- **Bloques S7-GRAPH:** Los bloques secuenciales `S7-GRAPH` (`BLKLANG` en `{6, 7, 70}`) se reconstruyen en diagramas SFC *clean-room* (pasos, transiciones, bifurcaciones, bucles, nombres/comentarios y condiciones de transición `JL` + acciones de paso decodificadas); únicamente los bloques de runtime de Siemens como `FC 72` se excluyen de las métricas de cobertura MC7 de código de usuario.
- **Cobertura MC7:** `v0.5.1` decodifica `L`/`T DIB`/`DIW`/`DID` de DB de instancia, `LAR1 P#`, `L T#<ms>ms` y comparaciones `DINT` de 32 bits; los opcodes MC7 poco comunes o no mapeados se emiten de forma segura como comentarios `// UNKNOWN_MC7: <hex>` para que el desensamblado nunca falle.
- **Bloques de datos (`DB`):** Las interfaces se decodifican de forma recursiva para informar valores iniciales/actuales en informes bilingües y CSV; el AWL emitido sigue siendo una plantilla estructural `DATA_BLOCK`, no una reconstrucción completa de UDT.

## Avisos y descargos de responsabilidad

### Aviso de ingeniería, seguridad y garantía

`open-awl` es una herramienta de solo lectura y sin conexión para inspección, documentación, análisis estático y asistencia para migraciones, proporcionada **«tal cual» y sin garantía de ningún tipo** bajo la [Licencia MIT](LICENSE). **No está certificada para seguridad**; toda la lógica PLC, las asignaciones de etiquetas y los parámetros de hardware deben verificarse con el software oficial de ingeniería del proveedor antes de poner en servicio maquinaria industrial.

## Ejecutar Pruebas

- Pruebas paralelas de corpus local: `python scripts/test_samples.py` (con `-j`/`--workers`; `Samples/` es solo local y está en `.gitignore`).

```bash
pytest
```

Suite actual: 90 pruebas aprobadas.

## Documentación y Contribuciones

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — arquitectura del pipeline, `.DBF`/`.DBT`, `SUBBLKTYP`, familias de opcodes MC7 y reconstrucción SFC S7-GRAPH.
- [docs/S7P_FORMAT.md](docs/S7P_FORMAT.md) — referencia *clean-room* de dBase IV `.DBF`/`.DBT`, `SYMLIST.DBF`, `SUBBLK.DBF`, `s7asrcom/`, `S7-GRAPH` y `limits.py`.
- [docs/AWL_PROGRAMMING_GUIDE.md](docs/AWL_PROGRAMMING_GUIDE.md) — familias de opcodes MC7, emisión `OB`/`FC`/`FB`/`DB`, `tags_tia.xml`, `xref`, lint `OA001`–`OA006` y mapeo de vistas.
- [CONTRIBUTING.md](CONTRIBUTING.md) — configuración local, verificación y reglas *clean-room* / privacidad.
- [SECURITY.md](SECURITY.md) — modelo de seguridad offline y reporte privado de vulnerabilidades.

## Ecosistema Hermano

| Repositorio | Plataforma Destino | Formatos |
| :--- | :--- | :--- |
| **[open-smc2](https://github.com/siegzeon0079/open-smc2)** | Omron Sysmac Studio | `.smc2` |
| **[open-awl](https://github.com/siegzeon0079/open-awl)** | **Siemens STEP 7 (Classic)** | **`.s7p`, `.zip`** |
| **[open-zap](https://github.com/siegzeon0079/open-zap)** | Siemens TIA Portal | `.zap*`, `.ap*` |
| **[open-ab](https://github.com/siegzeon0079/open-ab)** | Rockwell / Allen-Bradley (Studio 5000, RSLogix 500, CCW, PanelView, PowerFlex) | `.ACD`, `.L5X`, `.L5K`, `.RSS`, `.ccwarc`, `.apa`, `.csf`, `.iuux` |
| **[open-loguito](https://github.com/siegzeon0079/open-loguito)** | Siemens LOGO!Soft Comfort | `.lsc`, `.lld`, `.lma`, `.lnp`, `.mnp`, `.zip` |

## Registro de Cambios

Consulta [CHANGELOG.md](CHANGELOG.md).

## Licencia

MIT — consulta [LICENSE](LICENSE).
