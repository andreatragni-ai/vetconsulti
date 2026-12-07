import re
from decimal import Decimal

from django import forms

from django.urls import reverse

from accounts.models import Refertatore
from core.tipi import TipoEsame
from . import anagrafica, razze
from .nomi import maiuscole_nome
from .models import Paziente, Richiesta, Sesso, Specie


def _bootstrap(form):
    for campo in form.fields.values():
        w = campo.widget
        # CheckboxSelectMultiple e RadioSelect NON discendono da Select:
        # senza questo ramo prendevano form-control e le caselle sparivano.
        if isinstance(w, (forms.CheckboxInput, forms.CheckboxSelectMultiple, forms.RadioSelect)):
            w.attrs.setdefault('class', 'form-check-input')
        elif isinstance(w, (forms.Select, forms.SelectMultiple)):
            w.attrs.setdefault('class', 'form-select')
        else:
            w.attrs.setdefault('class', 'form-control')


# ── Richiesta guidata: passo 1 (paziente) e passo 2 (esame ed esperto) ──────
# I form sono senza prefisso: un form per pagina. Il prefisso 'r' del vecchio
# form unico e' quello che faceva leggere sempre ECG come tipo di esame.

ETA_IN_ANNI = re.compile(r'^\s*(\d{1,2})\s*ann[oi]\s*$')

# Data di nascita scritta a mano: il campo e' di TESTO, non type="date",
# perche' Safari (Mac e iPad) mostra la data di oggi in grigio nel campo
# data vuoto e sembra gia' compilato. Si accettano 15/03/2019, 15-3-2019,
# 15.03.19, 15032019 e il formato ISO (2019-03-15: dati in sessione di
# prima e test). Il JS del passo 1 aggiunge le barre mentre si scrive.
FORMATI_DATA = ['%d/%m/%Y', '%d/%m/%y', '%d-%m-%Y', '%d-%m-%y', '%d.%m.%Y', '%d.%m.%y', '%d%m%Y', '%Y-%m-%d']


def _eta_testo(anni):
    return '1 anno' if anni == 1 else f'{anni} anni'


