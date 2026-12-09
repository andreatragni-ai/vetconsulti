# Video per Paolo: VetWay Consulti passo passo

Un filmato di 12-15 minuti, registrato con OBS sul portale **in locale**, che
mostra il giro completo di un consulto eco: la collega lo chiede, la
consulente lo prende in carico e risponde, la collega legge la risposta, e
alla fine l'amministratore che tiene le fila.

Si registra a **capitoli separati** (un file per capitolo): se un passo va
storto si rifa' solo quel capitolo. Alla fine si uniscono (vedi «Dopo»).

| Cap. | Chi | Cosa | Durata |
|---|---|---|---|
| 0 | — | Titolo e due parole di introduzione | 0:30 |
| 1 | Giulia Bianchi, collega | Nuovo caso eco: paziente, quesito, consulente, file, invio | 4 min |
| 2 | Laura Monti, consulente | Casi ricevuti, visore, presa in carico, consulto, firma | 4 min |
| 3 | Giulia Bianchi | La risposta arriva: «Nuovo», lettura, messaggi | 1 min |
| 4 | Amministratore | Da fare, Da assegnare, Casi, Iscrizioni, Iscritti, Esperti, Listino, Prestazioni | 4 min |
| 5 | — | Chiusura: cosa manca e cosa chiedo a Paolo | 0:30 |

Perche' in locale e non sullo staging: si riparte da zero a ogni ripresa con
`prepara.sh`, i dati sono tutti inventati e nessuna email parte davvero.

---

## Una volta sola, prima della prima ripresa

### I file dell'esame
Prepara una cartella `~/Desktop/Demo Paolo` con un'eco **anonima** dal tuo
ecografo (esportazione senza dati del cliente):

- `misure.pdf`: il PDF delle misure dell'ecografo;
- `1_asse_lungo.mp4`, `2_asse_corto.mp4`, `3_apicale_4c.mp4`: le tre clip
  B-mode di base, **3-4 secondi** ciascuna (fuori intervallo il portale
  avvisa, e nel video sembrerebbe un errore);
- facoltativo `4_color_mitrale.mp4`, per mostrare «Aggiungi un'altra proiezione».

Controlla di nuovo che nessun fotogramma porti il nome del cliente: il
portale copre di nero la fascia alta, ma nel video si vede anche
l'anteprima prima della conversione.

### Il browser: tre finestre, una per persona
Il trucco per non perdere tempo con login e logout: **tre profili di
Chrome** (in alto a destra › Aggiungi profilo), chiamati *Collega*,
*Consulente*, *Admin*, ognuno gia' entrato col suo utente.

| Profilo | Utente | Chi e' nel video |
|---|---|---|
| Collega | `gbianchi` | Giulia Bianchi, Ambulatorio San Rocco |
| Consulente | `lmonti` | Dott.ssa Laura Monti, ecocardiografia |
| Admin | `admin` | tu, gestore del portale |

Le password sono quelle di `seed_demo` (CLAUDE.md del portale, «Avvio e
collaudo»). In ogni profilo:
- zoom **125%** (Cmd +): Paolo deve leggere le scritte nel video;
- barra dei preferiti nascosta (Cmd Shift B), nessuna estensione visibile;
- finestra a tutto schermo (Ctrl Cmd F), cosi' l'indirizzo `localhost` sparisce.

### Il Mac
- **Non disturbare** acceso (niente notifiche nel video).
- Dock nascosto automaticamente.
- Chiudi Mail, Messaggi, WhatsApp: niente che possa comparire.
- Sfondo neutro.

### OBS (gia' installato)
1. **Impostazioni › Video**: risoluzione di base e di uscita **1920x1080**,
   **30 fps**.
