# Audit TC3-00 — il codice rispetto a SPEC_teleconsulto_v3

5/12/2026, `main` = `f6bd029`. Sola lettura: nessun codice scritto. Le righe tra parentesi sono `file:riga` del momento.

## La tabella

| TC | C'e' gia' | Da modificare | Da fare |
|---|---|---|---|
| **01 Eco senza blocchi** | Le 3 proiezioni base non bloccano gia' (`regole.py:105`); caricamento di tutti i file insieme (`_zona_cartella.html`, `cartella.js`); trascinamento su una proiezione (`tavolo.js`, `_posto.html`); misura della durata con ffprobe; transcodifica MP4 + miniature | **Referto PDF dell'ecografo blocca** l'invio (`regole.py:97`): diventa slot facoltativo «PDF misure». **Presa d'atto obbligatoria** (`models.py:206`, checkbox `required` in `riepilogo.html:111`): via. **Avanti disabilitato** (`carica.html:199`) e **Invia disabilitato** (`riepilogo.html:119`): restano solo i blocchi amministrativi (approvazione, fatturazione). «Confermo lo smistamento» al posto di Avanti (`carica.html:190`): via. Smistamento AI ancora **acceso** (`settings/base.py:215`): spegnerlo. Testi «obbligatoria» → «suggerita». **Regola dei cicli** in `frase_durata_clip` e in 14 `istruzioni` del catalogo, `carica.js:177` e `cartella.js:222` dicono ancora 10 s: tutto a 3-4 s. Avviso durata: c'e' solo sopra il massimo e solo nella vista senza tavolo. **DICOM** in testi, `accept`, estensioni, regex JS, smistamento: via. «Da smistare» → «extra». | `ECO_CLIP_SECONDI_MIN`; avviso sotto i 3 s; **anteprime in loop** (`<video loop muted>`, oggi solo fotogramma JPEG); **«+ Aggiungi un'altra proiezione»** (oggi le 22 facoltative sono tutte righe sempre visibili; `ProiezioneCaricata.proiezione` FK non nulla → migrazione per «Altro») |
| **02 Nuovo caso** | Campi animale tutti presenti (nome, specie, razza, sesso, eta'/nascita, peso, cognome proprietario); archivio pazienti della clinica; dettatura su quesito, anamnesi, terapia; schede degli esperti con foto | **Ordine dei passi**: oggi paziente → tipo+esperto+testi → file → invio; la spec vuole tipo → animale → motivo/anamnesi → file. Cambia anche il momento in cui nasce la bozza (`views_percorso.py:190`). Etichetta del quesito: «Cosa vuoi sapere dal consulente». **Urgenza**: oggi supplemento di prezzo, risposta in 4 ore, solo esperti che accettano urgenze (`regole.py:150-211`, `prezzi.py:70`) → una spunta e basta. | **«Nessuna preferenza»** (oggi l'esperto e' obbligatorio: `forms.py:214`, `regole.py:139`; il campo nel modello e' gia' nullable). **Precompilazione da Vetway**: nessun aggancio, serve un contratto (il portale non importa da `cardio`). |
| **03 ECG/Holter solo PDF** | Referto Holter gia' slot unico; nessuna lettura dell'interpretazione automatica | ECG accetta piu' file e anche foto (`caricamento.py:111, 168`) → un PDF solo. Holter: togliere la zona del file grezzo. Tetto 20 MB per i PDF su **tutte e due** le strade (oggi con JS passa fino a 300 MB a pezzi). | Controllo «PDF leggibile», numero di pagine, anteprima pagina 1 (serve pypdf/pdftoppm) |
| **04 Dashboard collega** | Pill di stato con `stato_leggibile`; pulsante «Carica quello che serve» nella pagina del caso | «Nuova richiesta» → «Nuovo caso», grande in alto. `dettaglio.html:12` usa ancora `get_stato_display`. | Due liste «In attesa» / «Refertati di recente» (oggi una tabella unica); «Integrazione richiesta» con «+ Carica» **nella lista**; segnale **«Nuovo»** sui non letti (campo `letto_il`, migrazione) |
| **05 Iscrizione** | Tutti i campi tranne il CF personale; P.IVA con cifra di controllo (`fiscale.py:21`); PEC/SDI; Ordine (facoltativo); invito con link firmato | CF solo dentro il blocco fatturazione saltabile; indirizzo idem; «Intestatario» → «Ragione sociale» (zona fragile: non va in `CAMPI_FATTURAZIONE_DIGITATI`) | **Carattere di controllo del CF** (oggi solo la forma); **VIES**; **«Detta» sull'iscrizione**: l'endpoint di dettatura vuole il login e lavora su un campo solo → endpoint anonimo con limite per IP + prompt che estrae i campi |
| **06 Chat nel caso** | Modello `Commento` (`models.py:720`) **mai usato**; `Integrazione` con riserva, ricaricamento sullo stesso caso (`apre_al_caricamento`), «Ho caricato le integrazioni» + mail all'esperto | `Integrazione` diventa un messaggio speciale del filo; le mail che dicono «rispondi a questa email o telefona» vanno riscritte | Il filo di messaggi: view, template, letto/non letto, ordine misto con file e consulto |
| **07 Email** | Mail per integrazione chiesta, consulto pronto, caso arrivato; link al caso ovunque | **Nome dell'animale e tipo di esame nell'oggetto di tutte le mail** (`servizi.py:45`, `Richiesta.titolo`); paziente, quesito e motivi nei corpi di ~10 template; **PDF del consulto allegato alla mail** (`servizi.py:137`), anche per l'eco → avviso generico + link | Mail «nuovo messaggio» (arriva con la chat) |
| **08 Vista consulente** | Ordine urgenza → data (c'e' in mezzo «da decidere» prima di «in lavorazione»); visore clip/PDF; **tre campi separati gia' presenti**, con dettatura per campo e niente smistamento tra i campi; firma, versioni immutabili, rettifica; PDF di ECG/Holter | Nomi dei campi eco: oggi «Cosa si vede / Giudizio / Suggerimenti» → osservazioni / conclusioni / consigli (`lessico.py:73`; `_referto_firmato.html` e `referto_pdf.html` hanno nomi scritti a mano). **Il consulto eco genera, mostra e manda un PDF** (`referti/models.py:134, 161`, anteprima, «Scarica il PDF», mail, storico del paziente via PDF) → spento per l'eco, lo storico mostra il testo. Layout da 2 a 3 colonne. Stati: la mappa sotto. | Segnali «integrazione richiesta» e «messaggi nuovi» nella dashboard |
| **09 Consulenti** | Nome, foto, specializzazione, competenze per tipo; assenza con due date (`assente_dal/al`) | Assenza → interruttore «Non disponibile» | **Tempo medio di risposta calcolato** (oggi dichiarato a mano; i timestamp ci sono); **avviso all'admin dopo 24 h senza presa in carico** (il cron oggi rilascia e sollecita, ma solo verso l'esperto) |
| **10 Amministrazione** | Approvazione iscritti; pagina casi con stato, esperto, ritardo; riassegnazione e annullamento con motivo e audit; listino per tipo con validita' nel tempo | «Prestazioni del mese» non e' un elenco di incassi | **Sconto % con motivo per utente** (niente oggi, `prezzo_effettivo` non riceve il richiedente); coda «da assegnare» per «Nessuna preferenza» |
| **11 Pagamento** | Registro prestazioni immutabile alla firma, stati di fatturazione a mano, CSV | Termini: oggi «fattura dopo la prestazione» (`termini.html:25`) | Tutto Stripe: modello Pagamento, Checkout prima di `invia()`, webhook, chiavi, rimborso manuale. Da decidere se la Prestazione nasce all'invio o resta alla firma. |
| **Punti aperti** | Il codice legge gia' SMTP e chiave AI dall'ambiente: separarli da VetCardio e' solo un file sul server | Transcodifica in un thread daemon di gunicorn (`caricamento.py:378`); stati CARICATO/TRANSCODIFICATO/SCARTATO | Stato DA_CONVERTIRE + comando che converte e recupera + riga di cron; **oscuramento della fascia** con crop/drawbox (oggi c'e' un taglio solo sulle miniature per l'AI); pulizia di TC-0004 sul server |

