/*
 * «+ Chiedi un'altra proiezione» nella pagina di refertazione
 * (referti/templates/referti/_scelta_proiezioni.html e _visore.html).
 * - Il «+» sotto le miniature apre il pannello delle integrazioni a destra.
 * - La ricerca filtra le voci; le spuntate diventano etichette sopra
 *   l'elenco (una «x» le toglie) e il pulsante dice quante sono.
 * - «+ Altro» mette il testo fra le scelte (input nascosto `altro`) e
 *   svuota la casella, cosi' se ne possono chiedere piu' d'uno.
 * Senza JS tutto funziona lo stesso: caselle e un solo «Altro».
 */
(function () {
  document.querySelectorAll('[data-chiedi-proiezione]').forEach(function (b) {
    b.addEventListener('click', function () {
      var d = document.getElementById(b.getAttribute('data-chiedi-proiezione'));
      if (!d) return;
      d.open = true;
      d.scrollIntoView({block: 'start', behavior: 'smooth'});
      var cerca = d.querySelector('[data-cerca-proiezione]');
      if (cerca) cerca.focus({preventScroll: true});
    });
  });

  document.querySelectorAll('[data-scelta-proiezioni]').forEach(function (box) {
    var form = box.closest('form');
    var scelte = box.querySelector('[data-scelte]');
    var conta = form.querySelector('[data-scelte-conta]');
    var elenco = box.querySelector('.scelta-catalogo');
    var cerca = box.querySelector('[data-cerca-proiezione]');
    var altro = box.querySelector('[data-altro]');
    var piu = box.querySelector('[data-aggiungi-altro]');

    function etichetta(testo, togli) {
      var s = document.createElement('span');
      s.className = 'scelta-chip';
      s.textContent = testo + ' ';
      var x = document.createElement('button');
      x.type = 'button';
      x.className = 'btn btn-link p-0 align-baseline';
      x.setAttribute('aria-label', 'Togli ' + testo);
      x.innerHTML = '<i class="bi bi-x" aria-hidden="true"></i>';
      x.addEventListener('click', togli);
      s.appendChild(x);
      return s;
    }
    function aggiorna() {
      scelte.innerHTML = '';
      var n = 0;
      box.querySelectorAll('input[name=proiezione]:checked').forEach(function (c) {
        n++;
        scelte.appendChild(etichetta(c.getAttribute('data-nome'), function () { c.checked = false; aggiorna(); }));
      });
      box.querySelectorAll('input[type=hidden][name=altro]').forEach(function (h) {
        n++;
        scelte.appendChild(etichetta('Altro: ' + h.value, function () { h.remove(); aggiorna(); }));
      });
      if (conta) conta.textContent = n ? '(' + n + (n === 1 ? ' proiezione)' : ' proiezioni)') : '';
    }
    box.addEventListener('change', function (e) {
      if (e.target.name === 'proiezione') aggiorna();
    });

    if (altro && piu) {
      piu.hidden = false;
      var metti = function () {
        var v = altro.value.trim();
        if (!v) return;
        var h = document.createElement('input');
        h.type = 'hidden'; h.name = 'altro'; h.value = v;
        box.appendChild(h);
        altro.value = '';
        aggiorna();
      };
      piu.addEventListener('click', metti);
      altro.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') { e.preventDefault(); metti(); }
      });
    }

    if (cerca) {
      cerca.addEventListener('keydown', function (e) { if (e.key === 'Enter') e.preventDefault(); });
      cerca.addEventListener('input', function () {
        var parole = cerca.value.toLowerCase().split(/\s+/).filter(Boolean);
        var visibili = 0, titolo = null, nelGruppo = 0;
        var chiudi = function () { if (titolo) titolo.hidden = nelGruppo === 0; };
        Array.prototype.forEach.call(elenco.children, function (el) {
          if (el.hasAttribute('data-gruppo')) { chiudi(); titolo = el; nelGruppo = 0; return; }
          if (!el.hasAttribute('data-voce')) return;
          var testo = el.getAttribute('data-voce');
          var ok = parole.every(function (p) { return testo.indexOf(p) !== -1; });
          el.hidden = !ok;
          if (ok) { visibili++; nelGruppo++; }
        });
        chiudi();
        elenco.querySelector('[data-cerca-vuoto]').hidden = visibili > 0;
      });
    }
    aggiorna();
  });
})();
