# ASOP Overlay — Legal y cumplimiento

> Esta página es una traducción proporcionada para tu comodidad. En caso de discrepancia, la versión en inglés prevalece.

Esta página reúne en un solo lugar todos los avisos legales, de licencias y de tratamiento de datos de ASOP Overlay. Si algo de aquí entra en conflicto con los archivos `LICENSE` o `NOTICE` distribuidos junto al ejecutable, esos archivos prevalecen.

## Reconocimiento de Star Citizen / Cloud Imperium

ASOP Overlay es una **herramienta comunitaria no oficial** para Star Citizen. No está desarrollada, respaldada ni patrocinada por Cloud Imperium Games (CIG) ni Roberts Space Industries (RSI), ni afiliada a ellas de ninguna manera. ASOP Overlay se acoge a las directrices «Made by the Community» de CIG para contenido y herramientas creados por la comunidad.

**Star Citizen®**, **Roberts Space Industries®** y **Cloud Imperium®** son marcas registradas de Cloud Imperium Rights LLC y Cloud Imperium Rights Ltd. Todos los datos del juego Star Citizen, incluido el contenido de `Data.p4k`, los modelos de naves y componentes, los nombres de objetos, los textos de misión y el trasfondo, son propiedad intelectual de Cloud Imperium Rights LLC.

ASOP Overlay no redistribuye ningún contenido de CIG ni de RSI. La aplicación lee archivos de **tu propia instalación con licencia de Star Citizen** en tu equipo local y escribe los textos personalizados por el usuario de vuelta en esa misma instalación. Ningún contenido propiedad de CIG sale de tu ordenador a través de ASOP Overlay.

## Licencia de ASOP Overlay

