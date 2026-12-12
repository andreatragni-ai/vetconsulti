"""
Le parole seguono il tipo di esame (deciso con Andre il 29 e 30/11/2026).

Per l'**ECG e l'Holter** l'esperto legge il tracciato intero e quello che
firma e' un **referto**: lui e' il *refertatore*, il caso chiuso e'
«Refertato», l'email dice «Referto pronto». Per l'**eco** guarda tre
filmati e le misure prese da un altro, e quello che firma e' un
**consulto**: lui e' il *consulente*, il caso e' «Consulto emesso», il PDF
dice in testa che e' un parere su materiale altrui, perche' il referto
dell'esame resta del collega che lo ha eseguito.

Il PDF lo hanno tutti e due (12/12/2026, Andre: anche il consulto eco; dal
5/12 al 12/12 l'eco si leggeva solo in pagina, e `con_pdf` resta per quel
caso). Cambia la testata: il referto di ECG e Holter e' dell'esperto, il
consulto eco mette consulente e richiedente alla pari (`due_parti`).

Dove il tipo non c'e' o ce ne sono tanti insieme (navbar, Gestione, gli
elenchi misti, l'iscrizione) la parola e' **esperto**, neutra.

Un posto solo decide le parole: pagine, email, PDF, messaggi e racconto
dell'audit chiedono a `richiesta.lessico` (consulti/models.py) e non le
scrivono a mano. Nomi di modelli, URL e stati nel database restano quelli
di sempre (`Referto`, `referti:`, `REFERTATA`): sono codice, non testo.
"""

from dataclasses import dataclass

from core.tipi import TipoEsame


@dataclass(frozen=True)
class Lessico:
    documento: str          # «referto» / «consulto»
    titolo: str             # la scheda e il PDF: «Referto» / «Consulto cardiologico»
    ruolo: str              # «refertatore» / «consulente»
    emesso: str             # lo stato REFERTATA letto da una persona
    non_possibile: str      # lo stato NON_REFERTABILE
    pronto: str             # oggetto dell'email al richiedente
    rettificato: str
    titolo_pdf: str
    natura_pdf: str         # la riga sotto il titolo del PDF ('' se non serve)
    chiudi_senza: str       # il bottone che chiude senza documento
    non_si_puo: str         # il titolo del dettaglio che lo apre
    verbo_dare: str         # «refertare» / «dare il consulto»
    non_puo_dare: str       # «<esperto> non ... con il materiale inviato»
    caselle: tuple          # etichette di descrizione, conclusioni, raccomandazioni
    con_pdf: bool = True    # il documento firmato diventa anche un PDF
    due_parti: bool = False  # in testa al PDF consulente e richiedente alla pari (eco)

    @property
    def Documento(self):
        return self.documento.capitalize()

    @property
    def Ruolo(self):
        return self.ruolo.capitalize()


REFERTO = Lessico(
    documento='referto', titolo='Referto', ruolo='refertatore',
    emesso='Refertato', non_possibile='Non refertabile',
    pronto='Referto pronto', rettificato='Referto rettificato',
    titolo_pdf='Referto di teleconsulto', natura_pdf='',
    chiudi_senza='Segna come non refertabile', non_si_puo="Il caso non e' refertabile",
    verbo_dare='refertare',
    non_puo_dare="non e' in grado di refertare il caso con il materiale inviato",
    caselle=('Descrizione', 'Conclusioni', 'Raccomandazioni'),
)

CONSULTO = Lessico(
    documento='consulto', titolo='Consulto cardiologico', ruolo='consulente',
    emesso='Consulto emesso', non_possibile='Consulto non possibile',
    pronto='Consulto pronto', rettificato='Consulto rettificato',
    titolo_pdf='Consulto cardiologico',
    natura_pdf="Parere su materiale fornito dal medico richiedente, che resta titolare dell'esame e del suo referto.",
    chiudi_senza='Chiudi senza consulto',
    non_si_puo="Su questo materiale non si puo' dare un consulto",
    verbo_dare='dare il consulto',
    non_puo_dare="non puo' dare un consulto con il materiale inviato",
    # TC3-08 (7/12/2026): osservazioni / conclusioni / consigli, come nella spec.
    caselle=('Osservazioni', 'Conclusioni', 'Consigli (terapia, ulteriori indagini)'),
    due_parti=True,
)

# La parola neutra, dove il tipo non c'e'.
ESPERTO = 'esperto'


def per_tipo(tipo_esame):
    """Il lessico di un tipo di esame; per un tipo sconosciuto (o None) quello
    del referto, che e' il piu' prudente."""
    return CONSULTO if tipo_esame == TipoEsame.ECO else REFERTO
