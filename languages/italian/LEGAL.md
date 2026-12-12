# ASOP Overlay — Note legali e conformità

Questa pagina raccoglie in un unico posto tutte le informazioni legali, di licenza e di gestione dei dati relative a ASOP Overlay. Se qualcosa qui contraddice i file `LICENSE` o `NOTICE` distribuiti insieme all'eseguibile, tali file fanno fede.

## Riconoscimento Star Citizen / Cloud Imperium

ASOP Overlay è uno **strumento comunitario non ufficiale** per Star Citizen. Non è sviluppato, approvato, sponsorizzato né in alcun modo affiliato a Cloud Imperium Games (CIG) o Roberts Space Industries (RSI). ASOP Overlay rientra nelle linee guida "Made by the Community" di CIG per i contenuti e gli strumenti creati dai fan.

**Star Citizen®**, **Roberts Space Industries®** e **Cloud Imperium®** sono marchi registrati di Cloud Imperium Rights LLC e Cloud Imperium Rights Ltd. Tutti i dati di gioco di Star Citizen, inclusi i contenuti di `Data.p4k`, i modelli di navi e componenti, i nomi degli oggetti, i testi delle missioni e il lore, sono proprietà intellettuale di Cloud Imperium Rights LLC.

ASOP Overlay non ridistribuisce alcun contenuto di CIG o RSI. L'applicazione legge i file dalla **tua installazione di Star Citizen regolarmente licenziata** sulla tua macchina locale e riscrive le stringhe personalizzate dall'utente su quella stessa installazione. Nessun contenuto di proprietà di CIG lascia il tuo computer tramite ASOP Overlay.

## Licenza di ASOP Overlay

