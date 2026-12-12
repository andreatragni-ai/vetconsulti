# Backlog VetWay Consulti

Tre liste. "Adesso" ha al massimo tre voci. Una voce fatta si cancella, non si
spunta. Le idee grosse hanno un file loro in `docs/`.

## Adesso

- [2026-12-12] **Riapri il caso e casi della clinica (Andre, dopo il
  collaudo di tutte le varianti)**: chi ha firmato puo' riaprire il caso
  (motivo obbligatorio, a scelta riapre anche il caricamento dei file); la
  firma dopo e' la versione 2 e la prestazione resta una. I casi gia'
  partiti si vedono e si lavorano fra colleghi della stessa clinica
  («Casi della clinica», filtro «Solo i miei», «chiesto da»). DA FARE con
  Andre: Privacy e Termini non dicono ancora che i casi sono visibili a
  tutta la clinica; la voce «I miei casi» nella barra in alto e' rimasta
  cosi' anche per chi lavora in clinica.
- [2026-12-12] **Firma, logo e testata del PDF (Andre)**: firma e logo
  dell'esperto con anteprima vera (prima «Attualmente: firme/...» portava a
  una pagina non trovata), ridotti da soli; il referto di ECG e Holter ha in
  testa l'esperto (e il suo logo) e chi ha chiesto sotto «Richiesto da»; il
  consulto eco ha di nuovo il PDF, con consulente e richiedente alla pari.
  Mockup `static/mockup/firma_e_logo.html`. Da vedere con un logo e una
  firma veri, e su carta.
