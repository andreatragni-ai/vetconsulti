/* Il filo del caso (consulti/_filo.html, TC3-06): si apre sull'ultimo
   messaggio, o sul primo «Nuovi»; la spunta «E' una richiesta di
   integrazione» mostra la scelta delle proiezioni (data-mostra). */
(function () {
  document.querySelectorAll('[data-filo]').forEach(function (filo) {
    var nuovi = filo.querySelector('.nonletti');
    filo.scrollTop = nuovi ? nuovi.offsetTop - filo.offsetTop - 8 : filo.scrollHeight;
  });
  document.querySelectorAll('[data-mostra]').forEach(function (spunta) {
    var blocco = document.querySelector(spunta.getAttribute('data-mostra'));
    if (!blocco) return;
    function aggiorna() { blocco.hidden = !spunta.checked; }
    spunta.addEventListener('change', aggiorna);
    aggiorna();
  });
})();