class PazienteForm(forms.ModelForm):
    """Solo nome, specie e sesso sono obbligatori. L'eta' si da' come data di
    nascita oppure come anni (in `eta_testo`, «8 anni»), non entrambe. La
    razza si sceglie dall'elenco della specie (consulti/razze.py) scrivendo
    per filtrare; una razza fuori elenco si accetta com'e'. Nome e cognome
    del proprietario prendono le maiuscole (consulti/nomi.py).

    Dal 05/11/2026 il form conosce l'archivio pazienti: mentre si scrive il
    nome, htmx propone chi c'e' gia' (`consulti:archivio`), e `archivio`
    tiene l'id della voce scelta per tutto il percorso, anche attraverso la
    sessione del passo 2. Serve `richiedente` per sapere di quale archivio
    si parla; senza, il form funziona come prima e non propone nulla."""

    # Gli elenchi per il JS del campo razza: {{ form.elenchi_razze|json_script:... }}.
    elenchi_razze = razze.RAZZE

    # Un IntegerField e non un ModelChoiceField: una voce cancellata o di
    # un'altra clinica non deve diventare un errore in faccia a chi compila,
    # ma un paziente nuovo (clean_archivio).
    archivio = forms.IntegerField(required=False, widget=forms.HiddenInput)

    specie = forms.ChoiceField(
        label='Specie', choices=Specie.choices, widget=forms.RadioSelect,
        error_messages={'required': 'Scegli la specie.', 'invalid_choice': 'Il portale referta cani e gatti: '
                                                                             'scegli una delle due specie.'})
    sesso = forms.ChoiceField(
        label='Sesso', choices=[('', 'Scegli...')] + list(Sesso.choices),
        error_messages={'required': 'Scegli il sesso (anche «Non noto»).'})
    eta_anni = forms.IntegerField(
        label='Eta\' in anni', required=False, min_value=0, max_value=40,
        widget=forms.NumberInput(attrs={'inputmode': 'numeric'}))
    data_nascita = forms.DateField(
        label='Data di nascita', required=False, input_formats=FORMATI_DATA,
        error_messages={'invalid': 'Scrivi la data come giorno/mese/anno, es. 15/03/2019.'},
        widget=forms.DateInput(format='%d/%m/%Y', attrs={
            'placeholder': 'gg/mm/aaaa', 'inputmode': 'numeric', 'autocomplete': 'off', 'maxlength': '10',
            'data-data-a-mano': ''}))
    peso_kg = forms.DecimalField(
        label='Peso (kg)', required=False, max_digits=5, decimal_places=2, min_value=Decimal('0.01'),
        localize=True, widget=forms.TextInput(attrs={'inputmode': 'decimal', 'placeholder': 'es. 12,5'}))

    class Meta:
        model = Paziente
        fields = ['nome', 'specie', 'razza', 'sesso', 'data_nascita', 'peso_kg', 'cognome_proprietario']
        labels = {
            'nome': 'Nome del paziente',
            'razza': 'Razza',
            'cognome_proprietario': 'Cognome del proprietario',
        }
        help_texts = {
            'cognome_proprietario': 'Basta il cognome: serve a te e al collega per riconoscere il caso, '
                                    'senza portare sul portale i dati del cliente.',
        }
        widgets = {
            # autocapitalize: la tastiera di iPhone e iPad parte gia' con la maiuscola.
            'nome': forms.TextInput(attrs={'autocomplete': 'off', 'autocapitalize': 'words'}),
            'cognome_proprietario': forms.TextInput(attrs={'autocapitalize': 'words'}),
            # Combobox ARIA 1.2 (static/consulti/js/elenco_filtrato.js): l'elenco
            # e' quello della specie scelta, id dei dati e dei radio qui.
            'razza': forms.TextInput(attrs={
                'autocomplete': 'off', 'spellcheck': 'false', 'role': 'combobox', 'aria-autocomplete': 'list',
                'aria-expanded': 'false', 'aria-controls': 'razza-elenco', 'data-elenco-filtrato': 'razze-per-specie',
                'data-chiave-da': 'specie', 'data-avviso': 'razza-avviso'}),
        }
        error_messages = {'nome': {'required': 'Scrivi il nome del paziente.'}}

    def __init__(self, *args, richiedente=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.richiedente = richiedente
        _bootstrap(self)
        self.fields['specie'].widget.attrs['class'] = 'btn-check'
        self.fields['nome'].widget.attrs['autofocus'] = True
        if self.instance and self.instance.pk and not self.is_bound:
            corrisponde = ETA_IN_ANNI.match(self.instance.eta_testo or '')
            if corrisponde:
                self.initial['eta_anni'] = int(corrisponde.group(1))
            self.initial.setdefault('archivio', self.instance.archivio_id)
        if richiedente is not None and anagrafica.archivio_di(richiedente).exists():
            self._proponi_archivio()

    def _proponi_archivio(self):
        """Il campo nome chiede al portale, mentre si scrive, chi c'e' gia'
        in archivio; le proposte finiscono in #archivio-proposte (il
        frammento consulti/percorso/_archivio.html). Niente JS nostro: e'
        htmx, come le schede degli esperti del passo 2."""
        url = reverse('consulti:archivio')
        caso = getattr(self.instance, 'richiesta_id', None)
        self.fields['nome'].help_text = (
            'Se l\'hai gia\' visto, te lo proponiamo mentre scrivi: i dati si ricopiano da soli.')
        self.fields['nome'].widget.attrs.update({
            'hx-get': f'{url}?caso={caso}' if caso else url,
            # `input` e non `keyup`: cosi' le proposte arrivano anche quando
            # il nome e' incollato o messo dal riempimento automatico.
            'hx-trigger': 'input changed delay:400',
            'hx-params': 'nome',
            'hx-target': '#archivio-proposte',
            'hx-swap': 'innerHTML',
        })

    @classmethod
    def iniziale_da_archivio(cls, voce):
        """I valori con cui precompilare il passo 1 da una voce d'archivio,
        come stringhe (gli stessi che viaggiano in sessione).

        Il **peso non c'e'**: va scritto ogni volta, perche' e' il
        denominatore degli indici del referto. L'eta' in anni c'e' solo se
        e' ancora fresca (`anagrafica.MESI_ETA_FRESCA`): quella di due anni
        fa sarebbe una bugia, e la pagina preferisce chiederla."""
        iniziale = {'archivio': str(voce.pk), 'nome': voce.nome, 'specie': voce.specie,
                    'razza': voce.razza, 'sesso': voce.sesso,
                    'cognome_proprietario': voce.cognome_proprietario}
        if voce.data_nascita:
            iniziale['data_nascita'] = voce.data_nascita.strftime('%d/%m/%Y')
        elif anagrafica.eta_fresca(voce):
            corrisponde = ETA_IN_ANNI.match(voce.eta_testo or '')
            if corrisponde:
                iniziale['eta_anni'] = corrisponde.group(1)
        return {c: v for c, v in iniziale.items() if v not in (None, '')}

    def clean_archivio(self):
        """Dall'id alla voce, dentro l'archivio di chi compila. Un id di
        un'altra clinica o di una voce cancellata non e' un errore da
        mostrare: il paziente e' nuovo e si va avanti."""
        return anagrafica.voce(self.richiedente, self.cleaned_data.get('archivio'))

    # Maiuscole gia' qui (e di nuovo in Paziente.save): il passo 2 mostra il
    # nome giusto anche prima che la bozza esista.
    def clean_nome(self):
        return maiuscole_nome(self.cleaned_data.get('nome'))

    def clean_cognome_proprietario(self):
        return maiuscole_nome(self.cleaned_data.get('cognome_proprietario'))

    def clean_data_nascita(self):
        from datetime import date
        giorno = self.cleaned_data.get('data_nascita')
        if giorno and giorno > date.today():
            raise forms.ValidationError('La data di nascita e\' nel futuro.')
        return giorno

    def clean(self):
        dati = super().clean()
        if dati.get('data_nascita') and dati.get('eta_anni') is not None:
            self.add_error('eta_anni', 'Basta una delle due: la data di nascita oppure l\'eta\'.')
        # Scritta come nell'elenco della specie se c'e' («maine coon» -> «Maine Coon»), altrimenti com'e'.
        dati['razza'] = razze.normalizza(dati.get('specie'), dati.get('razza'))
        return dati

    def save(self, commit=True):
        paziente = super().save(commit=False)
        anni = self.cleaned_data.get('eta_anni')
        paziente.eta_testo = _eta_testo(anni) if anni is not None else ''
        # `archivio` non e' in Meta.fields (e' un IntegerField): il legame con
        # l'anagrafica si mette qui. L'invio lo rifara' comunque da capo.
        paziente.archivio = self.cleaned_data.get('archivio')
        if commit:
            paziente.save()
        return paziente


class TipoEsameForm(forms.ModelForm):
    """Il tipo di esame, in cima al passo 1 (SPEC_teleconsulto_v3, TC3-02:
    prima l'esame, poi l'animale). Su una bozza con file caricati non si
    cambia: i file sono di quel tipo."""

    tipo_esame = forms.ChoiceField(
        label='Tipo di esame', choices=TipoEsame.choices, widget=forms.RadioSelect,
        error_messages={'required': 'Scegli il tipo di esame.'})

    class Meta:
        model = Richiesta
        fields = ['tipo_esame']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['tipo_esame'].widget.attrs['class'] = 'btn-check'

    def clean_tipo_esame(self):
        tipo = self.cleaned_data['tipo_esame']
        richiesta = self.instance
        if richiesta.pk and tipo != richiesta.tipo_esame:
            quanti = richiesta.allegati.count()
            if quanti:
                raise forms.ValidationError(
                    f'Hai gia\' caricato {quanti} file per {richiesta.get_tipo_esame_display().lower()}: '
                    f'per cambiare tipo di esame rimuovili dal passo «Carica gli esami», '
                    f'oppure apri una nuova richiesta.')
        return tipo


class EsameForm(forms.ModelForm):
    """Passo 2: motivo del consulto (quesito, anamnesi, terapia), la spunta
    «Urgente» e il consulente. Il tipo di esame arriva dal passo 1 (`tipo`,
    o quello della bozza): il consulente si sceglie fra i suoi referenti, e
    chi e' assente si vede ma non si sceglie.

    Oppure «Nessuna preferenza» (TC3-10): il caso parte senza consulente e
    la Gestione lo affida; il prezzo e' quello di listino.

    «Urgente» dal 7/12/2026 e' solo un segnale (SPEC_teleconsulto_v3,
    TC3-02): il caso va in cima alla lista del consulente. Niente
    supplemento, niente 4 ore, nessun consulente escluso."""

    NESSUNA = 'nessuna'

    refertatore = forms.ModelChoiceField(
        label='Consulente', queryset=Refertatore.objects.none(), required=False,
        error_messages={'required': 'Scegli il consulente a cui mandare il caso.',
                        'invalid_choice': 'Questo consulente non referta il tipo di esame scelto: '
                                          'scegline uno dall\'elenco.'})

    class Meta:
        model = Richiesta
        fields = ['quesito', 'anamnesi', 'terapia', 'urgenza', 'refertatore']
        labels = {
            'urgenza': 'Urgente',
            'quesito': 'Cosa vuoi sapere dal consulente',
            'anamnesi': 'Anamnesi',
            'terapia': 'Terapia in corso',
        }
        help_texts = {
            'urgenza': 'Facoltativo: il caso va in cima alla lista del consulente.',
            'quesito': 'Una domanda precisa. Es. «Aritmia all\'auscultazione prima di una TPLO: '
                       'e\' idoneo all\'anestesia?»',
            'anamnesi': 'Sintomi, visita, esami gia\' fatti. Facoltativa.',
            'terapia': 'Farmaci e dosi, se ne prende. Facoltativa.',
        }
        widgets = {
            'quesito': forms.Textarea(attrs={'rows': 3}),
            'anamnesi': forms.Textarea(attrs={'rows': 3}),
            'terapia': forms.Textarea(attrs={'rows': 2}),
        }
        error_messages = {'quesito': {'required': 'Scrivi cosa vuoi sapere: e\' la domanda a cui il '
                                                  'consulente risponde.'}}

    def __init__(self, *args, tipo=None, richiedente=None, **kwargs):
        # «Nessuna preferenza» (TC3-10) arriva come refertatore=nessuna: per
        # il campo del modello diventa vuoto, e lo si ricorda qui.
        dati = args[0] if args else kwargs.get('data')
        self.nessuna_preferenza = bool(dati) and dati.get('refertatore') == self.NESSUNA
        if self.nessuna_preferenza:
            dati = dati.copy()
            dati['refertatore'] = ''
            args = (dati,) + tuple(args[1:]) if args else args
            if 'data' in kwargs:
                kwargs['data'] = dati
        super().__init__(*args, **kwargs)
        self.fields['quesito'].required = True
        _bootstrap(self)
        self.tipo = tipo or getattr(self.instance, 'tipo_esame', None)
        self.richiedente = richiedente or getattr(self.instance, 'richiedente', None)
        self.fields['refertatore'].queryset = (Refertatore.referenti_per(self.tipo) if self.tipo
                                               else Refertatore.objects.none())

    def clean_refertatore(self):
        refertatore = self.cleaned_data['refertatore']
        if refertatore is None and not self.nessuna_preferenza:
            raise forms.ValidationError('Scegli il consulente a cui mandare il caso, o «Nessuna preferenza».')
        if refertatore is not None and not refertatore.disponibile_oggi:
            rientro = f' (rientra il {refertatore.rientro:%d/%m/%Y})' if refertatore.rientro else ''
            raise forms.ValidationError(f'{refertatore} non e\' disponibile{rientro}: scegli un altro collega.')
        return refertatore

    def save(self, commit=True):
        self.instance.senza_preferenza = self.nessuna_preferenza
        return super().save(commit=commit)


# ── Decisioni del refertatore ────────────────────────────────────────────────

class IntegrazioneForm(forms.Form):
    """Cosa l'esperto chiede in piu': con la riserva all'accettazione, o
    durante la presa in carico. Lo legge il richiedente nell'email e sul
    caso, e finche' non evade puo' caricare altri file.

    Per l'eco porta anche le righe da aggiungere (`proiezione`, ripetuto, e
    `altro`, ripetuto): con almeno una il testo diventa facoltativo."""

    testo = forms.CharField(
        label='Cosa serve', widget=forms.Textarea(attrs={'rows': 3}), max_length=2000, required=False,
        help_text='Quali proiezioni mancano o vanno rifatte, e come. Lo legge chi ha chiesto il consulto.')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)
        dati = self.data
        self.proiezioni = []
        for v in (dati.getlist('proiezione') if hasattr(dati, 'getlist') else []):
            try:
                self.proiezioni.append(int(v))
            except (TypeError, ValueError):
                continue
        self.altri = [a.strip()[:200] for a in (dati.getlist('altro') if hasattr(dati, 'getlist') else [])
                      if a.strip()]

    def clean(self):
        dati = super().clean()
        testo = (dati.get('testo') or '').strip()
        if not self.proiezioni and not self.altri and len(testo) < 3:
            self.add_error('testo', 'Scrivi cosa serve, o scegli le proiezioni da aggiungere: '
                                    'lo legge chi ha chiesto il consulto.')
        dati['testo'] = testo
        return dati


