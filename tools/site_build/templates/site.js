// Filter the gallery by plugin, licence or type, by provenance mode and by
// whether the style has an answer band.
(function () {
  var q = document.getElementById("q");
  var mode = document.getElementById("mode");
  var roi = document.getElementById("roi");
  var cards = Array.prototype.slice.call(document.querySelectorAll("#gallery .card"));
  var count = document.getElementById("count");

  function apply() {
    var text = q.value.trim().toLowerCase();
    var m = mode.value, r = roi.value, shown = 0;
    cards.forEach(function (card) {
      var ok = (!text || card.dataset.search.indexOf(text) !== -1)
        && (m === "all" || card.dataset.mode === m)
        && (r === "all" || card.dataset.roi === r);
      card.hidden = !ok;
      if (ok) shown++;
    });
    count.textContent = shown + (shown === 1 ? " style" : " styles");
  }

  q.addEventListener("input", apply);
  mode.addEventListener("change", apply);
  roi.addEventListener("change", apply);
})();
