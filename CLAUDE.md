# VetWay Consulti

Portale di teleconsulto cardiologico veterinario (ECG, Holter, eco): cliniche e
liberi professionisti caricano gli esami, un consulente risponde (consulto per
l'eco, referto per ECG e Holter: `consulti/lessico.py`), il registro tiene le
prestazioni da fatturare. Progetto gemello di VetCardio (`../vetcardio`)
ma **indipendente: non importa mai da `cardio`**. Lo sviluppa Andre da solo, a
sessioni brevi: ogni sessione deve lasciare il repo in uno stato ripartibile.

## Stato (aggiornare quando cambia)

- **Staging installata il 13/09/2026** sul server di VetCardio e VetAnest
  (10.10.0.1): utente `consulti`, `consulti_db`, gunicorn-consulti, vhost
  nginx con noindex (la password nginx davanti e' stata tolta il 14/09:
  con Safari e i link delle email chiedeva la password piu' volte), cron di
  sorveglianza e backup. SMTP e chiave AI sono per ora
  quelli di VetCardio (copiati in `/etc/consulti/secrets.env`). Non
  pubblicizzata, nessun dato vero. HTTPS Let's Encrypt (rinnovo automatico
  provato), DNS su register.it. I deploy successivi: `./deploy/deploy.sh`.
- **Spec v3 fatta fino a TC3-10 (7/12/2026)**, tutto in `main` e sullo
  staging; l'ordine e cosa resta stanno in `docs/AUDIT_TC3-00.md` e
  `docs/BACKLOG.md`. **TC3-11 (pagamento) e' FERMO**: non c'e' ancora la
  societa' a cui intestare fatture e conto, quindi niente account Stripe, e
  il modello economico (quando si paga, chi incassa) e' da decidere. Niente
  codice di incasso finche' Andre non lo dice; il portale dice solo «si
  paga la richiesta del consulto», senza promettere quando.
- **Redesign dell'interfaccia, fatto l'11/12/2026** (ramo
  `claude/redesign-ui-98a6c7`, in `main` e sullo staging dallo stesso giorno): una pagina
  alla volta, ognuna con il suo mockup `static/mockup/redesign_NN_*.html`
  approvato da Andre. Fatte la cornice (barra unica, pie' di pagina, pillole
  di stato), «I miei casi», la pagina del caso, «Nuovo caso» (i quattro passi), casi chiusi e profilo di chi chiede, «Casi ricevuti», refertazione e profilo del consulente, accesso, iscrizione e password, tutta la Gestione e le pagine minori (privacy e termini, solo l'aspetto; protocollo eco; consulto letto; 404, 403, senza profilo): il redesign e' completo sul ramo. Tutto in `consulti.css` (variabili `--cx-*`):
  vetway-ui non si tocca finche' Andre non decide di portarlo su VetWay.
  Come si converte una pagina: `README.md`, «Grafica».
- Il catalogo delle proiezioni eco e' quello di Andre (11/09/2026): 31 righe,
  3 di base (campo `obbligatoria`, ma solo suggerite: dal 5/12/2026 non
  bloccano) + 22 facoltative + 6 filmati liberi, in `eco/catalogo/catalogo_eco.json` con le
  immagini di riferimento in `eco/catalogo/img/` (dalla sua presentazione). Si
  ricarica con `manage.py carica_catalogo_eco`. Il passo 3 mostra solo le 3 di
  base: le altre il collega le aggiunge con «+ Aggiungi un'altra proiezione», i
  filmati liberi sono le righe «Altro» (`eco/righe.py`, `RigaAggiunta`). Le decisioni e i punti aperti
  stanno nella sua nota Obsidian "Telemedicina" (vault Second brain).
- F2 (richiesta guidata, smistamento eco, dettatura), F3 (refertazione),
  iscrizione e Gestione sono in `main` dal 13/09/2026 (fast-forward di
  `feat/gestione`). Le conferme ancora aperte stanno in `docs/BACKLOG.md`.
- Iscrizione, deciso con Andre il 12/09/2026: i dati di fatturazione si
  possono saltare (si chiedono prima del primo invio), l'approvazione resta
  sul soggetto fiscale, e un collega si invita con un link firmato che vale
  14 giorni (`accounts/inviti.py`).
- Amministrazione, deciso con Andre il 13/09/2026: tutto il lavoro dello
  staff sta nella Gestione del portale (`/gestione/`), che vede tutti i casi
  inviati e interviene nelle emergenze. Referto eco senza ACVIM.
- **Spec v3, 5/12/2026**: `docs/SPEC_teleconsulto_v3.md` e' la
  specifica corrente, `docs/AUDIT_TC3-00.md` dice cosa c'e' e cosa manca.
  Per l'eco niente blocca l'invio (proiezioni di base e PDF delle misure
  sono suggeriti, niente presa d'atto), le clip si chiedono da 3 a 4
  secondi (fuori intervallo solo avviso), il DICOM non si accetta, lo
  smistamento AI e' spento.
  Le email nominano il caso solo con il codice: niente paziente, esame,
  quesito, motivi ne' PDF allegati (`notifiche/servizi.py`). Dal
  12/12/2026 anche il consulto eco ha il PDF (dal 5/12 non l'aveva: quelli
  firmati allora lo ricevono alla prima apertura).
- **Testata del PDF, firma e logo (Andre, 12/12/2026)**: il referto di ECG
  e Holter e' dell'esperto (in testa i suoi dati e il suo logo
  facoltativo, chi ha chiesto sotto «Richiesta» come «Richiesto da»); il
  consulto eco mette consulente e richiedente alla pari in due riquadri
  (`lessico.due_parti`, `referti/referto_pdf.html`). Firma e logo
  dell'esperto (`Refertatore.firma`, `.logo`) si riducono da soli a PNG
  (`accounts/foto.py`), hanno l'anteprima dalla consegna protetta
  (`immagine_refertatore`: solo lui e lo staff) e il file sostituito si
  cancella. I PDF gia' firmati non cambiano. Test:
  `accounts/tests_firma_logo.py`.
  Le clip si convertono fuori da gunicorn: nascono DA_CONVERTIRE e le
  converte `manage.py converti_clip` (cron ogni minuto, con `flock`), che fa
  anche da recupero; la conversione copre di nero la fascia alta
  (`ECO_OSCURA_FASCIA_ALTA`, 0,10: misurata sul Mindray M9CV, gli altri ecografi al primo caso vero) e
  rifa' la miniatura dal MP4.
- **Eco a tre filmati, deciso con Andre il 15/11/2026**: il consulto eco si
  fonda su tre clip B-mode (asse lungo dx, asse corto dx, apicale
  sx 4 camere) piu' il PDF delle misure dell'ecografo; le altre proiezioni
  sono facoltative e si aggiungono da un elenco o come «Altro» descritto a
  mano. Quello che l'esperto consegna si chiama **consulto cardiologico**
  (giudizio, suggerimento terapeutico, ulteriori indagini), non «referto».
  Fatto (TC3-01/TC3-08, 5-7/12/2026); lo smistamento AI e' spento
  (`CONSULTI_SMISTAMENTO_AI=False`).
- **Spec v3, cosa c'e' dal 7/12/2026** (una riga per passo, i dettagli in
  `docs/BACKLOG.md`):
  - *I miei casi* (TC3-04): «Nuovo» sulle risposte non ancora aperte.
  - *Filo del caso* (TC3-06, `consulti/filo.py`): messaggi, integrazioni e
    fatti in un solo filo; l'email dice solo che c'e' un messaggio.
  - *Iscrizione* (TC3-05): solo veterinari; dati di fatturazione
    obbligatori per il libero professionista, rimandabili per la struttura
    nuova; VIES acceso (`accounts/vies.py`, solo aiuto, mai blocco);
    «Detta i tuoi dati» pronto ma SPENTO (`CONSULTI_DETTA_ISCRIZIONE`)
    finche' l'informativa privacy non nomina ElevenLabs e Anthropic.
  - *Consulenti* (TC3-09): il tempo di risposta e' SOLO calcolato
    (`consulti/tempi.py`: mediana invio → risposta, 90 giorni, da 5 casi;
    sotto, «Nuovo sul portale»), la scadenza e' 48 ore per tutti. Le ore
    dichiarate (`tempo_risposta_ore`) restano nel DB ma non contano.
    Interruttore «Disponibile» + assenza dal/al che NON finisce da sola
    (promemoria, si riattiva a mano). 24 ore senza presa in carico: email
    al gestore e riquadro nel cruscotto.
  - *Amministrazione* (TC3-10): sconto in % alla persona con motivo
    obbligatorio (Gestione › Iscritti), tolto dall'imponibile prima di IVA
    e supplementi. Consulente «Nessuna preferenza»: paga il listino anche
    se poi il caso va a chi ha un prezzo personale
    (`Richiesta.senza_preferenza`); lo affida la Gestione dal riquadro «Da
    assegnare».
- Archivio pazienti, deciso con Andre il 05/11/2026: l'anagrafica e' della
  **clinica** (del richiedente se libero professionista), si riempie da
  sola a ogni invio e precompila il passo 1; il **peso mai**, l'eta' in
  anni solo se recente. Lo **storico** del paziente si vede sulla pagina
  del caso e in refertazione, attraversando i colleghi: l'unica eccezione
  ai permessi e' che l'esperto assegnato puo' aprire il PDF dei referti
  firmati (o la pagina del consulto eco) degli altri casi dello stesso paziente (`consulti/anagrafica.py`,
  `consulti/tests_anagrafica.py`). Sul server, una volta sola:
  `manage.py popola_archivio_pazienti`.

## Avvio e collaudo

    export DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib   # WeasyPrint sul Mac (vedi sotto)
    venv/bin/python manage.py migrate && venv/bin/python manage.py seed_demo
    venv/bin/python manage.py runserver 127.0.0.1:8770
    venv/bin/python -m pytest          # pochi secondi, deve essere verde prima di ogni commit

`seed_demo` (solo DEBUG) crea listino, catalogo eco (se vuoto) e utenti:
`admin/admin`, refertatori `rferrari` (ECG+Holter) e `lmonti` (eco),
richiedenti `gbianchi` (clinica) e `mrossi` (libero professionista), password
`prova12345`; e due casi gia' INVIATI da `gbianchi`: un ECG a `rferrari` e
un'eco a `lmonti` (allegati finti segnati DIMOSTRATIVO, `core/demo.py`). Un
caso demo nuovo nasce solo se non ce n'e' uno aperto: rilanciare dopo averlo
refertato ne prepara un altro. Le email escono in console. Grafica dal pacchetto `../vetway-ui` installato con `pip install -e`.

    venv/bin/python manage.py recita_consulto [--con-riserva] [--cartella ~/clip]

`recita_consulto` (19/11/2026) fa recitare un consulto eco intero a due
colleghi finti **passando dalle pagine** (test client di Django): chi
chiede scrive il paziente, carica referto e tre clip, invia; chi referta
controlla il materiale, prende in carico (o con riserva, e allora il
richiedente carica l'integrazione), scrive il giudizio e firma. Racconta
ogni passo e lascia il caso nel database. Gira ovunque: in locale le email
restano in memoria e, senza ffmpeg, le clip non si convertono; lanciato
sul server con gli account veri (`--richiedente prova.clinica
--refertatore tandre`) **manda email vere** e ffmpeg converte. Con
`--cartella` usa i filmati di un ecografo al posto della clip dimostrativa
(`core/demo_file/clip_dimostrativa.mp4`, 8 KB, H.264 vera).

**WeasyPrint sul Mac**: senza `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib`
`python -c "import weasyprint"` non trova pango/gobject. Dentro i processi
Django funziona anche senza (ripiego in `config/settings/base.py`), ma la
variabile e' il modo documentato: niente modifiche ai file della shell.
Senza librerie il test del PDF vero salta con un messaggio che lo dice.

## Regole

- **Migrazioni: solo aggiunte.** Lo staging ha casi di prova da tenere
  (TC-2026-0004, clip vere del Mindray, per scelta di Andre): rigenerarle
  vorrebbe dire ricreare `consulti_db` sul server. Una migrazione nuova per
  modifica, e il deploy la applica. Si congelano del tutto al primo dato
  vero (segnarlo qui quel giorno). In locale `db_dev.sqlite3` si ricrea con
  `migrate` + `seed_demo`.
- Commit `tipo(area): cosa cambia per chi usa il portale`, in italiano
  (`feat` `fix` `docs` `test` `refactor` `chore`). Un branch `feat/...` per
  cosa; `main` sempre verde. Push a fine sessione, anche `wip`.
- Testi in italiano con apostrofo ASCII al posto delle accentate (`e'`,
  `piu'`, `gia'`) in codice, commenti, commit e docs: convenzione storica.
- Nei template, `{# ... #}` vale per **una riga sola**: su piu' righe Django
  lo stampa sulla pagina (successo due volte, 12/09 e 14/11/2026). Un
  commento lungo si scrive con `{% comment %}...{% endcomment %}`.
- Il CSS e il JS del portale si includono con `{% vw_static %}`, non con
  `{% static %}`: gli statici escono con una settimana di cache e il nome
  del file non cambia mai (vedi la docstring di `vw_static` in vetway-ui).
  Con `{% static %}` una correzione appena messa in produzione non la vede
  nessuno per giorni — e in locale non si vede nemmeno ricaricando.
- Ogni bug corretto lascia un test nell'app (`tests.py` o `tests_<area>.py`).
- UI solo con classi, partial e variabili `--ovic-*` di vetway-ui: nessun
  colore letterale. Attenzione all'omonimia `_campo_form.html` (form) vs
  `_dato.html` (lettura, come testo: nel portale sostituisce
  `vetway_ui/partials/_campo.html`, che ha il bordo da input).
- Nessun deploy, DNS, o comando sul server senza che Andre lo chieda in
  quella sessione (`./deploy/deploy.sh`, mai a mano con rsync/ssh).
- Ogni modifica che si vede nella UI parte da un mockup in `static/mockup/`
  (non in git) che Andre approva; poi branch, test, docs, commit, merge su
  suo ok.
- Privacy e Termini sono versionati: non si
  toccano senza Andre. Ancora da aggiornare con lui: i Termini dicono
  «tempo di risposta dichiarato», l'informativa cita il tecnico.

## Zone fragili (leggere prima di toccare)

- `accounts/fiscale.py`: validazioni CF/P.IVA/SDI; un solo soggetto fiscale
  fra clinica e richiedente. `Richiedente.tipo` decide a chi si fattura.
- `accounts/forms.py`, blocco fiscale dell'iscrizione: e' facoltativo, e
  «facoltativo» dipende solo da `CAMPI_FATTURAZIONE_DIGITATI`. Non
  aggiungerci `intestatario`, `codice_sdi` o `regime_iva`: arrivano
  compilati da soli (il primo dal JavaScript della pagina) e il blocco
  risulterebbe sempre compilato, quindi impossibile da saltare.
- `templates/500.html` e `400.html`: Django le rende SENZA request e senza
  context processor, quindi estendono `auth_base.html` e non `base.html`.
  Un `{% extends "base.html" %}` la' dentro si vede solo in produzione, al
  primo guasto vero (test: `test_pagina_500_si_rende_senza_request`).
- `consulti/regole.py`: transizioni di stato della Richiesta con
  `EventoAudit` append-only. Non aggiungere stati senza un test per ogni
  transizione. Ogni elemento atteso dice anche se `blocca`: bloccano solo
  tracciato ECG (PDF) e file dell'apparecchio Holter (12/12/2026, Andre:
  la registrazione originale in qualsiasi formato; il referto PDF del
  software e' facoltativo, prima era il contrario); per l'eco niente blocca, PDF delle misure
  e proiezioni avvisano e basta (5/12/2026, niente presa d'atto: il caso
  parte `inviata_incompleta`). L'esperto puo' accettare **con riserva** chiedendo integrazioni
  (`Integrazione`, `consulti/tests_integrazioni.py`); se poi firma o chiude
  «non refertabile» senza aspettarla, la richiesta si chiude da sola
  (`INTEGRAZIONE_SUPERATA`, 12/12/2026). **Riapertura (Andre, 12/12/2026)**:
  chi ha firmato puo' riaprire il caso con un motivo (`Richiesta.riapri`,
  `referti:riapri`). NON e' uno stato: il caso resta REFERTATA con
  `riaperta_il` pieno, il referto firmato resta leggibile «in revisione»,
  la firma dopo e' la versione n+1 (`Referto.rettifica`, che qui accetta
  anche un testo identico) e chiude la riapertura; la prestazione resta
  una. Con la spunta si apre un'integrazione e il caso riaccetta file.
  Test: `referti/tests_riapertura.py`. Finche' c'e'
  un'integrazione aperta — e solo allora — il caso gia' inviato riaccetta
  file: e' `Richiesta.apre_al_caricamento`, non `modificabile`. «Urgente» e'
  solo un segnale dal 7/12/2026 (TC3-02): il caso va in cima alla lista del
  consulente, senza supplemento, senza 4 ore, nessun consulente escluso
  (`consulti/tests_urgenze.py`). `CompetenzaRefertatore.accetta_urgenze`
  resta nel DB ma non conta.
- `consulti/anagrafica.py`: l'archivio pazienti. Lo scope (clinica o
  libero professionista) si chiede SEMPRE a `archivio_di` / `voce`: un
  filtro scritto a mano altrove, prima o poi, mostra i pazienti di
  un'altra clinica. `PazienteArchivio` non e' la cartella clinica: il
  `Paziente` della richiesta resta la fotografia del giorno dell'esame, e
  il peso vive solo li'. L'archivio si aggiorna dentro `Richiesta.invia()`
  e da nessun'altra parte.
- `registro/`: `Prestazione` e' immutabile una volta registrata
  (`CAMPI_DEL_FATTO`) e copia dentro di se' prezzo, sconto e motivo del
  giorno della firma: cambiare listino o sconto non tocca il passato. Il
  prezzo viene SEMPRE da `listino/prezzi.prezzo_effettivo` (listino o
  prezzo personale, poi sconto), mai calcolato altrove.
- `core/views_media.py` + `consulti/upload_chunk.py`: gli allegati non sono
  mai serviti come statici (FileResponse in dev, X-Accel-Redirect in prod).
  `?inline=1` li mostra nel visore (iframe della stessa origine, SAMEORIGIN).
- `consulti/permessi.py`: solo il refertatore assegnato agisce, il
  richiedente sul suo caso (e, dal 12/12/2026, i colleghi della stessa
  clinica su ogni caso gia' partito: `e_richiedente` = `ha_aperto` o
  `collega_di_clinica`; bozze escluse, email solo a chi ha aperto il caso,
  liberi professionisti mai; elenchi con `filtro_di_chi_chiede`. Test:
  `consulti/tests_clinica.py`), lo staff legge e lascia ACCESSO_STAFF (anche dalla
  scheda del caso in Gestione, dal 12/12/2026), gli altri 404.
  Eccezione voluta (13/09/2026): dalla Gestione lo staff affida un caso a
  un altro esperto o lo annulla, con motivo obbligatorio, audit ed email
  (`Richiesta.sposta_da_gestione`, `annulla_da_gestione`, test in
  `gestione/tests.py` per ogni stato).
- `gestione/`: le pagine dello staff («Da fare», casi, iscrizioni,
  iscritti, esperti, listino, prestazioni). «Da fare» e' il cruscotto: da
  assegnare, fermi da 24 ore, in ritardo, urgenti, declinati; un caso da
  assegnare sta solo nel suo riquadro. L'admin di Django e' solo per riparazioni, fuori dalla barra:
  casi, referti, email, listino, prestazioni e consensi li' sono in SOLA
  LETTURA (`core/admin_sola_lettura.py`). Un campo nuovo che lo staff deve
  cambiare va in una pagina di `gestione/`, non riaprendo l'admin.
- `referti/models.py`: salvare la bozza non firma MAI; `firma()` e
  `rettifica()` sono le sole strade per una `VersioneReferto` (immutabile);
  la prestazione si registra una volta sola, alla prima firma. Il JS della
  pagina di refertazione salva prima di confermare la firma: la modale del
  pacchetto e' inclusa DOPO `extra_js`, quindi si ascolta sul documento.
  **PDF dell'esame (solo Holter, 12/12/2026)**: chi referta puo' allegare
  al referto il PDF del suo software (`Referto.allega_pdf_esame`,
  facoltativo; riquadro `referti/_pdf_esame.html` dentro il form della
  bozza, quindi senza `<form>` annidato: parla con htmx). Alla firma la
  versione prende lo stesso file e da li' non cambia (`CAMPI_FIRMATI` +
  `pdf_esame`): si sostituisce solo con una rettifica, e un file a cui
  punta una versione non si cancella mai. Lo apre chi puo' leggere il
  referto (`referti:pdf_esame_versione`); l'email resta senza allegati.
  Test: `referti/tests_pdf_esame.py`.
- `config/settings/prod.py`: tutto dall'ambiente, `check --deploy` pulito.

Struttura delle app e dettagli: `README.md`. Installazione server:
`deploy/INSTALLAZIONE.md`. Skill globale `vetcardio-django` per il gemello.