ASOP Overlay es software de código abierto bajo la **Licencia Apache, versión 2.0**. Puedes obtener una copia de la licencia en [apache.org/licenses/LICENSE-2.0](https://www.apache.org/licenses/LICENSE-2.0). El texto completo de la licencia se distribuye en el archivo `LICENSE` junto al ejecutable, y el código fuente está disponible en el [repositorio de GitHub](https://github.com/Harvey-Ryan/citizen-uplink-integration).

Salvo que la ley aplicable lo exija o se acuerde por escrito, el software distribuido bajo la licencia se distribuye **«TAL CUAL», sin garantías ni condiciones de ningún tipo**, ni expresas ni implícitas. Consulta la licencia para conocer el texto específico que rige los permisos y limitaciones.

## Software de terceros incluido

ASOP Overlay incluye el siguiente software de terceros en su instalador. El texto de atribución completo de cada uno está en el archivo `NOTICE` junto al ejecutable.

- **unp4k / unforge** — Incluidos en `assets/unp4k/` como `unp4k.exe` y `unforge.exe`. Una versión más rápida del proyecto original [dolkensp/unp4k](https://github.com/dolkensp/unp4k), con extracción en paralelo. Se usan para descomprimir `Data.p4k` y convertir los archivos de entidades de DataForge a XML. Con **licencia MIT**.
- **PyQt6**: framework de interfaz gráfica, de Riverbank Computing. Usado bajo la **GNU General Public License v3 (GPL-3.0)** para distribución no comercial; Riverbank también ofrece licencias comerciales. ASOP Overlay es una herramienta comunitaria gratuita y de código abierto y cumple los términos de la GPL-3.0.
- **lxml**: biblioteca de análisis XML, de lxml.de. Usada bajo la licencia **BSD-3-Clause**.

La biblioteca estándar de Python y las demás dependencias de ejecución empaquetadas por PyInstaller llevan sus propias licencias; consulta la Python Software Foundation License en [docs.python.org/3/license.html](https://docs.python.org/3/license.html).

## Privacidad y tratamiento de datos

ASOP Overlay es una **aplicación de escritorio local**. No transmite tus ediciones, tu `user.ini`, tu `base.ini`, tus personalizaciones ni ningún otro contenido de tu equipo a ningún servidor, salvo lo que actives para ASOP.

### Lo que se queda en tu equipo

Todo. Tus ediciones de localización, copias de seguridad, configuración de la aplicación y caché de DataForge viven exclusivamente en tu disco local:

- **Configuración**: en el Registro de Windows bajo `HKEY_CURRENT_USER\Software\ASOP\ASOP Overlay` en la instalación estándar, o en `config.json` junto al ejecutable en la versión portable.
- **Ediciones del usuario + copias de seguridad**: `Documents\ASOP Overlay\{canal}\` por defecto (configurable en la pestaña Configuración; la versión portable usa `<carpeta-del-exe>\data\` en su lugar).
- **Caché XML de DataForge**: `%LOCALAPPDATA%\ASOP Overlay\{canal}\cache\dataforge\`.
- **Volcados de errores + exportaciones manuales del registro**: `Documents\ASOP Overlay\logs\` (o el equivalente portable), escritos solo cuando la aplicación falla o cuando haces clic en *Exportar* en la pestaña Registro.

### Lo que sale por la red

ASOP Overlay realiza peticiones de red salientes solo en estas circunstancias:

- **Comprobación de actualizaciones** — Una pequeña petición al canal de actualizaciones de ASOP (`asop.f919.org`) para comparar la versión instalada con la más reciente. Devuelve una descripción firmada de la versión (número, enlace de descarga, tamaño, suma de comprobación); no se envía nada de tu equipo.
- **Descargas de idiomas**: al cambiar a un idioma distinto del inglés, ASOP Overlay descarga el `global.ini` traducido por la comunidad para ese idioma desde la URL configurada (por defecto el repositorio de GitHub [Dymerz/StarCitizen-Localization](https://github.com/Dymerz/StarCitizen-Localization)). La descarga se guarda en caché localmente; no se envía nada desde tu equipo.
- **Fuentes remotas configuradas por el usuario**: si has configurado una fuente de datos apuntando a una URL `http(s)://` en la pestaña Configuración, ASOP Overlay consulta esa URL al refrescar los archivos de origen. De fábrica esto solo aplica a la forma de URL «GitHub raw» de la fuente `global`; la configuración estándar desde la v1.0 lee `base.ini` de tu extracción local de Data.p4k.
- **Firmas de escaneo de ASOP** — Solo con *Usar la lista de firmas en vivo de ASOP* activado (pestaña Overlay): al iniciar el overlay, como mucho una vez por hora, ASOP Overlay descarga de ASOP (`asop.f919.org`) la lista de firmas de minería y sus correcciones. No se envía nada de tu equipo.
- **Cuenta de ASOP** — Solo después de iniciar sesión en el recuadro *ASOP Terminal* de la pestaña Overlay; consulta *El vínculo con ASOP* más abajo.

### La superposición de ASOP Overlay

La superposición está apagada hasta que la inicias. Mientras funciona, todo lo que lee se queda en tu equipo:

- **Pantalla** — captura una pequeña zona alrededor del indicador del escáner minero para leer el número de la señal. Las capturas se leen en memoria y no se guardan.
- **Game.log** — lee el registro de Star Citizen para encontrar los blueprints que recibes.
- **Windows** — pregunta a Windows qué ventana está en primer plano y si el puntero del ratón está visible, para que el cajón deje pasar tus clics al juego mientras apuntas.
- **Atajo del cajón** — solo si defines uno. Mientras Star Citizen está en primer plano, pregunta a Windows si la tecla del atajo está pulsada, y las teclas Ctrl, Alt, Mayús y Win solo cuando lo está. No pregunta por ninguna otra tecla y nunca recibe lo que escribes.

Nunca lee la memoria del juego, nunca se engancha ni se inyecta en el juego y nunca le envía entradas.

### El vínculo con ASOP

ASOP (`asop.f919.org`) es un servicio aparte para organizaciones de Star Citizen. ASOP Overlay solo se comunica con él después de que inicies sesión en la pestaña Overlay, y solo para los interruptores que actives allí:

- **Inicio de sesión** — apruebas un código en la web de ASOP. Después, ASOP Overlay guarda un token de sesión, cifrado para tu usuario de Windows (Windows DPAPI), en la carpeta `asop` de tu carpeta de datos. Nunca se escribe en tus ajustes, en una exportación de ajustes ni en el registro. **Cerrar sesión** lo borra aquí y en ASOP; también puedes cerrar la sesión del dispositivo en la página Aplicaciones de escritorio de ASOP.
- **Compartir mis planos con ASOP** — envía a tu cuenta de ASOP los nombres de tus planos poseídos y cuándo cambió cada uno. Los miembros de tus servidores que pueden ver tus eventos pueden verlos; puedes ocultarlos en cualquier servidor desde ASOP.
- **Mostrar alertas de ASOP en el overlay** — mientras el overlay está activo, pide a ASOP tus alertas una vez por minuto y le indica cuáles se mostraron.
- **Enviar informes de errores a ASOP** — cuando ASOP Overlay encuentra un error o se cierra de golpe, envía el mensaje de error, el punto de la app donde ocurrió (el traceback de Python, con tu nombre de usuario de Windows quitado de las rutas de archivo) y la versión de la app a tu cuenta de ASOP, para que se pueda corregir. Nunca tus archivos, ajustes ni el archivo de registro. ASOP los guarda 90 días, y su página *Tus datos* los muestra y los borra.

Nada más va a ASOP: ni tus cambios, ni ajustes, archivos del juego o registros.

### Lo que ASOP Overlay **no** hace

- Nada de telemetría, analítica ni informes de uso de ningún tipo.
- No se recopila, almacena ni transmite información personal identificable.
- Sin subidas de datos en segundo plano.
- Sin informes de errores automáticos a un servidor remoto: los volcados de errores se escriben **solo localmente** bajo `Documents\ASOP Overlay\logs\`. Si quieres compartir uno en un informe de error, copias y pegas el archivo tú mismo.
- Sin cuentas, sin inicio de sesión, sin identidad remota.
- La única excepción a lo anterior es el vínculo opcional con ASOP: un inicio de sesión en ASOP, y solo lo que actives allí (consulta *El vínculo con ASOP*).

Si descubres un comportamiento que contradiga lo anterior, comunícalo a ASOP.

## Declaración de uso de IA

Partes del código fuente de ASOP Overlay se escribieron con la ayuda de **Claude**, el asistente de programación de IA de Anthropic. El código generado es **revisado y aprobado por un mantenedor humano antes de fusionarse**: la IA no hace commits directamente y se trata igual que cualquier otra contribución de código: leída, probada y aceptada solo por sus méritos.

En concreto:

- La asistencia de IA acelera el desarrollo de generadores, clasificadores, refactorizaciones y pruebas; los commits creados con ayuda de IA llevan un sufijo `Co-Authored-By: Claude` en su mensaje, para que el historial sea auditable.
- Toda la lógica de análisis de datos del juego Star Citizen, la clasificación de misiones y las reglas de tratamiento de textos están diseñadas por los mantenedores humanos y validadas contra muestras reales de la caché de DataForge.
- Algunas traducciones de la interfaz y la documentación de ASOP Overlay están generadas por IA como marcadores de posición hasta que lleguen traducciones humanas. Se registran, por idioma y por texto, en `languages/TRANSLATIONS.md`, y se sustituyen a medida que llegan traducciones humanas. Las traducciones humanas existentes nunca son modificadas por la IA.
- **La aplicación en sí no contiene ninguna función de IA ni de aprendizaje automático.** ASOP Overlay no incluye ningún modelo, no llama a ningún servicio de IA en tiempo de ejecución y no transmite tus ediciones ni los datos del juego Star Citizen a ningún proveedor de IA.

## Comunicar cuestiones legales

Si crees que ASOP Overlay infringe un derecho de autor, una marca u otro derecho que te pertenece, o si tienes una pregunta sobre cómo la aplicación trata tus datos, contacta con los mantenedores de ASOP.
