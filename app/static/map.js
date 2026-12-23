// Shows the meeting point, or lets the host pick one. Pages work without it.
(function () {
  var el = document.getElementById('map');
  if (!el || !window.L) return;

  var pick = 'pick' in el.dataset;
  var latInput = document.getElementById('lat');
  var lonInput = document.getElementById('lon');
  var clear = document.getElementById('clear-pin');
  var still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  var marker = null;

  el.hidden = false;
  var map = L.map(el, { scrollWheelZoom: false, zoomAnimation: !still, fadeAnimation: !still });

  var loaded = false;
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
  }).on('tileload', function () {
    loaded = true;
    document.getElementById('map-error').hidden = true;
  }).on('tileerror', function () {
    if (!loaded) document.getElementById('map-error').hidden = false;
  }).addTo(map);

  function show(lat, lon) {
    if (marker) marker.remove();
    marker = L.marker([lat, lon], {
      keyboard: false,
      alt: pick ? 'Meeting point' : 'Meeting point: ' + el.dataset.label
    }).addTo(map);
  }

  if (!pick) {
    var at = [Number(el.dataset.lat), Number(el.dataset.lon)];
    map.setView(at, 14);
    show(at[0], at[1]);
    return;
  }

  document.getElementById('pin-hint').hidden = false;

  function fromInputs(move) {
    var lat = parseFloat(latInput.value), lon = parseFloat(lonInput.value);
    var ok = Math.abs(lat) <= 85 && Math.abs(lon) <= 180;
    if (marker) { marker.remove(); marker = null; }
    if (ok) {
      show(lat, lon);
      if (move) map.setView([lat, lon], 14);
    }
    clear.hidden = !latInput.value && !lonInput.value;
    return ok;
  }

  if (!fromInputs(true)) map.setView([25, 10], 1);
  latInput.addEventListener('change', function () { fromInputs(true); });
  lonInput.addEventListener('change', function () { fromInputs(true); });
  map.on('click', function (e) {
    var p = e.latlng.wrap();
    latInput.value = p.lat.toFixed(5);
    lonInput.value = p.lng.toFixed(5);
    fromInputs(false);
  });
  clear.addEventListener('click', function () {
    latInput.value = lonInput.value = '';
    fromInputs(false);
    latInput.focus();
  });
})();