2. **Impostazioni › Uscita** (modalita' Semplice va bene):
   - percorso: `~/Movies/Demo Paolo`;
   - qualita': «Alta qualita', file di medie dimensioni»;
   - formato: **MP4 ibrido** (se non c'e', MKV e poi File › Remux in MP4);
   - codificatore: **Apple VT H264 hardware**.
3. **Impostazioni › Audio**: microfono = quello che usi (cuffie con
   microfono meglio di quello del Mac). Sul microfono, Filtri:
   *Soppressione del rumore* (RNNoise), *Compressore*, *Limitatore* a -1 dB.
4. **Scene**:
   - `Titolo`: sfondo VetWay (o colore pieno) + testo «VetWay Consulti — il
     giro di un consulto» + eventuale webcam grande;
   - `Schermo`: fonte *Cattura schermo macOS* (schermo intero) adattata a
     1920x1080;
   - `Schermo + io` (facoltativa): come `Schermo` con la webcam piccola in
     basso a destra, dove il portale non ha pulsanti.
5. **Impostazioni › Tasti rapidi**: Avvia/Ferma registrazione = `Ctrl Alt R`,
   scene `Ctrl Alt 1/2/3`. Cosi' non si vede il clic su OBS.
6. Prova di 20 secondi: parla, clicca, riguarda il file. Si legge? Si sente?
   Il puntatore si vede? (Se serve, Impostazioni di sistema ›
   Accessibilita' › Display › Puntatore: dimensione un poco piu' grande.)

---

## Passo 0: prima di OGNI ripresa (2 minuti)

Tre finestre del Terminale, **fuori dallo schermo registrato** (stampano
le email dimostrative, che non devono finire nel video):

```bash
cd ~/progetti/vetconsulti && ./docs/demo_video/prepara.sh
```

```bash
cd ~/progetti/vetconsulti && DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib venv/bin/python manage.py runserver 127.0.0.1:8770
```

```bash
cd ~/progetti/vetconsulti && while true; do PYTHONPATH=. venv/bin/python manage.py converti_clip -v0; sleep 10; done
```

La terza converte le clip ogni 10 secondi, come fa il cron sul server ogni
minuto: senza, la consulente non le vedrebbe.

`prepara.sh` rimette tutto com'era: database da capo (il vecchio va da
parte), i due casi dimostrativi gia' inviati, un consulto eco gia' firmato
(TC-2026-0003, serve per «Prestazioni») e un ECG urgente di Marco Rossi con
«Nessuna preferenza» (TC-2026-0004, per «Da assegnare»), piu' Chiara Neri
in attesa di approvazione (per «Iscrizioni»). **Il caso che crei
nel video sara' TC-2026-0005.**

Dopo `prepara.sh` le sessioni dei tre profili restano valide? No: il
database e' nuovo. Rientra nei tre profili (`http://localhost:8770`).

---

## Capitolo 0 · Titolo (scena `Titolo`)

> «Ciao Paolo. Visto che non riusciamo a vederci, ti mostro il portale di
> teleconsulto in un giro completo: una collega chiede un consulto eco,
> una consulente risponde, e alla fine ti faccio vedere come lo gestisco io
> da amministratore. Tutti i dati che vedi sono inventati.»

---

## Capitolo 1 · La collega chiede un consulto (profilo *Collega*)

Parti da **I miei casi**.

1. **I miei casi.**
   > «Questa e' la pagina della collega: in alto i casi che aspettano
   > risposta, sotto quelli chiusi di recente. Le risposte non ancora
   > aperte hanno l'etichetta "Nuovo".»
2. Clic su **Nuovo caso**. Passo 1 di 4: scegli **Ecocardiografia**, poi il
   paziente: *Nome* «Birba», *Gatto*, razza «Europeo», *Sesso*, *Peso* 4,8,
   *Eta'* 9, *Cognome del proprietario* «Verdi». **Avanti**.
   > «Prima cosa: che esame mandi e chi e' il paziente. Se la clinica ha gia'
   > mandato quel paziente, l'anagrafica si precompila; il peso no, apposta,
   > perche' cambia.»
3. Passo 2 · **Motivo del consulto**. In *Cosa vuoi sapere dal consulente*
   scrivi (o usa **Detta**, se vuoi mostrare la dettatura):
   «Soffio sistolico 3/6 apicale sinistro di recente riscontro, gatta
   asintomatica: cardiomiopatia? Serve terapia prima di una sedazione?».
   *Anamnesi* e *Terapia* facoltative. Lascia **Urgente** spento.
   > «Il quesito e' l'unica cosa obbligatoria. Urgente e' solo un segnale:
   > il caso va in cima alla lista del consulente, non costa di piu'.»
4. Sotto, **A quale consulente**: indica le due schede.
   > «Qui sceglie il consulente. Ognuno ha il suo prezzo, IVA inclusa, e il
   > tempo tipico di risposta, che il portale calcola dai casi veri: per
   > ora dice "Nuovo sul portale" perche' servono almeno 5 consulti. Se non
   > ha preferenze, sceglie "Nessuna preferenza": paga il listino e il caso
   > lo affido io.»

   Scegli **Dott.ssa Laura Monti** › **Avanti**.