- [2026-12-05] **Spec v3 del teleconsulto: si lavora da li'.** La spec e'
  `docs/SPEC_teleconsulto_v3.md` (decisioni finali: clip da 3 a 4 secondi
  con solo avviso, niente DICOM), lo stato del codice punto per punto e'
  `docs/AUDIT_TC3-00.md`, con le sette decisioni che servono ad Andre e
  l'ordine dei lavori. Fatti: il bug del rilascio a 24 ore che chiudeva le
  integrazioni; la parte «togliere» di TC3-01 (branch
  `feat/eco-senza-blocchi`: niente blocca l'eco, niente presa d'atto,
  «Avanti» conferma le righe, smistamento AI spento, DICOM via, 3-4 s);
  email solo con il codice del caso e senza PDF allegati, consulto eco
  senza PDF (TC3-07/08, branch `feat/mail-generiche`).
  Conversione delle clip fuori da gunicorn, con recupero e fascia alta
  oscurata (branch `feat/conversione-in-coda`): fascia a 0,10, misurata
  su una clip vera del Mindray M9CV; Esaote e altri al primo caso vero.
  TC3-01 «aggiungere» (branch `feat/passo3-aggiungi-proiezione`): passo 3
  con le 3 di base, «+ Aggiungi un'altra proiezione» (catalogo con ricerca,
  «Altro» con il testo), anteprime in loop, «Sposta in…» solo sulle righe
  visibili. «+ Chiedi un'altra proiezione» del consulente (branch
  `feat/chiedi-proiezione`): le righe chieste stanno nell'integrazione
  (RigaAggiunta.integrazione), il collega le trova nel passo 3 e non le
  toglie, il consulente le vede «in attesa» nel visore; anche con la
  riserva. TC3-02 (branch `feat/nuovo-caso-ordine`, 7/12/2026): passo 1
  «Esame e paziente» (prima il tipo, poi l'animale), passo 2 «Motivo e
  consulente» (Cosa vuoi sapere dal consulente, anamnesi, terapia, spunta
  Urgente, consulente); «Urgente» solo segnale (via supplemento, 4 ore,
  filtro accetta_urgenze); «Ripulisci» tolto dalla dettatura (il servizio
  consulti:ripulisci resta, senza pulsante). Fuori da TC3-02: «Nessuna
  preferenza» arriva con TC3-10 (decisione di Andre); precompilazione da
  Vetway serve un contratto fra i due portali. TC3-03 (branch
  `feat/ecg-holter-pdf`, 7/12/2026): l'ECG si carica come un solo PDF
  (niente foto, il secondo si fa con «Sostituisci»; un PDF in piu' solo se
  il consulente chiede un'integrazione); l'Holter tiene il referto PDF e
  il file grezzo facoltativo (decisione di Andre). **Rovesciato il
  12/12/2026 (Andre)**: per l'Holter e' obbligatorio il file
  dell'apparecchio, in qualsiasi formato, e il referto PDF del software
  e' facoltativo (`regole.elementi_obbligatori`); i casi gia' inviati con
  il solo PDF restano come sono. Lo stesso giorno: chi referta un Holter
  puo' allegare al referto il **PDF dell'esame** uscito dal suo software
  (facoltativo, un PDF fino a PDF_ESAME_MAX_BYTE, migrazione referti 0002;
  mockup `holter_pdf_nel_referto.html`); chi ha chiesto lo trova sotto il
  referto firmato, «Allegato al referto». Da discutere con Andre: l'Holter
  che sta gia' (o finisce) su VetWay. Il PDF deve aprirsi
  (pdfinfo), al massimo PDF_ESAME_MAX_BYTE (20 MB); si mostrano le pagine
  (Allegato.pagine, migrazione consulti 0010) e la pagina 1 (pdftoppm).
  Il testo dei PDF non si legge mai: un test lo controlla nel codice.
  Al deploy: `migrate`. TC3-04 (branch `feat/dashboard-collega`,
  7/12/2026, mockup approvato da Andre): «Le mie richieste» diventa «I miei
  casi» (anche nel menu, con «Nuovo caso»): pulsante grande in alto, «In
  attesa» (integrazioni richieste in cima con la frase del consulente e
  «+ Carica», bozze in fondo con «Riprendi»), «Refertati di recente»
  (CONSULTI_RECENTI_GIORNI = 30) con «Nuovo» finche' il collega non apre il
  caso, di nuovo dopo una rettifica; ?chiusi=1 e' l'archivio con declinati
  e annullati. Campo Richiesta.risposta_letta_il (migrazione consulti
  0011: le risposte gia' arrivate risultano lette). Al deploy: `migrate`.
  TC3-06 (branch `feat/chat-caso`, 7/12/2026, mockup approvato da Andre):
  «Messaggi» al posto di «Cronologia» nella pagina del caso e in quella di
  refertazione (consulti/filo.py, _filo.html): fatti del caso in grigio (i
  file caricati di fila sono una riga), messaggi a fumetto (modello
  Commento, gia' in tabella e mai usato), integrazioni in giallo con
  «Carica i file». Il consulente chiede le integrazioni dallo stesso
  riquadro con la spunta (via la tendina «Chiedi integrazioni»; la scelta
  delle proiezioni eco resta). Si scrive anche dopo la chiusura (Andre),
  non su bozze e annullati; lo staff legge. Una email per messaggio (Andre),
  senza il testo. «N messaggi nuovi» in I miei casi e Casi ricevuti
  (LetturaFilo; migrazione consulti 0012 segna letto il pregresso, notifiche
  0007 per il tipo d'invio). Al deploy: `migrate`. Tutto in staging il
  7/12/2026. TC3-08 (branch `feat/vista-consulente`, 7/12/2026, scelte di
  Andre): pagina del consulente a tre colonne da 1200 px (dati 2, visore 6,
  consulto e messaggi 4; sotto si impilano visore, consulto, dati); campi
  del consulto eco Osservazioni / Conclusioni / Consigli; «Casi ricevuti»
  urgenti in cima e poi dal piu' vecchio, senza il gruppo «da decidere»;
  stati per il consulente Nuovo / In lavorazione / Integrazione richiesta
  (Richiesta.stato_consulente, ricavato). Il PDF solo per ECG e Holter c'era
  gia' (lessico.con_pdf). Nessuna migrazione. TC3-05 (branch
  `feat/iscrizione`, 7/12/2026, scelte di Andre): si iscrivono solo i
  veterinari (il tecnico e' tolto dal modulo); il libero professionista da'
  subito i dati per la fattura (CF o P.IVA, indirizzo, PEC o codice
  destinatario), la struttura nuova puo' ancora rimandarli; il codice
  fiscale si controlla anche nell'ultima lettera; «Ragione sociale» al posto
  di «Intestatario». VIES: scritta la P.IVA, ragione sociale e indirizzo
  nei campi vuoti (`accounts/vies.py`, CONSULTI_VIES, acceso). «Detta i tuoi
  dati» col metodo della diagnosi di VetWay, Scribe + Claude
  (`accounts/detta.py`): SPENTO (CONSULTI_DETTA_ISCRIZIONE=False) finche'
  l'informativa privacy non dice che audio e dati di chi si iscrive passano
  da ElevenLabs e Anthropic; per accenderlo serve anche ELEVENLABS_API_KEY
  in `/etc/consulti/secrets.env`. Aperti: cosa cambia per la clinica
  («differenti», da definire con Andre); l'informativa cita ancora il
  tecnico. Nessuna migrazione. TC3-09 (branch `feat/consulenti`,
  7/12/2026, mockup e scelte di Andre): tempo di risposta SOLO calcolato
  (`consulti/tempi.py`: mediana invio → chiusura con risposta, ultimi 90
  giorni, da 5 consulti; sotto, «Nuovo sul portale»); le ore dichiarate
  spariscono da schede, profilo e Gestione e la scadenza e' 48 ore per
  tutti (sollecito a 24). Disponibilita': interruttore «Disponibile» in
  testa a «Casi ricevuti» e nel profilo + assenza programmata dal/al, che
  comincia da sola e NON finisce da sola (promemoria il giorno dopo, avviso
  in pagina, si riattiva a mano). 24 ore senza presa in carico: una email a
  EMAIL_GESTORE e il riquadro «Nessuno li ha presi in carico» nel cruscotto;
  si affida dalla scheda del caso in Gestione. Al deploy: `migrate`
  (accounts 0004 chiude le assenze gia' finite, notifiche 0008). Da
  aggiornare con Andre: i Termini dicono ancora «tempo di risposta
  dichiarato». TC3-10 (branch `feat/amministrazione`, 7/12/2026, mockup
  e scelte di Andre): sconto ALLA PERSONA (`Richiedente.sconto_percentuale`
  + motivo obbligatorio), dalla nuova linguetta Gestione › «Iscritti»; si
  toglie dall'imponibile prima di IVA e supplementi, vale su tutti i
  consulenti, si vede gia' applicato al passo 2 e nel riepilogo; la
  Prestazione lo copia (sconto e motivo, anche nel CSV) quindi cambiarlo
  non tocca il passato. Consulente «Nessuna preferenza» (rimandato da
  TC3-02): prima scheda del passo 2, paga il listino anche se poi il caso
  va a un consulente con prezzo personale (`Richiesta.senza_preferenza`);
  all'invio email «Caso da assegnare» a EMAIL_GESTORE, riquadro «Da
  assegnare» nel cruscotto con select + «Affida» (il tempo di risposta
  parte da li'), email «affidato» al collega; se il consulente poi declina
  e il collega sceglie lui, vale il prezzo di chi sceglie. Incassi: con
  TC3-11. Al deploy: `migrate` (accounts 0005, consulti 0013, notifiche
  0009, registro 0002). TC3-11 (pagamento) FERMO dal 7/12/2026: non c'e'
  ancora la societa' a cui intestare fatture e conto, quindi nemmeno
  l'account Stripe, e il modello economico (quando si paga, chi incassa)
  e' da decidere. Intanto il portale dice solo «si paga la richiesta del
  consulto», senza promettere quando.
  Sullo staging dal 5/12/2026: migrazioni, `carica_catalogo_eco` (31
  righe), `CONSULTI_SMISTAMENTO_AI=False`, cron `converti_clip` ogni
  minuto. TC-2026-0004 (clip vere del Mindray) resta li' per scelta di
  Andre, come caso di prova della catena video.
  Dettaglio del **«+» delle proiezioni (29/11/2026, Andre durante la prova della
  demo)**: un componente solo, usato dai due lati. Apre l'elenco delle
  proiezioni del catalogo che ancora non ci sono (nome e definizione, a
  gruppi per finestra) piu' «Altro» con una casella di testo.
  - *Dal collega che chiede*, nel passo 3: aggiunge le proiezioni che
    secondo lui reggono il quesito, oltre alle tre di base. Piu' ne mette,
    piu' il caso e' completo — e la pagina lo dice (es. «3 di base + 4
    aggiunte»), senza che le aggiunte diventino mai un blocco.
  - *Dall'esperto*, nella colonna delle miniature della refertazione:
    «+ Chiedi un'altra proiezione» — spunta dal catalogo cio' che gli
    manca, e la riserva/integrazione porta dentro **le righe**, non solo
    una frase. Il collega si ritrova esattamente quelle righe da riempire
    nel passo 3, e l'esperto ritrova i file al loro posto nella colonna.
    L'esperto non carica mai file sul caso di un altro: il materiale resta
    di chi ha fatto l'esame. La casella di testo libero resta per le note.
  - Conseguenza sul modello: `Integrazione` deve poter elencare proiezioni
    (oggi ha solo `testo`), e `ProiezioneCaricata` deve accettare righe
    senza proiezione di catalogo per le «Altro» (gia' previsto sopra).
  Aperto: il prezzo di listino di un consulto su tre clip non e' quello di
  un'eco completa.


- [2026-09-11] **F2 — Andre prova la richiesta guidata e conferma le scelte**
  (branch `feat/richiesta-guidata`, da `fix/esperto-per-tipo`; collaudo
  con `seed_demo` come `gbianchi`). Fatto: quattro passi (Paziente, Esame
  ed esperto, Carica gli esami, Invia) con indicatore, bozza che nasce al
  passo 2 e si riprende dal primo passo incompleto; caricamento per tipo
  con categoria dedotta dal file (`consulti/caricamento.py`); eco con una
  riga per voce del catalogo, a gruppi per finestra, immagini di
  riferimento, filmati liberi con nota, clip a pezzi con limite di peso
  (`ECO_CLIP_MAX_BYTE`) e transcodifica dopo il commit; riepilogo con
  prezzo e «Modifica»; il caso si chiama come il paziente. Criterio di
  fatto verde: `consulti/tests_percorso.py::test_criterio_di_fatto_f2`.
  Da confermare: (a) testi di etichette, suggerimenti e zone
  (`consulti/forms.py`, `consulti/views_percorso.py`, template in
  `consulti/templates/consulti/percorso/`); (b) «Motivo dell'esame» tolto
  dal form (colonna rimasta, vuota); (c) obbligatori solo nome, specie,
  sesso e quesito; eta' come data OPPURE anni interi; (d) una riga
  accetta solo cio' che il catalogo si aspetta (filmato o immagine; DICOM
  in entrambe), il referto Holter e quello dell'ecografo solo in PDF;
  (e) nota del filmato libero obbligatoria; (f) cambiare tipo di esame
  con file gia' caricati e' bloccato; (g) un esperto diventato assente
  dopo il passo 2 non blocca l'invio: il riepilogo lo segnala.
  Restano fuori: commenti con allegati; la pagina del refertatore con il
  visore piu' grande (passo successivo).
  Rifiniture del collaudo dell'11/09 (branch `feat/rifiniture-collaudo`, da
  questo): specie solo cane/gatto; razza da elenco per specie
  (`consulti/razze.py`, copiato da VetCardio); data di nascita come testo
  gg/mm/aaaa; maiuscole su nome e cognome (`consulti/nomi.py`); foto
  dell'esperto; filmati «massimo 10 secondi»; urgenze a 4 ore e solo a chi
  le accetta; file del refertatore in ordine di catalogo
  (`consulti/elenco_file.py`); dati in lettura come testo
  (`templates/_dato.html`). Da confermare: (h) una razza fuori elenco si
  accetta con l'avviso «Non e' nell'elenco»; (i) `accetta_urgenze` per tipo
  di esame sulla competenza, spento in partenza; (l) una parola gia' con
  maiuscole («McDonald», anche «ROSSI») non si tocca. Dopo il merge:
  `migrate` e `carica_catalogo_eco`.
  **Smistamento automatico dell'eco** (branch `feat/smistamento`, dal
  collaudo dell'11/09: caricare riga per riga costava ~10 minuti). Fatto:
  zona unica che prende la cartella intera dell'esame (o i file, su
  iPad/iPhone), miniature fatte dal browser, smistamento per gradi
  (formato; B-mode/color dai pixel; lettura AI delle miniature con Claude
  Opus 5, structured output, «sconosciuto» invece di indovinare; ordine di
  acquisizione; assegnazione una riga = un file) in un thread dopo il
  commit, «tavolo di smistamento» con bollino sicuro / da verificare, i
  file da smistare a parte, spostamento per trascinamento o «Sposta in...»,
  e «Confermo lo smistamento» (nulla diventa ProiezioneCaricata prima);
  protocollo stampabile delle proiezioni (`/eco/protocollo/`, anche PDF).
  **Misurato con l'API vera** sul banco (`manage.py valuta_smistamento`,
  26 immagini ecografiche vere del catalogo, 17 «principale»; Opus 5,
  effort medium, taglio 8 %):

  | Giro | Riga giusta /17 | «sconosciuto» | Messi nella riga sbagliata | «Sicuri» (sbagliati) | Costo | Durata |
  |---|---|---|---|---|---|---|
  | base, ordine mescolato (3 semi) | 10,3 (61 %) | 3,3 | 2,7 | 5 (0) | $ 0,21-0,26 | 44-70 s |
  | esemplari visivi, leave-one-out (3 semi) | 10,7 (63 %) | 1,0 | 5,0 | 5 (0) | $ 0,29 | 51-124 s |
  | base, **ordine del protocollo** | **13 (76 %)** | 0 | **1** | 5 (0) | **$ 0,17** | 30 s |
  | Sonnet 5, ordine mescolato | 10 (59 %) | 0 | 5 | 5 (**1 sbagliato**) | $ 0,13 | 55 s |

  Tipo di tracciato (2D / M-mode / PW / CW / TDI): **17/17 in ogni giro**.
  Confusioni tipiche: le quattro camere fra finestre diverse (asse lungo
  destro ↔ apicale ↔ sottoxifoidea); le immagini «guida» bidimensionali
  di righe Doppler finiscono su LA/Ao. Nessun «sicuro» sbagliato con
  Opus 5 in cinque giri su cinque; uno con Sonnet 5.
  Decisioni prese su questi numeri: esemplari visivi **spenti** di default
  (`CONSULTI_SMISTAMENTO_ESEMPLARI`, il codice resta), modello **Opus 5**,
  soglia di «sicuro» invariata (0,85).
  Da confermare ad Andre: (a) tenere Opus 5 (~$ 0,2 a esame) o passare a
  Sonnet 5 (~$ 0,13) accettando che un «sicuro» possa essere sbagliato;
  (b) il taglio della fascia alta della miniatura prima dell'invio
  (`CONSULTI_SMISTAMENTO_TAGLIO_ALTO`, oggi 8 %) per non mandare nome del
  paziente e codice; (c) la frase nell'informativa privacy sul fornitore
  AI (da far validare al legale); (d) cosa deve fare il portale con i
  filmati che il browser non decodifica (AVI, WMV) se sul server non c'e'
  ffmpeg: oggi restano da smistare a mano. E una cosa da dire ai colleghi:
  **acquisire nell'ordine del protocollo** porta la riga giusta dal 61 %
  al 76 % e gli errori da 2,7 a 1: e' il singolo miglioramento piu' grande,
  e non costa niente.
  **Dettatura vocale ibrida** (12/09/2026, decisa da Andre: microfono del
  BROWSER, gratis e senza audio ai fornitori, piu' un pulsante che ripulisce
  il testo con l'AI; NON la pipeline di VetCardio con ElevenLabs Scribe a
  0,10 $/minuto, che resta l'alternativa se un giorno la qualita' non
  bastasse). Fatto: si dettano quesito, anamnesi e terapia del passo 2, le
  tre caselle del referto e il motivo del declino
  (`templates/_campo_dettatura.html` + `_dettatura_barra.html`,
  `static/consulti/js/dettatura.js`); «Ripulisci» manda solo il testo
  (`consulti/dettatura.py`, prompt in `prompts/it/ripulitura_dettatura.md`,
  glossario copiato da VetCardio in `consulti/glossario_dettatura.py`) e si
  torna indietro con «Annulla ripulitura». Prova vera del 12/09: «soffio
  sistolico tre sesti emme emme vi di stadio be due serve terapia» ->
  «Soffio sistolico 3/6. MMVD stadio B2, serve terapia.».
  Da confermare ad Andre: (m) il modello `CONSULTI_MODELLO_DETTATURA` —
  oggi **Sonnet 5** perche' e' sola forma su poche righe e si aspetta
  davanti allo schermo; con Opus 5 costerebbe due volte e mezzo per
  qualcosa che il collega rilegge comunque; (n) i termini del glossario e
  le sigle dettate (`glossario_dettatura.py`): quali mancano di quelle che
  dice davvero; (o) la frase nell'informativa privacy sul testo dettato
  (da far validare al legale) e VERSIONE_PRIVACY a `2026-09-12b`, che fa
  richiedere di nuovo il consenso; (p) se serve il microfono anche nella
  nota del filmato libero del tavolo di smistamento (oggi no: e' una riga
  corta dentro una pagina che si ricarica spesso).
  Limiti noti: su Firefox il microfono non c'e' (nessuna API), su iOS
  l'ascolto si interrompe a ogni pausa e riparte da solo, e la dettatura
  del browser passa comunque dai server del browser (Google per Chrome):
  e' una scelta del collega, non nostra, ma va detta.

- [2026-09-11] **F3 — Andre conferma le scelte della refertazione**
  (branch `feat/refertazione`, da provare su `runserver` con `seed_demo`):
  (a) blocco per tipo minimo — ECG solo rischio anestesiologico con le voci
  di VetCardio, Holter ed eco solo le tre caselle (`referti/blocchi.py`;
  per l'eco confermato da Andre il 13/09: niente stadio ACVIM ne' misure
  principali nel referto);
  (b) "non refertabile" chiude il caso SENZA prestazione, e l'email dice
  "non ti viene addebitato"; (c) testi delle email in
  `notifiche/templates/notifiche/*.txt` e frasi rapide in
  `consulti/motivi.py`; (d) tempo di risposta non dichiarato = 48 h; un
  caso urgente sempre 4 h, deciso l'11/09 (`regole.ore_risposta`). Fatto =
  scelte confermate o corrette, poi merge in `main`.
- [2026-09-11] **Catalogo eco: le ultime lacune** (D6). Il catalogo di
  Andre e' in `eco/catalogo/catalogo_eco.json` (27 righe, 25 obbligatorie,
  62 immagini collegate; `manage.py carica_catalogo_eco`). Mancano le
  immagini di riferimento di SUB_B e SUB_C, quelle di SUB_LVOT_* e D2_PVPA
  sono parziali (vedi `nota_riferimento`), e le `istruzioni` sono punti
  elenco incollati senza punteggiatura: da rileggere nel file.
  Andre (13/09): le immagini di riferimento le aggiorna lui, e qualche riga
  del catalogo potrebbe sparire. Niente lavoro sulle immagini finche' non
  arriva il set nuovo (compresa quella del CW transmitralico).

- [2026-09-12] **Iscrizione — Andre conferma le tre scelte del 12/09**
  (decise con lui a inizio sessione). (a) I dati di fatturazione si possono
  **saltare all'iscrizione** e si chiedono prima del primo invio (il blocco
  vuoto vale «dopo»; compilato a meta' da' errore subito). (b)
  L'approvazione resta **sul soggetto fiscale** — la clinica una volta, il
  libero professionista — quindi un collega di una clinica gia' approvata
  invia subito senza passare da Andre. (c) **Invito di un collega** dal
  profilo: link firmato che vale 14 giorni (`accounts/inviti.py`), la
  clinica la decide il link e i dati fiscali si ereditano. Aggiunte le due
  email che mancavano (al gestore a ogni iscrizione, al collega quando
  l'approvazione arriva: `EMAIL_GESTORE`, `notifiche/servizi.py`) e le
  pagine 400/403/404/500. Da confermare: (q) i testi delle due email nuove
  (`notifiche/templates/notifiche/iscrizione.txt` e `approvazione.txt`);
  (r) 14 giorni e' la durata giusta per un invito; (s) il link di invito sta
  bene nel profilo o vorrebbe generarlo lui dall'area di gestione.

- [2026-09-13] **Gestione — Andre la prova** (branch `feat/gestione`, da
  `feat/richiesta-guidata`; collaudo come `admin`). Fatto: «Da fare»
  (ritardi, urgenti, declinati fermi, iscrizioni, email non partite,
  assenti), «Casi» con scheda ed emergenze (affida ad altro esperto,
  annulla), «Iscrizioni», «Refertatori» con scheda completa, «Listino» con
  cambi programmati, «Prestazioni» del mese con CSV e stato della fattura;
  admin di Django da 25 a 16 voci, casi/referti/listino/prestazioni in sola
  lettura. Da confermare: (t) i testi delle tre email di emergenza
  (`caso_tolto`, `caso_spostato`, `caso_annullato`); (u) che al richiedente
  NON arrivi il motivo di uno spostamento; (v) che un caso declinato si
  possa affidare anche dalla Gestione senza aspettare il richiedente;
  (w) le sezioni in quest'ordine e con questi nomi.

- [2026-09-24] **Esame incompleto e riserva — Andre conferma all'uso**.
  Le proiezioni eco non bloccano piu' l'invio (avviso + presa d'atto);
  l'esperto puo' prendere in carico con riserva, chiedere integrazioni per
  email e il collega le carica sul caso gia' inviato. Da confermare: (x) i
  testi delle due email nuove (`integrazione_chiesta.txt`,
  `integrazione_arrivata.txt`); (y) se la riserva debba fermare il tempo di
  risposta (oggi NO: i tempi corrono lo stesso, altrimenti un caso resta
  appeso per sempre); (z) se un'eco senza nemmeno il referto PDF
  dell'ecografo debba poter partire (oggi no, e' l'unico blocco rimasto).

- [2026-09-24] **vetway-ui 0.4.2 e' in VetCardio solo al prossimo deploy**:
  il pacchetto ha i bersagli da dito nelle pagine di accesso (`.auth-link`
  piu' larga da toccare, `.auth-azioni` per le righe di link). VetWay ne
  beneficia senza modifiche ai suoi template, ma solo quando qualcuno fa un
  deploy di vetcardio. Se si vuole prima, va fatto li'.

## Prossimo

- [2026-09-12] **Un invito non si revoca**: e' una firma a tempo, non una
  riga nel database (`accounts/inviti.py` spiega perche'). Chi ha il link
  puo' iscriversi a quella clinica per 14 giorni, e non si sa chi ha
  invitato chi. Va bene con poche cliniche amiche; se un giorno serve
  revocare un invito, sapere chi l'ha accettato, o mandarlo per email dal
  portale invece di copiarlo a mano, quel modulo diventa un modello.

- [2026-09-12] **Con 3-4 esami veri, rilanciare `manage.py
  accuratezza_smistamento` e decidere**. Dal 12/09 ogni «Confermo lo
  smistamento» lascia una riga per file (EsitoSmistamento: proposta,
  confidenza, «sicuro», riga confermata, se l'umano ha corretto), quindi la
  misura si fa da sola mentre si lavora. Il comando vuole `--da` con la data
  del primo esame vero, per lasciare fuori il collaudo. Cosa si decide su
  quei numeri: la **soglia di «sicuro»** (oggi 0,85 — si guarda quanti
  «sicuro» sono stati spostati dal collega: sul banco erano zero in cinque
  giri con Opus 5) e il **modello** (Opus 5 ~$ 0,2 a esame contro Sonnet 5
  ~$ 0,13). Serve anche a sapere se l'ordine di acquisizione del protocollo
  lo rispettano davvero.

- [2026-09-12] **Banco di prova migliore**: oggi le 26 immagini vengono
  dalle stesse immagini di riferimento del catalogo, quindi per misurare
  gli esemplari visivi bisogna toglierli (leave-one-out) e il giudizio su
  di loro resta un limite inferiore. Con una manciata di esami veri e
  anonimi (o con le immagini di un ecografo diverso) si rimisura: se gli
  esemplari aiutano davvero, si riaccende
  `CONSULTI_SMISTAMENTO_ESEMPLARI`. Da rifare anche il confronto
  `--taglio 0` contro `--taglio 0.08` (quanto costa in accuratezza non
  mandare l'intestazione con il nome del paziente).
- [2026-11-05] **Archivio pazienti, da confermare al collaudo**: (aa) i
  doppioni (lo stesso cane scritto una volta con il cognome del
  proprietario e una volta senza) oggi restano due voci e nessuno li
  unisce: serve un «unisci» in Gestione, o basta sceglierne uno?
  (bb) l'eta' in anni non si precompila oltre i 6 mesi
  (`anagrafica.MESI_ETA_FRESCA`): giusto il limite? (cc) lo staff non ha
  una pagina dell'archivio in Gestione (nell'admin e' in sola lettura);
  (dd) l'esperto vede i referti firmati degli altri casi del paziente, ma
  NON i loro allegati: se serve guardare le immagini di marzo e' un'altra
  decisione.
- [2026-11-19] `recita_consulto`, cosa non recita ancora: l'**iscrizione**
  del collega (si parte da un account che esiste), il **declino** e il **non
  refertabile**, la **rettifica**, e i testi sono fissi (un `--ai` che
  faccia scrivere quesito e giudizio a Claude darebbe casi diversi a ogni
  giro, utile per riempire la staging). Da usare anche come prova di
  regressione a mano prima di ogni deploy: `recita_consulto --con-riserva`.
- [2026-09-11] Commenti con allegati sul caso (resto di F2).
- [2026-09-11] vetway-ui 0.3.0: portare nel pacchetto i componenti nati
  in `static/consulti/css/consulti.css` per F2 (`.passi`, `.schede-scelta`,
  `.zona-carica`, `.lista-controllo`, `.percorso-barra`), l'elenco filtrato
  (`.elenco-filtrato` + `static/consulti/js/elenco_filtrato.js`), una
  variante «testo» di `partials/_campo.html` senza il bordo da input (oggi
  `templates/_dato.html` + `.dato-*`) e una variabile del footer per
  togliere «Django + PostgreSQL»; poi il portale torna a usare gli include
  del pacchetto.
- [2026-09-11] Miniature dei filmati nel visore del refertatore: le produce
  il lavoro sullo smistamento; `consulti/elenco_file.py` ha gia' il campo
  `miniatura` per voce.
- [2026-09-11] Anche «Assente dal/al» nel profilo del refertatore e' un
  type="date": su Safari vuoto sembra compilato come la data di nascita.
  Stessa cura (testo gg/mm/aaaa) se ad Andre da' fastidio.
- [2026-09-11] Termini del servizio: dal 7/12/2026 l'urgenza non ha piu'
  supplemento ne' 4 ore (TC3-02), ma i termini (VERSIONE_TERMINI
  2026-09-02) dicono ancora «soggette al supplemento di listino». Cambiare
  il testo vuol dire una versione nuova da riaccettare: decide Andre, da
  far rileggere al legale con il resto.

- [2026-09-11] Misure ECG strutturate nel referto: quando il lettore SEIVA
  di VetCardio e' pronto, le sue voci entrano nel blocco ECG di
  `referti/blocchi.py` (e, se serve, in `referti/blocchi/_ecg.html`).

- [2026-09-08] vetway-ui e' su GitHub: scommentare la riga in
  `requirements.txt` (`@v0.2.0`) e semplificare `deploy.sh` (step 1b).
- [2026-09-08] Staging: record DNS `consulti.vetway.it` + INSTALLAZIONE.md
  sul server, collaudo con `seed_demo` per qualche giorno prima di aprire.
- [2026-09-08] Privacy e termini: bozze reali da far validare a un legale
  (oggi placeholder linkati dalle checkbox di registrazione).
- [2026-09-08] 2FA per i refertatori (F5).

## Un giorno

- F4 — Cruscotto prestazioni, stati di fatturazione da interfaccia, export
  mensile, dati fiscali dei refertatori che emettono in proprio.
- Gestionale fatture in casa (XML FatturaPA + PEC allo SDI): da validare col
  commercialista prima di scrivere codice.
- Storage S3 Hetzner (blocco predisposto in `prod.py`), monitoraggio, backup
  verificati (F5).
