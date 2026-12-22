"""Interface strings in Spanish and English."""

STRINGS = {
    "es": {
        # main window
        "hint": "Pega un enlace de YouTube y pulsa Intro.",
        "summarize": "Resumir", "cancel": "Cancelar", "copy": "Copiar", "ask": "Preguntar",
        "export": "Exportar", "history": "Historial", "settings": "Ajustes", "about": "Acerca de",
        "copied": "Copiado.", "cancelled": "Cancelado.", "failed": "Ha fallado.",
        "done": "Listo en {secs} s · {tokens} tokens · ~{saved} ahorrados (estimado)",
        "done_visual": "Listo en {secs} s · {tokens} tokens · {frames} fotogramas · ~{saved} ahorrados (estimado)",
        "mode_normal": "Estándar", "mode_visual": "Visual",
        "label_length": "Duración", "label_mode": "Modo",
        "url_placeholder": "Pega un enlace de YouTube",
        "empty_title": "Pega un enlace de YouTube y pulsa Intro",
        "empty_sub": "Estándar resume lo que se dice. Visual también mira el vídeo.",
        "mode_visual_hint": "Modo Visual: además de lo que se dice, mira fotogramas del vídeo. Tarda más y usa "
                            "unas 2 o 3 veces más tokens.",
        "st_video": "Descargando el vídeo en baja calidad… {pct} %",
        "st_frames": "Eligiendo fotogramas… {pct} %",
        "suggest_visual": "¿Probar con el modo Visual?",
        "hint_visual": "No me queda claro de qué va el vídeo solo con lo que se dice.",
        "sparse_title": "Este vídeo casi no tiene voz",
        "sparse_text": "Solo con lo que se dice, el resumen saldrá pobre. El modo Visual también mira los fotogramas "
                       "del vídeo: tarda más y usa más tokens.",
        "sparse_visual": "Usar el modo Visual", "sparse_normal": "Resumir solo con lo que se dice",
        "from_history": "Del historial ({date}) · 0 tokens",
        "already_saved": "Ya lo tenías en el historial · 0 tokens · pulsa Resumir otra vez para rehacerlo",
        "update_available": "Nueva versión {v} disponible",
        "update_title": "Shin Video Summary {v}",
        "update_text": "Hay una versión nueva. La app descarga el instalador ({mb} MB), se cierra, se actualiza "
                       "y se vuelve a abrir. Tu configuración y tu historial se conservan.",
        "update_now": "Actualizar ahora", "update_notes": "Ver novedades",
        "update_busy": "Espera a que termine el resumen para actualizar.",
        "update_downloading": "Descargando la actualización… {pct} %",
        "update_installing": "Instalando la actualización. La app se cerrará y volverá a abrirse.",
        "err_update_download": "No se pudo descargar la actualización. Inténtalo más tarde o bájala desde la página de la versión.",
        "err_update_start": "No se pudo abrir el instalador: {detail}",
        "ask_first": "Resume un vídeo primero para poder preguntar sobre él.",
        "export_first": "Resume un vídeo primero para poder exportarlo.",
        "exported": "Guardado como {name}.", "text_file": "Texto", "questions": "Preguntas",
        "length_short": "Corto", "length_normal": "Normal", "length_detailed": "Detallado",
        # progress
        "st_reading": "Leyendo el vídeo…",
        "st_audio": "No tiene subtítulos: descargando el audio…",
        "st_whisper_gpu": "Preparando Whisper con la GPU (la primera vez descarga unos 1,6 GB)…",
        "st_whisper_cpu": "Preparando Whisper sin GPU, irá más lento (la primera vez descarga unos 0,5 GB)…",
        "st_transcribing": "Transcribiendo con Whisper… {pct} %",
        "st_summarizing": "Resumiendo…",
        "st_part": "Vídeo largo: resumiendo la parte {i} de {n}…",
        "st_combining": "Uniendo las partes…",
        # errors
        "err_private": "Este vídeo es privado.",
        "err_age": "Este vídeo tiene restricción de edad y YouTube pide iniciar sesión para verlo.",
        "err_members": "Este vídeo es solo para miembros del canal.",
        "err_upcoming": "Este vídeo todavía no se ha emitido.",
        "err_live": "Es un directo en curso. Prueba cuando termine.",
        "err_playlist": "Es una lista de reproducción. Pega el enlace de un vídeo.",
        "err_url": "Eso no parece un enlace de YouTube.",
        "err_network": "No hay conexión o el servidor no responde. Revisa tu conexión a internet.",
        "err_unavailable": "El vídeo no está disponible.",
        "err_youtube": "YouTube no ha devuelto el vídeo. Si pasa con todos, puede que YouTube haya cambiado: "
                       "busca una actualización de Shin Video Summary.",
        "err_no_captions": "El vídeo no tiene subtítulos y Whisper está desactivado en Ajustes.",
        "err_cli_login": "No has iniciado sesión con tu cuenta de Claude. Inicia sesión en Ajustes.",
        "err_cli": "Claude Code ha fallado: {detail}",
        "err_api_key": "La clave de la API no es válida.",
        "err_api_rate": "La API de Anthropic ha limitado las peticiones. Espera un poco y vuelve a probar.",
        "err_api": "API de Anthropic: {detail}",
        "err_no_key": "Falta la clave de la API. Añádela en Ajustes.",
        "err_no_claude": "No encuentro Claude Code. Indica dónde está en Ajustes o elige otra IA.",
        "err_unexpected": "Error inesperado: {detail}\nLos detalles están en el registro (Acerca de > Registro).",
        "err_captions": "No se han podido descargar los subtítulos: YouTube puede estar limitando las peticiones. "
                        "Prueba dentro de un rato o activa Whisper en Ajustes.",
        "err_ai_refused": "{name} no ha querido resumir o responder sobre este contenido. Prueba con otro modelo u otra IA.",
        "err_ai_empty": "{name} ha enviado una respuesta vacía. Vuelve a probar o elige otro modelo.",
        "err_ai_cut": "{name} ha llegado a su límite antes de terminar y no ha devuelto el texto. Vuelve a probar, elige "
                      "una longitud más corta u otro modelo.",
        "err_ai_json": "{name} ha enviado una respuesta que no se entiende. Puede ser un fallo pasajero, un proxy o una "
                       "dirección equivocada.",
        "err_key_chars": "La clave de {name} tiene caracteres que no son válidos. Cópiala otra vez entera.",
        # saving
        "incomplete": "Resumen incompleto: la IA llegó a su límite antes de terminar.",
        "incomplete_answer": "(Respuesta incompleta: la IA llegó a su límite antes de terminar.)",
        "save_retrying": "No se ha podido guardar en el historial. Reintentando…",
        "save_failed": "Este resumen no se ha guardado en el historial. Cópialo o expórtalo para no perderlo.",
        "unsaved_title": "Hay un resumen sin guardar",
        "unsaved_text": "No se ha podido guardar en el historial y se perderá si cierras:\n\n{titles}\n\nPuede que otro "
                        "programa tenga abierto el archivo. También puedes cancelar y copiarlo o exportarlo.",
        "unsaved_retry": "Guardar y cerrar", "unsaved_close": "Cerrar sin guardar",
        "answer_not_saved": "La respuesta no se ha guardado en el historial.",
        "history_unreadable": "No se puede leer el historial ahora mismo: puede que otro programa lo tenga abierto. "
                              "No se ha borrado nada.",
        "delete_failed": "No se ha podido borrar: el historial no se puede leer o guardar ahora mismo.",
        "settings_unreadable": "No se pueden leer tus ajustes ahora mismo: puede que otro programa los tenga abiertos. "
                               "No se han borrado; vuelve a abrir Ajustes en un momento.",
        "settings_not_saved": "No se han podido guardar los ajustes. Inténtalo otra vez.",
        "file_damaged": "Un archivo de datos estaba dañado. Se ha apartado como {name} y se ha empezado uno nuevo.",
        "export_failed": "No se ha podido exportar",
        "export_failed_text": "No se puede escribir en {name}: {detail}\n\nPuede ser de solo lectura o estar abierto en "
                              "otro programa. Elige otro nombre u otra carpeta.",
        "export_again": "Elegir otro archivo",
        "st_checking": "Comprobando la conexión con la IA…", "checking_account": "Comprobando la sesión…",
        # welcome
        "welcome_title": "Bienvenido a Shin Video Summary",
        "welcome_what": "Pega un enlace de YouTube y Shin Video Summary te da un resumen del vídeo. Normalmente solo lee "
                        "sus subtítulos, sin descargar el vídeo, y el resumen lo hace la IA que elijas. En el modo "
                        "Visual también baja el vídeo en baja calidad para mirar sus fotogramas, y lo borra al acabar.",
        "welcome_needs": "Puedes usar tu cuenta de Claude (con Claude Code) o de ChatGPT (con Codex), una clave de "
                         "API de Anthropic, OpenAI, Gemini, Mistral, DeepSeek, Grok u OpenRouter, o un modelo en tu "
                         "propio equipo con Ollama o LM Studio. Lo eliges ahora en Ajustes.",
        "welcome_whisper": "Si un vídeo no tiene subtítulos, se transcribe en tu equipo con Whisper. La primera vez "
                           "descarga un modelo (unos 1,6 GB con GPU NVIDIA o 0,5 GB sin ella).",
        "welcome_privacy": "Solo se envían a la IA que elijas el título, la descripción y la transcripción, y en el "
                           "modo Visual algunos fotogramas (con Ollama o LM Studio no sale nada de tu equipo). El "
                           "historial y los ajustes se quedan en tu equipo.",
        "welcome_start": "Configurar la conexión",
        "notice_youtube": "Shin Video Summary no está afiliado a YouTube ni a ningún proveedor de IA. Úsalo con vídeos públicos y para "
                          "uso personal; respetar los derechos de cada vídeo es responsabilidad de quien lo usa.",
        # settings
        "connection": "Inteligencia artificial",
        "backend_cli": "Claude · tu cuenta (Claude Code)",
        "backend_api": "Claude · clave de API de Anthropic",
        "browse": "Buscar…", "get_key": "Conseguir clave", "pick_claude": "Selecciona el ejecutable de Claude Code",
        "key_safe": "La clave se guarda cifrada en este equipo.",
        "key_plain": "En este sistema la clave se guarda sin cifrar en la carpeta de datos.",
        "detected": "Detectado: {path}",
        "not_found": "No encontrado. Instala Claude Code o indica dónde está.",
        "test_connection": "Probar conexión", "testing": "Probando…", "test_ok": "Funciona.",
        "account_in": "Sesión iniciada: {who}", "account_out": "Sin sesión iniciada.",
        "login_title": "Iniciar sesión en Claude",
        "login_intro": "Para resumir con tu cuenta de Claude tienes que iniciar sesión una vez. Se abrirá el "
                       "navegador; cuando termines, vuelve aquí y Shin Video Summary seguirá solo.",
        "login_button": "Iniciar sesión",
        "login_waiting": "Esperando a que inicies sesión en el navegador…",
        "login_open": "¿No se ha abierto el navegador? Abrir la página de inicio de sesión",
        "login_code": "Si la página te muestra un código, pégalo aquí:",
        "login_send": "Enviar",
        "login_ok": "Sesión iniciada.",
        "login_failed": "No se ha podido iniciar sesión. Vuelve a intentarlo.",
        "summary": "Resumen", "model": "Modelo", "length": "Longitud", "summary_lang": "Idioma del resumen",
        "model_haiku": "Haiku (rápido y barato)", "model_sonnet": "Sonnet (equilibrado)",
        "model_opus": "Opus (máxima calidad)",
        "lang_app": "El de la app", "lang_video": "El del vídeo", "lang_es": "Español", "lang_en": "Inglés",
        "lang_fr": "Francés", "lang_de": "Alemán", "lang_it": "Italiano", "lang_pt": "Portugués",
        "app": "Aplicación", "ui_lang": "Idioma de la app", "restart_note": "(al reiniciar)",
        "use_whisper": "Transcribir con Whisper los vídeos sin subtítulos",
        "check_updates": "Avisar de nuevas versiones",
        "open_data": "Abrir la carpeta de datos (ajustes, historial y registro)",
        "save": "Guardar", "saved": "Ajustes guardados.",
        "saved_restart": "Ajustes guardados. El idioma cambia al reiniciar la app.",
        # about
        "about_title": "Acerca de Shin Video Summary", "version": "Versión {v}",
        "tagline": "Resume vídeos de YouTube a partir de su transcripción.",
        "license_mit": "Licencia MIT", "credits": "Créditos",
        "credits_claude": "Los resúmenes los hace Claude, de Anthropic, con tu cuenta o tu clave.",
        "shortcuts": "Atajos", "sc_run": "Resumir", "sc_cancel": "Cancelar", "sc_link": "Ir al enlace",
        "sc_export": "Exportar", "sc_ask": "Preguntar", "sc_history": "Historial", "sc_settings": "Ajustes",
        "sc_about": "Acerca de",
        "privacy": "Privacidad", "notices": "Licencias de terceros", "open_log": "Registro", "close": "Cerrar",
        "privacy_text": "Shin Video Summary no tiene servidores ni recoge datos de uso.\n\n"
                        "• A YouTube: pide la página del vídeo, los subtítulos y, si hace falta, el audio.\n"
                        "• A la IA que elijas (Anthropic, OpenAI, Google…): envía el título, el canal, la duración, "
                        "la descripción, la transcripción y tus preguntas, según las condiciones de tu cuenta o de "
                        "su API. Con Ollama o LM Studio no sale de tu equipo.\n"
                        "• A GitHub: comprueba si hay versiones nuevas (puedes desactivarlo en Ajustes).\n"
                        "• Whisper funciona en tu equipo; la primera vez descarga el modelo de Hugging Face.\n\n"
                        "En tu equipo se guardan los ajustes, el historial (con las transcripciones) y un registro "
                        "de errores, en:\n{folder}\nLas claves de API se guardan cifradas.",
        # history
        "history_totals": "{n} resumen{s} · {used} tokens usados · ~{saved} ahorrados frente a una sesión normal "
                          "de Claude Code (estimado)",
        "plural_one": "", "plural_s": "es", "search": "Buscar en el historial…", "delete": "Borrar", "open": "Abrir",
        # ask
        "ask_title": "Preguntar sobre el vídeo",
        "ask_hint": "Responde con la transcripción del vídeo. Cada pregunta gasta tokens.",
        "ask_hint_summary": "Este vídeo no tiene transcripción: responde con el resumen. Cada pregunta gasta tokens.",
        "thinking": "Pensando…", "answer_tokens": "{tokens} tokens",
        # other AI providers
        "done_plain": "Listo en {secs} s · {tokens} tokens",
        "done_visual_plain": "Listo en {secs} s · {tokens} tokens · {frames} fotogramas",
        "history_totals_plain": "{n} resumen{s} · {used} tokens usados",
        "err_codex_login": "No has iniciado sesión con tu cuenta de ChatGPT. Inicia sesión en Ajustes.",
        "err_no_codex": "No encuentro Codex, la herramienta de OpenAI para usar tu cuenta de ChatGPT. Instálalo o indica dónde está en Ajustes.",
        "err_no_url": "Falta la dirección del servidor. Añádela en Ajustes.",
        "err_ai_no_key": "Falta la clave de {name}. Añádela en Ajustes.",
        "err_ai_key": "{name} no acepta la clave. Revísala en Ajustes.",
        "err_ai_rate": "{name} ha limitado las peticiones o se ha acabado el saldo. Espera un poco o revisa tu cuenta.",
        "err_ai": "{name}: {detail}",
        "err_ai_local": "No se puede conectar con {name} en {url}. Comprueba que está abierto y con un modelo cargado.",
        "err_ai_no_model": "{name} no tiene ningún modelo disponible. Descarga o activa uno y vuelve a probar.",
        "err_ai_model": "El nombre del modelo no es válido: {model}",
        "provider": "IA",
        "backend_codex": "ChatGPT · tu cuenta (Codex)",
        "backend_key": "{name} · clave de API",
        "backend_local": "{name} · en tu equipo",
        "backend_custom": "Otro servidor compatible con OpenAI",
        "codex_intro": "Usa tu suscripción de ChatGPT a través de Codex, la herramienta de OpenAI. Cada resumen gasta unos 12.000 tokens más que con Claude, porque Codex carga sus propias instrucciones.",
        "codex_not_found": "No encontrado. Instala Codex o indica dónde está.",
        "codex_signed_in": "Sesión iniciada con tu cuenta de ChatGPT.",
        "get_codex": "Conseguir Codex",
        "get_app": "Descargar",
        "codex_login_title": "Iniciar sesión en ChatGPT",
        "codex_login_intro": "Para resumir con tu cuenta de ChatGPT tienes que iniciar sesión una vez en Codex. Se abrirá el navegador; cuando termines, vuelve aquí.",
        "pick_exe": "Selecciona el ejecutable de {name}",
        "server_url": "Dirección del servidor (por ejemplo, http://localhost:8000/v1)",
        "api_key": "Clave de API",
        "custom_note": "Cualquier servidor que use la API de OpenAI. La clave es opcional.",
        "local_note": "Funciona en tu equipo, sin enviar nada fuera. Abre {name} y descarga un modelo antes de usarlo.",
        "load_models": "Ver modelos",
        "loading_models": "Buscando modelos…",
        "models_found": "{n} modelos disponibles.",
        "model_note": "Déjalo vacío para usar el modelo pequeño y barato más reciente. En el modo Visual el modelo tiene que aceptar imágenes.",
        "model_note_codex": "Déjalo vacío para usar el modelo que Codex tenga por defecto.",
        "credits_ai": "Los resúmenes los escribe la IA que eliges en Ajustes, con tu cuenta o tu clave.",
    },
    "en": {
        "hint": "Paste a YouTube link and press Enter.",
        "summarize": "Summarize", "cancel": "Cancel", "copy": "Copy", "ask": "Ask",
        "export": "Export", "history": "History", "settings": "Settings", "about": "About",
        "copied": "Copied.", "cancelled": "Cancelled.", "failed": "Failed.",
        "done": "Done in {secs} s · {tokens} tokens · ~{saved} saved (estimate)",
        "done_visual": "Done in {secs} s · {tokens} tokens · {frames} frames · ~{saved} saved (estimate)",
        "mode_normal": "Standard", "mode_visual": "Visual",
        "label_length": "Length", "label_mode": "Mode",
        "url_placeholder": "Paste a YouTube link",
        "empty_title": "Paste a YouTube link and press Enter",
        "empty_sub": "Standard summarizes what is said. Visual also looks at the video.",
        "mode_visual_hint": "Visual mode: besides what is said, it looks at frames of the video. Slower, and uses "
                            "about 2 to 3 times more tokens.",
        "st_video": "Downloading the video at low quality… {pct}%",
        "st_frames": "Choosing frames… {pct}%",
        "suggest_visual": "Try Visual mode?",
        "hint_visual": "What is said is not enough for me to tell what this video is about.",
        "sparse_title": "This video has almost no speech",
        "sparse_text": "From what is said alone the summary will be thin. Visual mode also looks at the frames of "
                       "the video: it is slower and uses more tokens.",
        "sparse_visual": "Use Visual mode", "sparse_normal": "Summarize from speech only",
        "from_history": "From history ({date}) · 0 tokens",
        "already_saved": "Already in your history · 0 tokens · press Summarize again to redo it",
        "update_available": "New version {v} available",
        "update_title": "Shin Video Summary {v}",
        "update_text": "A new version is out. The app downloads the installer ({mb} MB), closes, updates "
                       "and opens again. Your settings and history are kept.",
        "update_now": "Update now", "update_notes": "What's new",
        "update_busy": "Wait for the summary to finish before updating.",
        "update_downloading": "Downloading the update… {pct} %",
        "update_installing": "Installing the update. The app will close and open again.",
        "err_update_download": "Could not download the update. Try again later or get it from the release page.",
        "err_update_start": "Could not open the installer: {detail}",
        "ask_first": "Summarize a video first to ask about it.",
        "export_first": "Summarize a video first to export it.",
        "exported": "Saved as {name}.", "text_file": "Text", "questions": "Questions",
        "length_short": "Short", "length_normal": "Normal", "length_detailed": "Detailed",
        "st_reading": "Reading the video…",
        "st_audio": "No captions: downloading the audio…",
        "st_whisper_gpu": "Preparing Whisper on the GPU (first time downloads about 1.6 GB)…",
        "st_whisper_cpu": "Preparing Whisper without a GPU, this is slower (first time downloads about 0.5 GB)…",
        "st_transcribing": "Transcribing with Whisper… {pct}%",
        "st_summarizing": "Summarizing…",
        "st_part": "Long video: summarizing part {i} of {n}…",
        "st_combining": "Combining the parts…",
        "err_private": "This video is private.",
        "err_age": "This video is age-restricted and YouTube requires signing in to watch it.",
        "err_members": "This video is for channel members only.",
        "err_upcoming": "This video has not premiered yet.",
        "err_live": "This is a live stream in progress. Try again when it ends.",
        "err_playlist": "That is a playlist. Paste the link of a single video.",
        "err_url": "That does not look like a YouTube link.",
        "err_network": "No connection or the server is not responding. Check your internet connection.",
        "err_unavailable": "The video is not available.",
        "err_youtube": "YouTube did not return the video. If it happens with every video, YouTube may have "
                       "changed: look for a Shin Video Summary update.",
        "err_no_captions": "The video has no captions and Whisper is turned off in Settings.",
        "err_cli_login": "You are not signed in to your Claude account. Sign in from Settings.",
        "err_cli": "Claude Code failed: {detail}",
        "err_api_key": "The API key is not valid.",
        "err_api_rate": "The Anthropic API is rate limiting requests. Wait a moment and try again.",
        "err_api": "Anthropic API: {detail}",
        "err_no_key": "The API key is missing. Add it in Settings.",
        "err_no_claude": "Claude Code not found. Point to it in Settings or choose another AI.",
        "err_unexpected": "Unexpected error: {detail}\nDetails are in the log (About > Log).",
        "err_captions": "Could not download the captions: YouTube may be limiting requests. Try again in a while or "
                        "turn on Whisper in Settings.",
        "err_ai_refused": "{name} declined to summarize or answer about this content. Try another model or another AI.",
        "err_ai_empty": "{name} sent an empty answer. Try again or choose another model.",
        "err_ai_cut": "{name} reached its limit before finishing and did not return the text. Try again, or choose a "
                      "shorter length or another model.",
        "err_ai_json": "{name} sent an answer that cannot be understood. It may be a passing failure, a proxy or a "
                       "wrong address.",
        "err_key_chars": "The {name} key has characters that are not valid. Copy the whole key again.",
        "incomplete": "Incomplete summary: the AI reached its limit before finishing.",
        "incomplete_answer": "(Incomplete answer: the AI reached its limit before finishing.)",
        "save_retrying": "Could not save to the history. Trying again…",
        "save_failed": "This summary is not saved in the history. Copy or export it so you do not lose it.",
        "unsaved_title": "A summary is not saved",
        "unsaved_text": "It could not be saved to the history and will be lost if you close:\n\n{titles}\n\nAnother "
                        "program may have the file open. You can also cancel and copy or export it.",
        "unsaved_retry": "Save and close", "unsaved_close": "Close without saving",
        "answer_not_saved": "The answer is not saved in the history.",
        "history_unreadable": "The history cannot be read right now: another program may have it open. Nothing was "
                              "deleted.",
        "delete_failed": "Could not delete it: the history cannot be read or saved right now.",
        "settings_unreadable": "Your settings cannot be read right now: another program may have them open. They were "
                               "not deleted; open Settings again in a moment.",
        "settings_not_saved": "Could not save the settings. Try again.",
        "file_damaged": "A data file was damaged. It was set aside as {name} and a new one was started.",
        "export_failed": "Could not export",
        "export_failed_text": "Cannot write to {name}: {detail}\n\nIt may be read-only or open in another program. "
                              "Choose another name or folder.",
        "export_again": "Choose another file",
        "st_checking": "Checking the connection to the AI…", "checking_account": "Checking the account…",
        "welcome_title": "Welcome to Shin Video Summary",
        "welcome_what": "Paste a YouTube link and Shin Video Summary gives you a summary of the video. Normally it only "
                        "reads the captions, without downloading the video, and the AI you choose writes the "
                        "summary. Visual mode also downloads the video at low quality to look at its frames, and "
                        "deletes it afterwards.",
        "welcome_needs": "Use your Claude account (with Claude Code) or ChatGPT account (with Codex), an API key "
                         "from Anthropic, OpenAI, Gemini, Mistral, DeepSeek, Grok or OpenRouter, or a model on your "
                         "own computer with Ollama or LM Studio. Choose it now in Settings.",
        "welcome_whisper": "If a video has no captions, it is transcribed on your computer with Whisper. The first "
                           "time downloads a model (about 1.6 GB with an NVIDIA GPU, 0.5 GB without one).",
        "welcome_privacy": "Only the title, description and transcript are sent to the AI you choose, plus some "
                           "frames in Visual mode (with Ollama or LM Studio nothing leaves your computer). History "
                           "and settings stay on your computer.",
        "welcome_start": "Set up the connection",
        "notice_youtube": "Shin Video Summary is not affiliated with YouTube or any AI provider. Use it with public videos for "
                          "personal use; respecting each video's rights is the user's responsibility.",
        "connection": "Artificial intelligence",
        "backend_cli": "Claude · your account (Claude Code)",
        "backend_api": "Claude · Anthropic API key",
        "browse": "Browse…", "get_key": "Get a key", "pick_claude": "Select the Claude Code executable",
        "key_safe": "The key is stored encrypted on this computer.",
        "key_plain": "On this system the key is stored unencrypted in the data folder.",
        "detected": "Found: {path}",
        "not_found": "Not found. Install Claude Code or point to it.",
        "test_connection": "Test connection", "testing": "Testing…", "test_ok": "It works.",
        "account_in": "Signed in: {who}", "account_out": "Not signed in.",
        "login_title": "Sign in to Claude",
        "login_intro": "To summarize with your Claude account you need to sign in once. Your browser will open; "
                       "when you are done, come back here and Shin Video Summary carries on by itself.",
        "login_button": "Sign in",
        "login_waiting": "Waiting for you to sign in in the browser…",
        "login_open": "Browser did not open? Open the sign-in page",
        "login_code": "If the page shows you a code, paste it here:",
        "login_send": "Send",
        "login_ok": "Signed in.",
        "login_failed": "Could not sign in. Please try again.",
        "summary": "Summary", "model": "Model", "length": "Length", "summary_lang": "Summary language",
        "model_haiku": "Haiku (fast and cheap)", "model_sonnet": "Sonnet (balanced)",
        "model_opus": "Opus (best quality)",
        "lang_app": "Same as the app", "lang_video": "Same as the video", "lang_es": "Spanish", "lang_en": "English",
        "lang_fr": "French", "lang_de": "German", "lang_it": "Italian", "lang_pt": "Portuguese",
        "app": "App", "ui_lang": "App language", "restart_note": "(after restart)",
        "use_whisper": "Transcribe videos without captions with Whisper",
        "check_updates": "Tell me about new versions",
        "open_data": "Open the data folder (settings, history and log)",
        "save": "Save", "saved": "Settings saved.",
        "saved_restart": "Settings saved. The language changes after restarting the app.",
        "about_title": "About Shin Video Summary", "version": "Version {v}",
        "tagline": "Summarizes YouTube videos from their transcript.",
        "license_mit": "MIT License", "credits": "Credits",
        "credits_claude": "Summaries are written by Claude, by Anthropic, with your account or key.",
        "shortcuts": "Shortcuts", "sc_run": "Summarize", "sc_cancel": "Cancel", "sc_link": "Go to link",
        "sc_export": "Export", "sc_ask": "Ask", "sc_history": "History", "sc_settings": "Settings",
        "sc_about": "About",
        "privacy": "Privacy", "notices": "Third-party licenses", "open_log": "Log", "close": "Close",
        "privacy_text": "Shin Video Summary has no servers and collects no usage data.\n\n"
                        "• To YouTube: it requests the video page, the captions and, if needed, the audio.\n"
                        "• To the AI you choose (Anthropic, OpenAI, Google…): it sends the title, channel, duration, "
                        "description, transcript and your questions, under the terms of your account or API key. "
                        "With Ollama or LM Studio it stays on your computer.\n"
                        "• To GitHub: it checks for new versions (you can turn this off in Settings).\n"
                        "• Whisper runs on your computer; the first time it downloads the model from Hugging Face.\n\n"
                        "Settings, history (with transcripts) and an error log are stored on your computer in:\n"
                        "{folder}\nAPI keys are stored encrypted.",
        "history_totals": "{n} summar{s} · {used} tokens used · ~{saved} saved compared with a regular Claude Code "
                          "session (estimate)",
        "plural_one": "y", "plural_s": "ies", "search": "Search history…", "delete": "Delete", "open": "Open",
        "ask_title": "Ask about the video",
        "ask_hint": "Answers come from the video's transcript. Each question uses tokens.",
        "ask_hint_summary": "This video has no transcript: answers come from the summary. Each question uses tokens.",
        "thinking": "Thinking…", "answer_tokens": "{tokens} tokens",
        # other AI providers
        "done_plain": "Done in {secs} s · {tokens} tokens",
        "done_visual_plain": "Done in {secs} s · {tokens} tokens · {frames} frames",
        "history_totals_plain": "{n} summar{s} · {used} tokens used",
        "err_codex_login": "You are not signed in to your ChatGPT account. Sign in from Settings.",
        "err_no_codex": "Codex, OpenAI's tool for using your ChatGPT account, was not found. Install it or point to it in Settings.",
        "err_no_url": "The server address is missing. Add it in Settings.",
        "err_ai_no_key": "The {name} key is missing. Add it in Settings.",
        "err_ai_key": "{name} does not accept the key. Check it in Settings.",
        "err_ai_rate": "{name} limited the requests or your credit ran out. Wait a little or check your account.",
        "err_ai": "{name}: {detail}",
        "err_ai_local": "Cannot connect to {name} at {url}. Check that it is open and has a model loaded.",
        "err_ai_no_model": "{name} has no model available. Download or enable one and try again.",
        "err_ai_model": "The model name is not valid: {model}",
        "provider": "AI",
        "backend_codex": "ChatGPT · your account (Codex)",
        "backend_key": "{name} · API key",
        "backend_local": "{name} · on your computer",
        "backend_custom": "Another OpenAI-compatible server",
        "codex_intro": "Uses your ChatGPT subscription through Codex, OpenAI's tool. Each summary uses about 12,000 more tokens than with Claude, because Codex loads its own instructions.",
        "codex_not_found": "Not found. Install Codex or point to it.",
        "codex_signed_in": "Signed in with your ChatGPT account.",
        "get_codex": "Get Codex",
        "get_app": "Download",
        "codex_login_title": "Sign in to ChatGPT",
        "codex_login_intro": "To summarize with your ChatGPT account you need to sign in to Codex once. Your browser will open; when you are done, come back here.",
        "pick_exe": "Select the {name} executable",
        "server_url": "Server address (for example, http://localhost:8000/v1)",
        "api_key": "API key",
        "custom_note": "Any server that speaks the OpenAI API. The key is optional.",
        "local_note": "Runs on your computer and sends nothing out. Open {name} and download a model first.",
        "load_models": "Show models",
        "loading_models": "Looking for models…",
        "models_found": "{n} models available.",
        "model_note": "Leave it empty to use the newest small, cheap model. In Visual mode the model must accept images.",
        "model_note_codex": "Leave it empty to use Codex's default model.",
        "credits_ai": "Summaries are written by the AI you choose in Settings, with your account or key.",
    },
}

_lang = "es"


def set_language(lang):
    global _lang
    _lang = lang if lang in STRINGS else "en"


def t(key, **kw):
    text = STRINGS[_lang].get(key) or STRINGS["en"].get(key) or key
    return text.format(**kw) if kw else text