## Stati: dagli attuali ai quattro della spec

| Oggi | Spec |
|---|---|
| BOZZA | — (prima dell'invio, resta) |
| INVIATA | nuovo |
| PRESA_IN_CARICO senza integrazione aperta | in lavorazione |
| PRESA_IN_CARICO con integrazione aperta (oggi solo ricavato) | integrazione richiesta |
| REFERTATA | refertato (per l'eco «Consulto emesso») |
| NON_REFERTABILE, DECLINATA, ANNULLATA | non previsti dalla spec |

## Bug trovato durante l'audit

**CORRETTO il 5/12/2026 (`3c8b574`).** **Il rilascio automatico tradisce le integrazioni.** `sorveglia_consulti` riporta a INVIATA ogni caso PRESA_IN_CARICO da piu' di 24 ore (`sorveglia_consulti.py:51`), anche quando l'esperto ha chiesto un'integrazione e aspetta i file del collega. Tornato INVIATA, `apre_al_caricamento` e' falso: il collega non puo' piu' caricare e l'integrazione resta aperta per sempre. Nessun test copre il caso. Si corregge da solo prima di tutto il resto (un filtro + un test).

## Decisioni che servono ad Andre

1. **Stati NON_REFERTABILE, DECLINATA, ANNULLATA**: si tengono? (Proposta: si', ANNULLATA serve alla Gestione; declino e «non refertabile» diventano rari se un caso incompleto si rimanda con l'integrazione.)
2. **«Integrazione richiesta»**: stato vero nel modello o ricavato? (Proposta: ricavato. Uno stato vero vuol dire transizioni nuove e test per ognuna, per lo stesso risultato visibile.)
3. **Urgenza**: togliere davvero supplemento, 4 ore e filtro sugli esperti? Il listino ha un supplemento di urgenza e ci sono test dedicati.
4. **Dettatura «come Vetway»**: in `vetway-ui` non c'e' un componente di dettatura; il portale ha il suo, VetCardio un altro (`voice_input.js`). Quale diventa quello condiviso?
5. **Precompilazione da Vetway**: con che meccanismo (link con i dati firmati, API)? Per ora si puo' rimandare.
6. **Pagamento**: la Prestazione nasce all'invio (quando si paga) o resta alla firma?
7. **CF della persona** obbligatorio all'iscrizione, fuori dal blocco fatturazione?

## Ordine proposto

1. Bug del rilascio (piccolo, chiuso). **Fatto.**
2. TC3-01 «togliere»: blocchi, presa d'atto, cicli → 3-4 s, DICOM, smistamento AI spento. **Fatto il 5/12/2026, branch `feat/eco-senza-blocchi`.**
3. TC3-07 email generiche e niente PDF eco (TC3-08): tocca la privacy, va prima dei colleghi veri. **Fatto il 5/12/2026, branch `feat/mail-generiche`** (resta la mail «nuovo messaggio», che arriva con la chat).
4. Transcodifica fuori dal thread + recupero + oscuramento della fascia. **Fatto il 5/12/2026, branch `feat/conversione-in-coda`** (fascia a 0,10, misurata sul Mindray M9CV).
5. TC3-01 «aggiungere» (loop, «+ proiezione», extra), TC3-02 ordine e «Nessuna preferenza», TC3-03 PDF. **TC3-01 «aggiungere» fatto il 5/12/2026, branch `feat/passo3-aggiungi-proiezione`** «+ Chiedi un'altra proiezione» lato consulente fatto lo stesso giorno, branch `feat/chiedi-proiezione`. **TC3-02 fatto il 7/12/2026, branch `feat/nuovo-caso-ordine`**: ordine e urgenza solo segnale; «Nessuna preferenza» rimandata a TC3-10 (Andre). **TC3-03 fatto il 7/12/2026, branch `feat/ecg-holter-pdf`**: ECG un solo PDF; Holter referto PDF + file grezzo facoltativo (Andre).
6. Chat (TC3-06) e dashboard (TC3-04, TC3-08). **TC3-04 fatto il 7/12/2026, branch `feat/dashboard-collega`** (il segnale «messaggi nuovi» arriva con la chat). **TC3-06 fatto il 7/12/2026, branch `feat/chat-caso`**: filo con messaggi, integrazioni e fatti; email per messaggio senza testo; «messaggi nuovi» negli elenchi. **TC3-08 fatto il 7/12/2026, branch `feat/vista-consulente`**: tre colonne, campi eco rinominati, ordine urgenza → data, quattro stati.
7. Iscrizione (TC3-05), consulenti (TC3-09), amministrazione (TC3-10). **TC3-05 fatto il 7/12/2026, branch `feat/iscrizione`**: solo veterinari; fattura obbligatoria per il libero professionista, non per la struttura nuova; carattere di controllo del CF; VIES acceso; «Detta i tuoi dati» pronto ma spento finche' la privacy non lo copre (punto 7 qui sopra: il CF della persona resta nel blocco fatturazione). **TC3-09 fatto il 7/12/2026, branch `feat/consulenti`**: tempo solo calcolato (mediana 90 giorni, da 5 casi), 48 ore per tutti; interruttore + assenza dal/al che non finisce da sola (promemoria); avviso al gestore a 24 ore senza presa in carico.
8. Pagamento (TC3-11), sprint a parte.

## Da aggiornare insieme al codice

`CLAUDE.md` del portale dice ancora «25 obbligatorie», «clip di 5-10 s», presa d'atto e urgenze a 4 ore. Test che verificano le regole da togliere: `consulti/tests_percorso.py`, `tests.py`, `tests_integrazioni.py`, `tests_urgenze.py`, `tests_smistamento.py`, `eco/tests.py:123`, `eco/tests_smistamento.py`, `core/tests.py`, `referti/tests_refertazione.py`, `referti/tests_elenco_file.py`.