ASOP Overlay è un software open source concesso in licenza secondo i termini della **Apache License, Version 2.0**. Puoi ottenerne una copia su [apache.org/licenses/LICENSE-2.0](https://www.apache.org/licenses/LICENSE-2.0). Il testo completo della licenza è distribuito nel file `LICENSE` accanto all'eseguibile, e il codice sorgente è disponibile presso il [repository GitHub](https://github.com/Harvey-Ryan/citizen-uplink-integration).

Salvo quanto richiesto dalla legge applicabile o concordato per iscritto, il software distribuito sotto questa Licenza è fornito **"COSÌ COM'È", senza garanzie o condizioni di alcun tipo**, espresse o implicite. Per il testo specifico che regola i permessi e le limitazioni, consulta la Licenza.

## Software di terze parti incluso

ASOP Overlay distribuisce nel proprio installer i seguenti software di terze parti. Il testo completo di attribuzione per ciascuno si trova nel file `NOTICE` accanto all'eseguibile.

- **unp4k / unforge** — Inclusi in `assets/unp4k/` come `unp4k.exe` e `unforge.exe`. Una versione più veloce del progetto originale [dolkensp/unp4k](https://github.com/dolkensp/unp4k), con estrazione parallela. Usati per estrarre `Data.p4k` e convertire i file delle entità DataForge in XML. Con **licenza MIT**.
- **PyQt6** — Framework per l'interfaccia grafica, di Riverbank Computing. Utilizzato secondo i termini della **GNU General Public License v3 (GPL-3.0)** per la distribuzione non commerciale; una licenza commerciale è disponibile anche presso Riverbank. ASOP Overlay è uno strumento comunitario gratuito e open source e soddisfa i requisiti della GPL-3.0.
- **lxml** — Libreria per il parsing XML, di lxml.de. Utilizzata secondo i termini della **licenza BSD-3-Clause**.

La libreria standard di Python e le altre dipendenze di runtime incluse tramite PyInstaller sono soggette alle rispettive licenze; vedi la Python Software Foundation License su [docs.python.org/3/license.html](https://docs.python.org/3/license.html).

## Privacy e gestione dei dati

ASOP Overlay è un'**applicazione desktop locale**. Non trasmette le tue modifiche, il tuo `user.ini`, il tuo `base.ini`, le tue personalizzazioni o qualsiasi altro contenuto dal tuo computer a un server, tranne ciò che attivi per ASOP.

### Cosa rimane sul tuo computer

Tutto. Le tue modifiche di localizzazione, i backup, le impostazioni dell'applicazione e la cache DataForge risiedono esclusivamente sul tuo disco locale:

- **Impostazioni** — Registro di Windows sotto `HKEY_CURRENT_USER\Software\ASOP\ASOP Overlay` nell'installazione predefinita, oppure `config.json` accanto all'eseguibile nella build portatile.
- **Modifiche utente + backup** — `Documents\ASOP Overlay\{channel}\` per impostazione predefinita (configurabile nella scheda Config; la build portatile usa invece `<exe-dir>\data\`).
- **Cache XML DataForge** — `%LOCALAPPDATA%\ASOP Overlay\{channel}\cache\dataforge\`.
- **Dump di arresto anomalo + esportazioni manuali del log** — `Documents\ASOP Overlay\logs\` (o equivalente portatile), scritti solo quando l'applicazione si arresta in modo anomalo o quando fai clic su *Export* nella scheda Log.

### Cosa viene trasmesso in rete

ASOP Overlay effettua richieste di rete in uscita solo in queste circostanze:

- **Controllo aggiornamenti** — Una piccola richiesta al feed di aggiornamenti di ASOP (`asop.f919.org`) per confrontare la versione installata con l'ultima. Restituisce una descrizione firmata della versione (numero, link di download, dimensione, checksum); dal tuo computer non viene inviato nulla.
- **Download delle lingue** — Quando passi a una lingua diversa dall'inglese, ASOP Overlay scarica il `global.ini` tradotto dalla comunità per quella lingua dall'URL configurato (per impostazione predefinita il repository GitHub [Dymerz/StarCitizen-Localization](https://github.com/Dymerz/StarCitizen-Localization)). Il download viene memorizzato in cache localmente; nulla dalla tua macchina viene inviato.
- **Fonti remote configurate dall'utente** — Se hai configurato una fonte dati che punta a un URL `http(s)://` nella scheda Config, ASOP Overlay recupera quell'URL durante l'aggiornamento dei file di origine. Di base questo riguarda solo la forma URL GitHub-raw della fonte `global`; la configurazione standard a partire dalla v1.0 legge invece `base.ini` dalla tua estrazione locale di Data.p4k.
- **Firme di scansione ASOP** — Solo con *Usa l'elenco delle firme in tempo reale di ASOP* attivo (scheda Overlay): all'avvio dell'overlay, al massimo una volta all'ora, ASOP Overlay scarica da ASOP (`asop.f919.org`) l'elenco delle firme di estrazione e le sue correzioni. Dal tuo computer non viene inviato nulla.
- **Account ASOP** — Solo dopo aver effettuato l'accesso nel riquadro *ASOP Terminal* della scheda Overlay; vedi *Il collegamento con ASOP* più sotto.

### L'overlay di ASOP Overlay

L'overlay resta spento finché non lo avvii. Mentre è attivo, tutto ciò che legge rimane sul tuo computer:

- **Schermo** — cattura una piccola area intorno al display dello scanner minerario per leggere il numero del segnale. Le catture vengono lette in memoria e non salvate.
- **Game.log** — legge il log di Star Citizen per trovare i blueprint che ricevi.
- **Windows** — chiede a Windows quale finestra è in primo piano e se il puntatore del mouse è visibile, così il cassetto lascia passare i tuoi clic al gioco mentre miri.
- **Scorciatoia del cassetto** — solo se ne imposti una. Mentre Star Citizen è in primo piano, chiede a Windows se il tasto della scorciatoia è premuto, e i tasti Ctrl, Alt, Maiusc e Win solo quando lo è. Non chiede di nessun altro tasto e non riceve mai ciò che digiti.

Non legge mai la memoria del gioco, non si aggancia né si inietta mai nel gioco e non gli invia mai input.

### Il collegamento con ASOP

ASOP (`asop.f919.org`) è un servizio separato per le organizzazioni di Star Citizen. ASOP Overlay comunica con esso solo dopo che hai effettuato l'accesso nella scheda Overlay, e solo per gli interruttori che attivi lì:

- **Accesso** — approvi un codice sul sito di ASOP. ASOP Overlay conserva poi un token di accesso, cifrato per il tuo utente Windows (Windows DPAPI), nella cartella `asop` della tua cartella dati. Non viene mai scritto nelle impostazioni, in un'esportazione delle impostazioni o nel registro. **Esci** lo elimina qui e su ASOP; puoi anche disconnettere il dispositivo nella pagina App desktop di ASOP.
- **Condividi i miei progetti con ASOP** — invia al tuo account ASOP i nomi dei progetti posseduti e quando è cambiato ciascuno. I membri dei tuoi server che vedono i tuoi eventi possono vederli; puoi nasconderli per qualsiasi server su ASOP.
- **Mostra gli avvisi ASOP nell'overlay** — mentre l'overlay è attivo, chiede ad ASOP i tuoi avvisi una volta al minuto e gli comunica quali sono stati mostrati.
- **Invia segnalazioni di errore ad ASOP** — quando ASOP Overlay incontra un errore o si blocca, invia il messaggio di errore, il punto dell'app in cui è avvenuto (il traceback Python, con il tuo nome utente di Windows tolto dai percorsi dei file) e la versione dell'app al tuo account ASOP, così può essere corretto. Mai i tuoi file, le impostazioni o il file di log. ASOP li conserva per 90 giorni, e la sua pagina *I tuoi dati* li elenca e li elimina.

Nient'altro va ad ASOP: né le tue modifiche, né impostazioni, file del gioco o registri.

### Cosa ASOP Overlay **non** fa

- Nessuna telemetria, analisi o segnalazione di utilizzo di alcun tipo.
- Nessuna informazione personalmente identificabile raccolta, memorizzata o trasmessa.
- Nessun caricamento di dati in background.
- Nessuna segnalazione automatica degli arresti anomali a un server remoto — i dump di arresto anomalo vengono scritti **solo localmente** in `Documents\ASOP Overlay\logs\`. Se desideri condividerne uno per una segnalazione di bug, sei tu a copiare e incollare il file.
- Nessun account, nessun login, nessuna identità remota.
- L'unica eccezione a quanto sopra è il collegamento facoltativo con ASOP: un accesso ad ASOP, e solo ciò che vi attivi (vedi *Il collegamento con ASOP*).

Se noti un comportamento in contrasto con quanto sopra, segnalalo ad ASOP.

## Dichiarazione sull'uso dell'IA

Alcune parti del codice sorgente di ASOP Overlay sono state scritte con l'assistenza di **Claude**, l'assistente IA per la programmazione di Anthropic. Il codice generato viene **revisionato e approvato da un maintainer umano prima del merge** — l'IA non esegue commit direttamente ed è trattata come qualsiasi altro contributo di codice: letto, testato e accettato solo in base ai suoi meriti.

Nello specifico:

- L'assistenza dell'IA accelera lo sviluppo di generatori, classificatori, refactoring e test; i commit realizzati con l'aiuto dell'IA riportano un trailer `Co-Authored-By: Claude` nel messaggio di commit, in modo che la cronologia sia verificabile.
- Tutta la logica di analisi dei dati di gioco di Star Citizen, la classificazione delle missioni e le regole di gestione delle stringhe sono progettate dai maintainer umani e validate su campioni reali della cache DataForge.
- Alcune traduzioni dell'interfaccia e della documentazione di ASOP Overlay sono generate dall'IA come sostituti temporanei, in attesa dell'arrivo di traduzioni umane. Sono tracciate, per lingua e per stringa, in `languages/TRANSLATIONS.md`, e vengono sostituite man mano che arrivano le traduzioni umane. Le traduzioni umane già esistenti non vengono mai modificate dall'IA.
- **L'applicazione in sé non contiene alcuna funzionalità di IA o apprendimento automatico.** ASOP Overlay non include alcun modello, non richiama alcun servizio di IA in fase di esecuzione, e non trasmette le tue modifiche né i dati di gioco di Star Citizen a un fornitore di IA.

## Segnalazione di questioni legali

Se ritieni che ASOP Overlay violi un tuo diritto d'autore, marchio o altro diritto, o se hai una domanda su come l'app gestisce i tuoi dati, contatta i manutentori di ASOP.