5. Passo 3 · **Carica l'esame**.
   > «Per l'eco il portale suggerisce le tre proiezioni di base e il PDF
   > delle misure, con l'immagine di riferimento di cosa intendiamo. Niente
   > blocca l'invio: se manca qualcosa, avvisa e basta.»

   - Trascina `misure.pdf` su **PDF misure dell'ecografo**.
   - Trascina ogni clip sulla sua riga delle **Proiezioni** (asse lungo,
     asse corto, apicale 4 camere): accanto c'e' l'immagine di riferimento.
   - Facoltativo: **Aggiungi un'altra proiezione** › scegli
     «Flusso transmitralico…» o un'altra › carica `4_color_mitrale.mp4`.
   > «Le clip vanno da 3 a 4 secondi. Il portale le converte in un formato
   > leggero e copre di nero la fascia in alto, dove l'ecografo stampa i
   > dati del cliente.»

   Il contatore in alto passa a **4 di 4 di base**. **Avanti**.
6. Passo 4 · **Controlla e invia**: riepilogo, prezzo, **Invia a Dott.ssa
   Laura Monti**.
   > «Ultimo controllo e invio. Alla consulente arriva un'email che dice
   > solo il codice del caso: niente nome del paziente, niente dati
   > clinici, per riservatezza.»
7. Torni su **I miei casi**: TC-2026-0005 e' **in attesa**.

**Ferma la registrazione.**

---

## Capitolo 2 · La consulente risponde (profilo *Consulente*)

1. **Casi ricevuti** (ricarica la pagina).
   > «Questa e' la pagina del consulente. In alto l'interruttore
   > "Disponibile": se vado in ferie metto "Programma un'assenza" con dal e
   > al, e in quei giorni nessuno puo' scegliermi.»

   Indica la tabella **Da lavorare**: TC-2026-0005, Birba, con **Risposta
   entro** (48 ore).
2. Apri **Birba**. A sinistra il paziente e il quesito, al centro il
   **visore**, a destra la **Decisione**.
   - Clicca sulle tre clip: girano nel browser, la fascia alta e' nera.
   - Apri il PDF delle misure.
   > «Tutto il materiale in una pagina. Qui sopra c'e' anche "Chiedi
   > un'altra proiezione": se mi manca un'immagine la chiedo alla collega e
   > il caso riparte quando l'ha caricata.»
3. **Decisione** › **Prendi in carico**.
   > «Prendo in carico. Le alternative sono "Prendi in carico con riserva",
   > se l'esame non basta e voglio un'integrazione, oppure "Declina il
   > caso" con un motivo: allora la collega sceglie un altro consulente.»
4. Compare il consulto. Compila le tre caselle:
   - **Osservazioni**: «Ipertrofia concentrica del ventricolo sinistro,
     setto in diastole 6,8 mm; atrio sinistro lievemente dilatato
     (LA/Ao 1,7). SAM della mitrale con ostruzione dinamica del LVOT.»
   - **Conclusioni**: «Cardiomiopatia ipertrofica ostruttiva, stadio B2.»
   - **Consigli (terapia, ulteriori indagini)**: «Atenololo 6,25 mg BID.
     Sedazione con cautela, evitare ketamina. Controllo eco tra 6 mesi.»
   > «Osservazioni, conclusioni, consigli. La bozza si salva da sola ogni
   > 30 secondi.»
5. **Firma** › conferma **Si', firma**.
   > «Firmo: il caso si chiude, la collega riceve l'avviso. Per l'eco non
   > c'e' un PDF: il consulto si legge sul portale. Se dopo devo
   > correggere, faccio una rettifica e le versioni precedenti restano.»
6. Torni su **Casi ricevuti**: Birba e' in **Chiusi di recente**.

**Ferma la registrazione.**

### Variante con integrazione (+3 minuti, facoltativa)
Al punto 3 scegli **Prendi in carico con riserva**, spunta «Apicale 4
camere — color Doppler» e scrivi «Mi serve il color sull'apicale 4 camere
per valutare il rigurgito». Poi nel profilo *Collega*: apri il caso,
carica la clip richiesta, **Ho caricato le integrazioni**. Torni alla
consulente e riprendi dal punto 4.

---

## Capitolo 3 · La risposta arriva (profilo *Collega*)