class DeclinaForm(forms.Form):
    motivo = forms.CharField(
        label='Motivo', widget=forms.Textarea(attrs={'rows': 3}), max_length=1000,
        help_text='Lo legge il collega che ha chiesto: deve bastare per scegliere un altro esperto.')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrap(self)

    def clean_motivo(self):
        motivo = self.cleaned_data['motivo'].strip()
        if len(motivo) < 3:
            raise forms.ValidationError('Scrivi il motivo: lo legge chi ha chiesto.')
        return motivo


class NonRefertabileForm(forms.Form):
    voce = forms.ChoiceField(label='Perche\' non e\' refertabile')
    dettaglio = forms.CharField(
        label='Dettaglio', required=False, widget=forms.Textarea(attrs={'rows': 3}), max_length=1000,
        help_text='Cosa manca o cosa rifare: aiuta il collega a ripetere l\'esame.')

    def __init__(self, *args, tipo_esame=None, **kwargs):
        from .motivi import voci_non_refertabile
        super().__init__(*args, **kwargs)
        self.fields['voce'].choices = [('', '— scegli —')] + [(v, v) for v in voci_non_refertabile(tipo_esame)]
        _bootstrap(self)

    def clean(self):
        from .motivi import ALTRO, motivo_non_refertabile
        dati = super().clean()
        voce = dati.get('voce')
        if voce == ALTRO and not (dati.get('dettaglio') or '').strip():
            self.add_error('dettaglio', 'Con «Altro» serve una frase di spiegazione.')
        if voce:
            dati['motivo'] = motivo_non_refertabile(voce, dati.get('dettaglio'))
        return dati
