# ASOP Overlay

*ASOP · Toad Uplink*

## Informazioni su questo progetto

**ASOP Overlay** è l'app desktop di ASOP e Toad Uplink: le operazioni della tua org, la bacheca equipaggi, i gruppi e le richieste di aiuto, un overlay sopra il gioco e testi di gioco arricchiti, costruiti dai tuoi file di gioco.

## Crediti

- **Destrokk**
- **AntyChrist**

## Crediti di terze parti

L'app include:

- [**dolkensp/unp4k**](https://github.com/dolkensp/unp4k): `unp4k.exe` e `unforge.exe` (una versione più veloce), usati per estrarre `Data.p4k` e convertire DataForge in XML.

I testi di gioco in lingue diverse dall'inglese sono traduzioni della community:

- [**Dymerz/StarCitizen-Localization**](https://github.com/Dymerz/StarCitizen-Localization) — le traduzioni di `global.ini` mantenute dalla community che alimentano le opzioni di lingua francese, portoghese brasiliana, italiana e turca. I loro traduttori fanno il vero lavoro qui; noi ci limitiamo a distribuirlo.
- [**Thord82/Star_citizen_ES**](https://github.com/Thord82/Star_citizen_ES): la traduzione di `global.ini` mantenuta dalla community che alimenta l'opzione di lingua spagnola.
- [**stdblue/StarCitizenJapaneseResources**](https://github.com/stdblue/StarCitizenJapaneseResources): la traduzione di `global.ini` mantenuta dalla community che alimenta l'opzione di lingua giapponese.
- [**42Kit**](https://ini.42kit.com/): la traduzione di `global.ini` mantenuta dalla community che alimenta l'opzione di lingua cinese (semplificato).
- [**rjcncpt/StarCitizen-Deutsch-INI**](https://github.com/rjcncpt/StarCitizen-Deutsch-INI): la traduzione di `global.ini` mantenuta dalla community che alimenta l'opzione di lingua tedesca.
- **[Progetto di localizzazione coreana per Star Citizen](https://sc.galaxyhub.kr)** (le gilde Shatagon, MGM Star Fleet e Falco Rescue) — il team della community dietro la localizzazione coreana. Il loro file non è incluso in ASOP Overlay (la loro licenza non consente la ridistribuzione); il coreano è una lingua "porta il tuo file", mappata tramite *Mappa file lingua* su una copia locale che ottieni direttamente da loro.
- [**Orbit-Startech/StarCitizen-TCTP**](https://github.com/Orbit-Startech/StarCitizen-TCTP): la traduzione di `global.ini` mantenuta dalla community che alimenta l'opzione di lingua cinese tradizionale. Aggiornata l'ultima volta a maggio 2024, copre circa due terzi delle stringhe di gioco attuali; il resto ricade sull'inglese.
- [**n1ghter/StarCitizenRu**](https://github.com/n1ghter/StarCitizenRu): la traduzione di `global.ini` mantenuta dalla community che alimenta l'opzione di lingua russa.

## Caratteristiche principali

### 🎯 Funzionalità principali
- **Carica e modifica**: carica il `global.ini` della tua installazione di Star Citizen e personalizza i testi in una vista a tabella intuitiva
- **Supporto multi-canale**: LIVE / PTU / EPTU / HOTFIX / TECH-PREVIEW hanno ciascuno il proprio `user.ini`, cache, backup ed estrazione DataForge isolati — cambia canale dalla scheda Configurazione senza riavviare
- **Verifica posizione installazione**: trova ogni installazione di Star Citizen sul tuo PC e legge il registro del launcher RSI per indicarti quella che il gioco avvia davvero, così Applica non scrive mai in una copia che non avvii
- **Supporto multilingua**: passa da una lingua all'altra per l'app e i testi di gioco tra inglese, francese, spagnolo, portoghese brasiliano, giapponese, cinese (semplificato), italiano, tedesco, turco, coreano (file personale), cinese tradizionale e russo dalla scheda Configurazione. Le lingue diverse dall'inglese sovrappongono un `global.ini` tradotto dalla community alla base inglese, con fallback in inglese per tutto ciò che non è tradotto. Altre lingue saranno rese disponibili man mano che arriveranno traduzioni dalla community (vedi `languages/TRANSLATIONS.md`)
- **Contratti di missione**: modifica il testo dei contratti di missione e dei briefing dalla categoria Missions dedicata
- **Filtraggio intelligente**: cerca testi, filtra per categoria (Ships, Ship Items, Missions, Gear, Commodities, Journal, Other) o per stato di modifica
- **Filtri per colonna**: digita direttamente nelle caselle di filtro sotto ogni intestazione di colonna per una ricerca dettagliata
- **Pannello di anteprima live**: un pannello laterale visualizza il testo della riga selezionata con i loc-token del gioco (interruzioni di riga, enfasi EM3/EM4, segnaposto di missione) tradotti in HTML formattato, così vedi grosso modo come apparirà la stringa in gioco
- **Pannello laterale dell'editor**: un'area di modifica attivabile dalla barra degli strumenti, ridimensionabile trascinando e disancorabile, per modificare valori lunghi (voci di diario, briefing di missione, descrizioni di navi) con pulsanti Sottolinea/Evidenzia e sincronizzazione live tra i pannelli
- **Applicazione sicura**: l'applicazione scrive su `global.ini` creando prima un backup automatico con timestamp, convalida l'output rispetto all'insieme di chiavi originali e torna automaticamente indietro in caso di incongruenze
- **Ripristino backup**: conserva fino a 5 versioni di backup per canale — annulla le modifiche in qualsiasi momento con un clic
- **Cancella localizzazione**: riporta il tuo gioco al testo originale senza perdere le tue modifiche salvate
- **Importa INI**: importa un file INI esistente e risolvi i conflitti chiave per chiave con la finestra di dialogo integrata
- **Svuota cache shader**: dalla scheda Configurazione svuota la cache shader di una build di Star Citizen (impostazioni grafiche mantenute) o rimuovi l'intera cartella della build; il gioco ricrea la cache al prossimo avvio
- **Modalità Semplice e Avanzata**: si apre su una schermata Semplice a due pulsanti (uno applica i miglioramenti con le tue impostazioni salvate, l'altro passa alla modalità Avanzata), oppure usa l'interfaccia Avanzata completa (tabella, filtri, Miglioramenti, Configurazione) ogni volta che vuoi modificare a mano. Scegli la modalità predefinita all'installazione e passa dall'una all'altra all'interno dell'app
- **Scheda FAQ**: le domande che riceviamo più spesso, con risposta direttamente nell'app — quali file vengono toccati, il rischio di ban, l'avviso di Windows sull'app non riconosciuta e come annullare le modifiche
- **Finestra e colonne flessibili**: ridimensiona la finestra come preferisci — ogni scheda scorre il proprio contenuto invece di comprimere o tagliare i controlli. Le colonne dell'Editor Stringhe sono ridimensionabili trascinandole (doppio clic su un separatore per adattarla al contenuto) e le larghezze e la disposizione della finestra vengono mantenute tra un avvio e l'altro, con **Altro → Reimposta le proporzioni della finestra** per ripristinare i valori predefiniti
- **Tutorial guidato**: un tour con indicatori guida i nuovi utenti attraverso il flusso di lavoro al primo avvio di ogni versione, rigiocabile in qualsiasi momento dal pulsante Tutorial

### 🔄 Origine dati e persistenza
- **Origine da Data.p4k**: tutti i dati di localizzazione originali e i dati delle entità DataForge vengono decompressi direttamente dal tuo `Data.p4k` installato — nessun download, nessun mirror della community, sempre allineato alla tua versione effettiva del gioco
- **Modifiche persistenti**: le tue personalizzazioni vengono salvate automaticamente e ricaricate a ogni sessione
- **Migrazione senza interruzioni**: quando Star Citizen si aggiorna, riestrai dal `Data.p4k` aggiornato — le tue modifiche salvate si riapplicano automaticamente ai nuovi testi di base
- **Interfaccia pulita**: vista a tabella ad alte prestazioni con filtri, modifica in linea, scorciatoie da tastiera e un'interfaccia moderna

### 📊 Miglioramenti
- **Statistiche navi**: velocità SCM, carburante idrogeno/quantico, capacità di carico, dotazione completa di armi e moltiplicatori di corazza (fisica / energetica / distorsione / termica) aggiunti alle descrizioni delle navi
- **Statistiche componenti**: PV scudo, assorbimento energetico, tasso di raffreddamento, rigenerazione e statistiche simili per scudi, raffreddatori, generatori, motori quantici e radar — con tag del nome in stile `[MIL-S2-A]` come impostazione predefinita (completamente personalizzabili nel Generatore di Tag)
- **Statistiche armi**: DPS, cadenza di fuoco, gittata e danno su cannoni e torrette da nave dalla S1 fino alla capital. Le armi da nave ricevono un tag danno+dimensione in stile `[E-S2]`, i missili `[IR-S1] Arrester III` e le bombe `[S5] 500SCB Cluster`
- **Annotazioni missione**: tag di ricompensa blueprint `[BP]` / `[BP?]` sui titoli, oltre a blocchi strutturati *MISSION DETAILS*, *POTENTIAL BLUEPRINTS* e *ITEM REWARDS* nelle descrizioni. Le righe di livello di reputazione mostrano i nomi effettivi dei ranghi (Rookie, Jr. Contractor, ecc.) invece di una numerazione generica. L'XP di missione indica quale percorso di reputazione alimenta, e i titoli di scansione/estrazione di Battaglia riportano tag di firma di risorsa `[RS ####]`, affiancati da un riepilogo "Resource Signatures" in MISSION DETAILS per ogni minerale bersaglio e da un'annotazione sul nome del minerale mostrata ovunque il gioco visualizzi quel nome, incluso il tracker delle missioni (due interruttori indipendenti, entrambi attivi per impostazione predefinita)
- **Riferimenti incrociati nel diario**: le voci del Mining Compendium ottengono riferimenti incrociati di crafting e la firma di risorsa base di ogni minerale; le commodity usate nel crafting ottengono un tag del nome personalizzabile `[CF]` e un elenco di ogni blueprint che le richiede
- **Effetti dei consumabili medici**: le penne CureLife di base (MedPen, OxyPen, AdrenaPen e simili) ottengono una riga di effetto in linguaggio semplice, così la descrizione dice cosa fa la penna invece di limitarsi al suo testo di ambientazione
- **Navi preferite**: metti in evidenza una nave con una stella per anteporre un prefisso configurabile (predefinito `*`) in modo che i preferiti si posizionino in cima al terminale ASOP in gioco
- **Generatore di Tag**: personalizza i tag tra parentesi quadre su componenti, missili, armi da nave, commodity e armature — riordina gli elementi, cambia la lunghezza dell'abbreviazione (M / MIL / Military), scegli separatori e parentesi, oppure posiziona il tag dopo il nome invece che prima. I componenti hanno un elemento Tipo opzionale (Scudo, Raffreddatore, ecc.); le commodity hanno un elemento Utilizzo che mostra a cosa servono i loro materiali di crafting; le armature hanno un elemento Weight opzionale che contrassegna ogni pezzo come Light, Medium, Heavy, Super Heavy, Utility o Clothing
- **Titoli di missione**: fai precedere i titoli di trasporto dal loro percorso (es. `Area18 > Lorville`) — posizionamento, freccia, separatore e livello di dettaglio della località configurabili, più un accorciamento opzionale dei titoli originali, con anteprima live
- **Statistiche sopra o sotto**: scegli se il blocco statistiche si trova in cima o in fondo alla descrizione
- **Tracciatore Blueprint**: una scheda dedicata per contrassegnare i blueprint di crafting che possiedi già. Sposta gli elementi tra Disponibili e Posseduti, filtra per Missione / Tipo / Classe / Dimensione / Grado, e gli oggetti posseduti ottengono un tag blu `[Owned]` negli elenchi di blueprint delle missioni. **Analizza i log per i blueprint posseduti** popola automaticamente la proprietà dai tuoi file di log di Star Citizen, importando solo le novità dall'ultima analisi (o automaticamente all'avvio, quando **Analizza automaticamente i log all'avvio** è attivo), ed **Esporta / Importa blueprint posseduti** sposta la lista dei posseduti tra PC (JSON o CSV; le importazioni si limitano ad aggiungere, e funzionano anche le esportazioni da scmdb.net)
- **Overlay di ASOP Overlay**: finestre opzionali sopra il gioco (in modalità finestra senza bordi). Un decodificatore delle scansioni minerarie mostra il giacimento dietro una firma (`3 × Lindinium`) e può illuminarsi, lampeggiare o suonare per i minerali o il recupero che tieni d'occhio; un cassetto, con la sua scorciatoia, cerca tra i tuoi blueprint, dove si trovano i minerali e cosa permettono di fabbricare; e mentre è in esecuzione i blueprint che ottieni vengono segnati come posseduti a partire da `Game.log`. Solo pixel dello schermo, `Game.log`, la finestra in primo piano, la visibilità del puntatore e una scorciatoia opzionale: nessuna iniezione, nessuna lettura della memoria, nessun input
- **Etichette di missione**: rinomina le intestazioni di sezione (MISSION DETAILS, POTENTIAL BLUEPRINTS, ecc.), l'etichetta dell'XP e il tag di enfasi usato per le intestazioni
- **Patch dichiarative per i bug di dati CIG**: un sistema di patch applica correzioni a bug DataForge noti al momento dell'estrazione, così il testo in gioco risulta corretto senza dover attendere CIG
- **Categorie selettive**: attiva o disattiva ogni categoria di miglioramento in modo indipendente dalla scheda Miglioramenti

### 🎨 Temi
- **Toad Uplink** (predefinito): il blu notte e il verde di Toad Uplink, con la sua barra superiore
- **Costruttori**: Drake, Origin, RSI, Aegis, Anvil e MISC, nello stesso stile
- **ASOP**: l'antracite e l'oro di ASOP Terminal
- **Chiaro / Scuro**: temi di interfaccia classici

### 🛡️ Gestione dati
- **Backup automatici**: backup con timestamp creati prima di applicare le modifiche al tuo gioco (fino a 5 per canale)
- **Persistenza tramite registro**: tutti i percorsi e le preferenze sono salvati in modo sicuro nel Registro di Windows
- **Archiviazione dati configurabile**: le tue modifiche personalizzate sono archiviate sotto `<cartella dati>\<canale>\` (predefinita `Documents\ASOP Overlay`, un sottoalbero isolato per ogni canale di Star Citizen) per una persistenza sicura tra le sessioni
- **Backup delle impostazioni**: esporta l'intera configurazione (preferenze, configurazioni dei tag e le sostituzioni di stringhe di ogni canale) in un unico piccolo zip, poi importalo su un nuovo PC o dopo aver estratto una nuova versione portable. Le importazioni salvano prima uno snapshot dei tuoi file attuali, quindi sono reversibili
- **Visualizzatore log integrato**: log dell'applicazione in tempo reale con filtro per livello, scorrimento automatico e un pulsante di esportazione per le segnalazioni di bug
- **Aggiornamento automatico**: all'avvio ASOP Overlay controlla il feed di aggiornamenti firmato di ASOP e mostra le note di rilascio nell'app; un clic (più una richiesta di autorizzazione di Windows) scarica l'aggiornamento, lo installa e riapre l'app

## Avvio rapido

1. **Primo avvio**: l'app rileva automaticamente la tua installazione di Star Citizen (modificabile nella scheda **Configurazione**)
2. **Estrai**: fai clic su **Estrai da Data.p4k** nella scheda Configurazione per decomprimere la localizzazione originale e i dati delle entità DataForge dal tuo gioco installato — i testi si caricano automaticamente nella tabella al termine dell'estrazione
3. **Modifica i testi**: usa gli strumenti di ricerca e filtro, poi fai doppio clic su qualsiasi cella Valore personalizzato per personalizzare il testo
4. **Applica**: fai clic su **Applica Miglioramenti** — le tue modifiche vengono salvate e applicate con un backup automatico
5. **Miglioramenti (opzionale)**: apri la scheda Miglioramenti per attivare le sovrapposizioni di statistiche per navi, componenti, armi e ricompense di missione
6. **Dopo gli aggiornamenti del gioco**: riesegui Estrai da Data.p4k — le tue modifiche si riapplicano automaticamente

## Realizzato con

Realizzato con **PyQt6**, su codice open source usato con la licenza Apache 2.0 (vedi la scheda **Note legali**).

## Licenza e note legali

ASOP Overlay è distribuito sotto **Apache License, Version 2.0**.

Consulta la scheda **Legale** per il riepilogo completo della licenza, le attribuzioni dei software di terze parti inclusi (unp4k / PyQt6 / lxml), i riconoscimenti "Made by the Community" di Cloud Imperium, l'informativa sulla privacy e sulla gestione dei dati, e la dichiarazione sull'uso dell'IA.