1. **I miei casi** (ricarica): Birba e' in **Refertati di recente** con
   **Nuovo**.
2. Apri il caso: il consulto con le tre parti, firmato dalla Dott.ssa Monti.
3. Facoltativo: in **Messaggi** scrivi «Grazie! Inizio l'atenololo da
   domani.» › **Invia**.
   > «Collega e consulente si scrivono nel filo del caso: messaggi,
   > integrazioni e passaggi del caso stanno nello stesso posto.»

**Ferma la registrazione.**

---

## Capitolo 4 · L'amministratore (profilo *Admin*)

Parti da **Gestione › Da fare**.

1. **Da fare**.
   > «Questa e' la mia scrivania: mi dice solo cosa richiede un intervento.»

   Riquadro **Da assegnare**: Rocky, ECG urgente di Marco Rossi, mandato
   con «Nessuna preferenza». Scegli **Dott. Roberto Ferrari** nel menu ›
   **Affida**.
   > «Chi non sceglie il consulente finisce qui: lo affido io, al
   > consulente arriva l'email e da quel momento partono le 48 ore. Il
   > collega paga il listino comunque.»

   Indica anche gli altri riquadri: casi fermi da 24 ore, in ritardo,
   declinati.
   > «Se un caso resta 24 ore senza che nessuno lo prenda in carico, mi
   > arriva un'email e lo vedo qui: posso spostarlo a un altro consulente.»
2. **Casi**: l'elenco di tutti i casi inviati. Apri **Birba (TC-2026-0005)**:
   la storia completa del caso, chi ha fatto cosa e quando, e le email
   partite.
3. **Iscrizioni**: Chiara Neri, libera professionista, aspetta. **Approva**.
   > «Chi si iscrive non puo' inviare finche' non lo approvo. Si iscrivono
   > solo medici veterinari; la partita IVA la controlla il registro europeo
   > VIES e compila da solo ragione sociale e indirizzo.»
4. **Iscritti**: su **Marco Rossi** scrivi **20** e «studente» › **Salva**.
   > «Lo sconto e' per persona, con il motivo. Da adesso vede i prezzi gia'
   > scontati; i consulti gia' firmati restano al prezzo di allora.»
5. **Esperti**: apri **Laura Monti**: competenze, prezzo personale, chi
   emette la fattura, disponibilita'.
6. **Listino**: le voci per ECG, Holter, eco, con le date di validita'.
7. **Prestazioni**: il consulto di TC-2026-0003 e quello appena firmato,
   con importo, consulente e stato della fatturazione; **Scarica CSV**.
   > «Ogni consulto firmato diventa una prestazione da fatturare. Come e
   > quando si paga lo stiamo ancora decidendo: il pagamento online arriva
   > dopo.»

**Ferma la registrazione.**

---

## Capitolo 5 · Chiusura (scena `Titolo` o `Schermo + io`)

> «Questo e' il giro completo. Da fare: il pagamento, e i testi legali con
> la societa'. A te chiederei [scegli: di fare il consulente per l'ECG e
> l'Holter / di provarlo come collega con un tuo caso / un parere su cosa
> manca]. Fammi sapere.»

---

## Dopo

- **Unire i capitoli**: in QuickTime (apri il primo, poi trascina gli altri
  in coda, Modifica › Aggiungi clip alla fine) o in iMovie. Oppure chiedimelo
  e li unisco con ffmpeg.
- **Peso**: 15 minuti a 1080p sono circa 400-800 MB. Per mandarlo: un link
  di Google Drive o WeTransfer, non l'allegato email.
- **Ripasso finale**: guarda il video per intero prima di mandarlo,
  cercando nomi veri, notifiche, la barra degli indirizzi, il Terminale.

## Se qualcosa va storto durante una ripresa

| Cosa vedi | Cosa fai |
|---|---|
| La consulente non vede le clip («in conversione») | La finestra del ciclo `converti_clip` e' aperta? Aspetta 10 s e ricarica. |
| «Pagina non trovata» in un profilo | Dopo `prepara.sh` le sessioni non valgono piu': rientra. |
| Il caso nuovo non e' TC-2026-0005 | Hai fatto una prova senza rilanciare `prepara.sh`: rilancialo. |
| La clip ha l'avviso «Piu' corta di 3 secondi» | Usa clip da 3-4 s, oppure dillo a voce («il portale avvisa, ma si invia lo stesso»). |
