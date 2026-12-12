# Preguntas frecuentes

Respuestas rápidas a lo que más se pregunta. Si tu pregunta no está aquí, pregunta a los mantenedores de ASOP.

## ¿Cómo deshago los cambios que hace ASOP Overlay?

Fácilmente, y en cualquier momento. ASOP Overlay nunca edita los archivos originales del juego directamente, así que volver a la versión vanilla es cuestión de un clic:

- **Barra de herramientas → Más → Limpiar localización** borra el `global.ini` personalizado que escribió ASOP Overlay. El juego vuelve de inmediato a su texto integrado. Tus ediciones no se pierden, siguen guardadas en la aplicación y puedes volver a aplicarlas cuando quieras.
- ¿Prefieres retroceder una sola versión en lugar de borrarlo todo? **Barra de herramientas → Más → Restaurar copia** devuelve el archivo del juego a una copia de seguridad con fecha y hora (ASOP Overlay conserva las últimas 5, y crea una nueva cada vez que aplicas).

Tus ediciones personales viven en `user.ini`, en tu carpeta de datos de ASOP Overlay, separada del juego, así que limpiar el archivo del juego nunca las afecta.

## ¿Me banearán por usar ASOP Overlay?

ASOP Overlay solo edita el texto de localización (las palabras que muestra el juego); no toca la lógica del juego, no te da ninguna ventaja ni se comunica con los servidores de CIG. Nuestras modificaciones **deberían** estar bien.

La **Superposición de ASOP Overlay** opcional (pestaña Superposición) funciona con el mismo enfoque de no intervenir en el juego. Dibuja ventanas normales encima del juego, lee píxeles de tu pantalla como lo hace una herramienta de capturas de pantalla, y lee el archivo `Game.log` del juego. Mientras su cajón está visible, también pregunta a Windows qué ventana está en primer plano y si el puntero del ratón está visible, para que tus disparos atraviesen el cajón mientras apuntas. Nunca se inyecta ni se engancha al juego, nunca abre el proceso del juego ni lee su memoria, y nunca envía entradas de teclado ni de ratón. Si defines un atajo para el cajón, registra en Windows solo esa combinación de teclas, de la forma estándar en que un programa pide un atajo. Star Citizen bloquea los atajos registrados por otros programas mientras tiene el foco, así que, mientras el juego está en primer plano, la superposición también pregunta a Windows si la tecla de esa combinación está pulsada y, solo mientras lo está, si Ctrl, Alt, Mayús o Win están pulsadas. No pregunta por ninguna otra tecla, nunca recibe lo que escribes en el juego o en otro programa y nunca retiene, cambia ni envía ninguna tecla. CIG no se ha pronunciado sobre superposiciones como esta, así que se aplica el mismo aviso de uso bajo tu propia responsabilidad que encontrarás más abajo.

CIG ha respaldado públicamente la localización comunitaria. Su publicación [Community Localization Update](https://robertsspaceindustries.com/spectrum/community/SC/forum/1/thread/star-citizen-community-localization-update) expone el apoyo oficial a las traducciones hechas por jugadores, lo cual entendemos que permite explícitamente el tipo de edición de localización que hace ASOP Overlay.

Streamers muy conocidos llevan a cabo proyectos de localización similares a plena vista, y a ninguno le han pedido que pare.

Dicho esto: el uso que le des a ASOP Overlay es bajo tu propia responsabilidad. Nuestros cambios deberían estar bien, pero de cualquier cosa que hagas tú mismo, tú y tus asociados sois responsables de los daños que puedan producirse. Si alguna vez tienes dudas sobre si un cambio es apropiado, mantente en lo cosmético y guarda una copia de seguridad.

## ¿Qué archivos modifica ASOP Overlay?

Solo uno, y únicamente cuando pulsas **Aplicar mejoras**:

- `StarCitizen\<canal>\data\Localization\<idioma>\global.ini` — el archivo de localización del juego para el canal (LIVE, PTU, etc.) y el idioma que hayas seleccionado. ASOP Overlay primero hace una copia de seguridad del archivo existente, y luego escribe el resultado combinado.
- También se asegura de que `g_language` esté definido en tu `user.cfg` para que el juego cargue la localización correcta. Nada más en tu instalación del juego se toca.

Todo lo que ASOP Overlay genera para su propio uso (la caché de origen, los archivos de mejoras, las copias de seguridad, tu `user.ini`) vive en tu carpeta de datos de ASOP Overlay, no en el juego.

## ¿Por qué Windows dice que esta aplicación no es reconocida?

Porque ASOP Overlay todavía no tiene firma de código. Windows SmartScreen y Smart App Control marcan cualquier aplicación nueva de un editor del que no tienen un certificado de firma registrado, incluso si es completamente segura. Es un aviso de "no hemos visto esto antes", no de "esto es peligroso".

Para ejecutarla: en el aviso de SmartScreen, pulsa **Más información → Ejecutar de todas formas**. Si Smart App Control la bloquea por completo, puedes permitir la aplicación desde su aviso, o desactivar Smart App Control temporalmente, instalar, y volver a activarlo.

La firma de código está en nuestros planes y hará desaparecer este aviso. Hasta entonces, instala ASOP Overlay solo desde la descarga de ASOP o el actualizador integrado de la aplicación, para asegurarte de tener la versión auténtica.
