/* Gli aiuti dell'iscrizione (TC3-05, accounts/views_aiuti.py).
 *
 * 1. VIES: scritta una partita IVA di 11 cifre, il portale chiede al servizio
 *    europeo nome e indirizzo e li mette SOLO nei campi ancora vuoti.
 * 2. «Detta i tuoi dati», come la dettatura della diagnosi di VetWay:
 *    MediaRecorder → audio al server → Scribe + Claude → campi compilati,
 *    evidenziati, con «Annulla». Password e nome utente non si dettano.
 *
 * Gli URL arrivano dagli attributi data-url-vies e data-url-detta del form. */
(function () {
  'use strict';
  var f = document.getElementById('form-registrazione');
  if (!f) return;
  var csrf = (f.querySelector('[name=csrfmiddlewaretoken]') || {}).value || '';

  function campo(nome) { return f.querySelector('[name="' + nome + '"]'); }

  function post(url, corpo) {
    return fetch(url, { method: 'POST', body: corpo, headers: { 'X-CSRFToken': csrf },
                        credentials: 'same-origin' })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (d) { d._ok = r.ok; return d; }); });
  }

  function evidenzia(el) {
    el.classList.add('campo-compilato');
    el.addEventListener('input', function () { el.classList.remove('campo-compilato'); }, { once: true });
  }

  // Si scrive solo dove e' vuoto, e si avvisa chi ascolta il campo (il JS
  // dell'intestatario si aggiorna da nome e cognome).
  function riempi(nome, valore, ancheSePieno) {
    var el = campo(nome);
    if (!el || !valore || el.type === 'password' || el.type === 'checkbox') return null;
    if (el.value && !ancheSePieno) return null;
    var prima = el.value;
    if (el.tagName === 'SELECT') {
      var ok = Array.prototype.some.call(el.options, function (o) { return o.value === valore; });
      if (!ok) return null;
    }
    el.value = valore;
    el.dispatchEvent(new Event('input', { bubbles: true }));
    evidenzia(el);
    return { el: el, prima: prima };
  }

  // ── 1. VIES ───────────────────────────────────────────────────────────────
  var urlVies = f.getAttribute('data-url-vies');
  var piva = campo('partita_iva');
  if (urlVies && piva) {
    var esito = document.createElement('div');
    esito.className = 'form-text';
    esito.setAttribute('data-vies-esito', '');
    piva.insertAdjacentElement('afterend', esito);
    var ultima = '';
    function chiedi() {
      var n = piva.value.replace(/\s/g, '').replace(/^IT/i, '');
      if (!/^\d{11}$/.test(n) || n === ultima) return;
      ultima = n;
      esito.className = 'form-text';
      esito.textContent = 'Controllo la partita IVA nel registro europeo VIES…';
      var corpo = new FormData();
      corpo.append('partita_iva', n);
      post(urlVies, corpo).then(function (d) {
        if (!d._ok) { esito.className = 'form-text text-muted'; esito.textContent = d.errore || ''; return; }
        if (!d.trovata) {
          esito.className = 'form-text text-muted';
          esito.textContent = 'Partita IVA non iscritta al VIES (capita, per esempio, col forfettario): compila a mano.';
          return;
        }
        var compilati = [];
        if (riempi('intestatario', d.ragione_sociale)) compilati.push('ragione sociale');
        ['indirizzo_sede', 'cap', 'comune', 'provincia'].forEach(function (k) {
          if (riempi(k, d[k])) compilati.push(k === 'indirizzo_sede' ? 'indirizzo' : k === 'cap' ? 'CAP' : k);
        });
        esito.className = 'form-text text-success';
        esito.innerHTML = '<i class="bi bi-check2-circle me-1"></i>';
        esito.appendChild(document.createTextNode(
          'Partita IVA attiva nel registro europeo VIES' + (d.ragione_sociale ? ' («' + d.ragione_sociale + '»)' : '') +
          (compilati.length ? ': ho compilato ' + compilati.join(', ') + '. Se non e\' giusto, correggi.' : '.')));
      }).catch(function () { esito.textContent = ''; ultima = ''; });
    }
    piva.addEventListener('change', chiedi);
    piva.addEventListener('input', function () { if (/^\s*(IT)?\d{11}\s*$/i.test(piva.value)) chiedi(); });
  }

  // ── 2. Detta i tuoi dati ──────────────────────────────────────────────────
  var urlDetta = f.getAttribute('data-url-detta');
  var bottone = document.querySelector('[data-detta-iscrizione]');
  var avviso = document.querySelector('[data-detta-esito]');
  if (!urlDetta || !bottone || !avviso) return;
  if (!window.MediaRecorder || !navigator.mediaDevices) { bottone.closest('[data-detta-riquadro]').hidden = true; return; }

  var etichetta = bottone.innerHTML;
  var rec = null, pezzi = [], timer = null, inizio = 0, ultimiCompilati = [];

  function mostra(tono, html) {
    avviso.className = 'alert py-2 small mt-3 mb-0 alert-' + tono;
    avviso.innerHTML = html;
    avviso.hidden = false;
  }

  function annulla() {
    ultimiCompilati.forEach(function (c) { c.el.value = c.prima; c.el.classList.remove('campo-compilato');
                                           c.el.dispatchEvent(new Event('input', { bubbles: true })); });
    ultimiCompilati = [];
    mostra('secondary', 'Ho rimesso i campi com\'erano.');
  }

  function invia(blob) {
    bottone.disabled = true;
    bottone.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span>Trascrivo…';
    var corpo = new FormData();
    corpo.append('audio', blob, 'dettatura.webm');
    post(urlDetta, corpo).then(function (d) {
      if (!d._ok) { mostra('warning', d.errore || 'Non sono riuscito a leggere i dati: compila a mano.'); return; }
      ultimiCompilati = [];
      Object.keys(d.campi || {}).forEach(function (k) {
        var c = riempi(k, d.campi[k], true);
        if (c) ultimiCompilati.push(c);
      });
      if (!ultimiCompilati.length) { mostra('warning', 'Non ho riconosciuto nessun dato: riprova parlando piu\' lentamente, o compila a mano.'); return; }
      mostra('success', '<i class="bi bi-check2-circle me-1"></i>Ho compilato ' + ultimiCompilati.length +
             (ultimiCompilati.length === 1 ? ' campo' : ' campi') + ': <strong>ricontrollali</strong> (sono evidenziati). ' +
             'Nome utente e password non si dettano. <button type="button" class="btn btn-link btn-sm p-0 align-baseline" data-detta-annulla>Annulla</button>');
      avviso.querySelector('[data-detta-annulla]').addEventListener('click', annulla);
    }).catch(function () {
      mostra('warning', 'Connessione interrotta: riprova o compila a mano.');
    }).then(function () { bottone.disabled = false; bottone.innerHTML = etichetta; });
  }

  function ferma() {
    if (rec && rec.state !== 'inactive') rec.stop();
    clearInterval(timer);
  }

  bottone.addEventListener('click', function () {
    if (rec && rec.state === 'recording') { ferma(); return; }
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
      pezzi = [];
      rec = new MediaRecorder(stream);
      rec.ondataavailable = function (e) { if (e.data.size) pezzi.push(e.data); };
      rec.onstop = function () {
        stream.getTracks().forEach(function (t) { t.stop(); });
        invia(new Blob(pezzi, { type: rec.mimeType || 'audio/webm' }));
      };
      rec.start();
      inizio = Date.now();
      var aggiorna = function () {
        var s = Math.floor((Date.now() - inizio) / 1000);
        bottone.innerHTML = '<i class="bi bi-stop-fill me-1"></i>Ferma ' + Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
        if (s >= 180) ferma();          // tre minuti bastano per i dati di un'iscrizione
      };
      aggiorna();
      timer = setInterval(aggiorna, 500);
    }).catch(function () {
      mostra('warning', 'Il browser non mi lascia usare il microfono: controlla il permesso, o compila a mano.');
    });
  });
})();
