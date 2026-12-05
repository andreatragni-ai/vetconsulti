# SPEC teleconsulto — flussi collega, consulente, amministratore (v3)

Decisioni prese da Andre il 5 dicembre 2026. Il mock-up di riferimento e' il canvas "Teleconsulto – flusso collega".
Regole generali:
- **Nessun blocco rigido** sui contenuti caricati. Il controllo lo fa il consulente, che puo' chiedere un'integrazione.
- **Stile compatto come Vetway.** Usa il pacchetto condiviso `vetway-ui` e i suoi componenti: stessa densita', stesse spaziature e stesso componente di dettatura. Pagine compatte, niente spazi ampi o card grandi da landing page. Il mock-up indica i contenuti e il flusso, non le dimensioni: a decidere l'aspetto e' Vetway.

## Decisioni finali (5/12/2026, dopo la revisione del recap)

- **Clip di 3-4 secondi.** E' la lunghezza che si chiede al collega di impostare sull'ecografo (sul Mindray M9 la durata della clip salvata e' configurabile). Il portale misura la durata con ffprobe dopo il caricamento: fuori da 3-4 s mostra un **avviso**, mai un blocco. La regola dei «4 cicli» sparisce: non si chiede piu' a parole e non compare nei testi. Le costanti diventano `ECO_CLIP_SECONDI_MIN = 3` e `ECO_CLIP_SECONDI_MAX = 4`.
- **Niente DICOM.** Si toglie la promessa dalla zona di caricamento e da ogni testo; nessun pydicom. Se un giorno arriva un caso vero in DICOM, si riapre.

## Prima di iniziare

**TC3-00 · Audit del repository rispetto a questa spec**
- Mappa cosa esiste gia': modelli, view, template, stati del caso, upload, transcodifica.
- Elenca cosa va tolto o cambiato: proiezioni obbligatorie, regola bloccante "4 cicli in 5 s", pulsante di invio disabilitato.
- Produci una tabella con tre colonne: "c'e' gia'", "da modificare", "da fare". Non scrivere codice finche' Andre non l'ha letta.

## Lato collega (richiedente)

**TC3-01 · Eco: niente piu' blocchi**
- Le proiezioni diventano *suggerite* e facoltative: parasternale dx asse lungo 4 camere, parasternale dx asse corto alla base, apicale sx 4 camere. Si aggiunge lo slot "PDF misure dell'ecografo".
- Caricamento di tutti i file in una volta, poi griglia di miniature con anteprima in loop e trascinamento sulla proiezione. Le clip non assegnate restano come "extra".
- Pulsante "+ Aggiungi un'altra proiezione".
- Durata delle clip: 3-4 secondi, solo avviso fuori intervallo, mai un blocco (vedi Decisioni finali). Il pulsante "Invia" e' sempre attivo.
- Formati accettati: i filmati che esporta l'ecografo (AVI, MP4…) e le immagini; **niente DICOM**, e la zona di caricamento non lo nomina.

**TC3-02 · Nuovo caso: ordine e campi**
- Ordine: tipo di esame (eco, ECG o Holter) → dati dell'animale → motivo del consulto e anamnesi → file.
- Dati dell'animale: nome, specie, razza, sesso, eta', peso, cognome del proprietario. Se il caso arriva da Vetway si precompilano.
- Anamnesi e quesito clinico con tasto di dettatura (stesso componente di Vetway). Il quesito va chiesto in modo esplicito: "cosa vuoi sapere dal consulente".
- Urgenza: una semplice spunta facoltativa, senza code complicate.
- Scelta del consulente dall'elenco, con l'opzione "Nessuna preferenza" (il caso va all'amministratore).

**TC3-03 · ECG e Holter: solo PDF**
- Si carica un solo PDF. Controlli: che sia un PDF leggibile, con un limite di dimensione (proposta: 20 MB). Mostra il numero di pagine e l'anteprima della pagina 1.
- L'interpretazione automatica stampata dall'apparecchio non viene mai importata.

**TC3-04 · Dashboard del collega**
- In alto, un pulsante grande "Nuovo caso".
- Lista "In attesa": stato del caso e, se il consulente l'ha chiesta, "Integrazione richiesta" con il pulsante "+ Carica".
- Lista "Refertati di recente", con il segnale "Nuovo" sui referti non ancora letti.

**TC3-05 · Registrazione con dettatura**
- Un tasto "Detta" per dire tutti i dati in una frase, che compila i campi. Copia e incolla sempre possibile.
- Validazione del carattere di controllo del codice fiscale e della partita IVA. Dalla partita IVA, recupero della ragione sociale (es. VIES).
- Campi: nome, cognome, codice fiscale, telefono, email, iscrizione all'Ordine, partita IVA, ragione sociale, indirizzo, PEC o codice SDI.
- Per ora nessuna verifica di categoria (studente ecc.): gli sconti li applica a mano l'amministratore (TC3-10).

## Comunicazione

**TC3-06 · Chat dentro ogni caso**
- Un filo di messaggi legato al caso, tracciato insieme a file e consulto.
- La "richiesta di integrazione" e' un messaggio speciale del consulente: porta il caso nello stato "Integrazione richiesta" e mostra al collega il pulsante per caricare, sullo stesso caso e senza aprirne uno nuovo.

**TC3-07 · Notifiche via email**
- Mail per: nuovo messaggio, integrazione richiesta, consulto pronto, caso assegnato al consulente.
- Il testo contiene solo un avviso generico con il link ("C'e' un aggiornamento sul tuo caso"), nessun dato clinico.
- WhatsApp → backlog.

## Lato consulente

**TC3-08 · Dashboard e vista del caso**
- Casi ordinati per urgenza e poi per data. Stati: nuovo, in lavorazione, integrazione richiesta, refertato.
- Vista del caso: a sinistra dati e anamnesi, al centro il visore delle clip o del PDF, a destra il consulto e la chat.
- Il consulto ha **tre campi separati**: osservazioni, conclusioni, consigli. Ognuno ha il suo tasto di dettatura e si puo' anche scrivere a mano. Niente smistamento automatico tra i campi.
- Output: il consulto eco resta **solo sulla piattaforma**, senza PDF. Il **PDF** si genera solo per i referti di ECG e Holter.

**TC3-09 · Schede consulenti e disponibilita'**
- Scheda con nome, foto, competenze e tempo medio di risposta (calcolato).
- Interruttore "Non disponibile" (ferie).
- Rete di sicurezza: se il caso non viene preso in carico entro 24 ore, parte un avviso all'amministratore, che lo riassegna.

## Amministratore

**TC3-10 · Pannello di amministrazione**
- **Utenti:** approvazione degli iscritti; per ogni utente uno sconto in percentuale e il motivo (es. studente, osservatorio).
- **Casi:** stato di ogni caso, consulente assegnato, smistamento dei casi "Nessuna preferenza", riassegnazione.
- **Pagamenti:** listino per tipo di esame ed elenco degli incassi. Le cifre le decide Andre in seguito.

## Pagamento (sprint a parte)

**TC3-11 · Pagamento alla richiesta del consulto**
- Si paga all'invio del caso, al prezzo di listino meno l'eventuale sconto dell'utente. Fornitore: Stripe.
- **Nessun rimborso automatico.** Un caso incompleto non viene rifiutato ma *rimandato*: il consulente chiede un'integrazione, il collega carica cio' che manca e il caso riparte. Il pagamento resta valido.
- Se serve un rimborso, lo fa a mano l'amministratore dal pannello Pagamenti.
- Fattura unica e generica per tutti, per ora.

## Backlog (non ora)
- Notifiche WhatsApp tramite la WhatsApp Business Platform (API di Meta o Twilio): numero dedicato, modelli approvati, costo a messaggio. Scelta del canale da parte del collega.
- Pacchetti prepagati, tariffe per categoria, verifica dello studente.
- Proiezioni minime definitive: le fissa Andre (la durata delle clip e' decisa: 3-4 s).
- DICOM: solo se arriva un caso vero che lo richiede.

## Punti aperti dalla revisione del recap precedente (da confermare)
- Oscurare la fascia con i dati del cliente nei fotogrammi: esportazione anonima dall'M9 e/o `crop`/`drawbox` con ffmpeg in fase di transcodifica.
- Spostare la transcodifica fuori dal thread di gunicorn: stato "da convertire" e comando di elaborazione che fa anche da recupero.
- Staging: rimuovere i dati reali di TC-0004 e separare SMTP e chiave AI da quelli di VetCardio.
- ~~Togliere la promessa del DICOM~~ → deciso: si toglie (Decisioni finali).
