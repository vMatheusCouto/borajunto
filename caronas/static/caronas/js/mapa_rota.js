const dadosDoMapa = JSON.parse(document.getElementById('mapa-config').textContent);

function mostrarMapaDaRota() {
  const mapa = new google.maps.Map(document.getElementById('mapa-rota'), {
    mapId: 'DEMO_MAP_ID',
    disableDefaultUI: true,
    zoomControl: true,
  });

  const caminho = google.maps.geometry.encoding.decodePath(dadosDoMapa.polyline);

  new google.maps.Polyline({
    map: mapa,
    path: caminho,
    strokeColor: '#4c47ed',
    strokeWeight: 5,
  });

  colocarMarcador(mapa, dadosDoMapa.origem, 'A', 'Origem');
  colocarMarcador(mapa, dadosDoMapa.ponto_encontro, 'P', 'Ponto de encontro');
  colocarMarcador(mapa, dadosDoMapa.destino, 'B', 'Destino');

  const limites = new google.maps.LatLngBounds();
  for (const ponto of caminho) {
    limites.extend(ponto);
  }
  mapa.fitBounds(limites, 30);
}

function colocarMarcador(mapa, posicao, letra, titulo) {
  const pino = new google.maps.marker.PinElement({
    glyphText: letra,
    glyphColor: '#ffffff',
    background: '#4c47ed',
    borderColor: '#2d1cb6',
  });

  new google.maps.marker.AdvancedMarkerElement({
    map: mapa,
    position: posicao,
    title: titulo,
    content: pino,
  });
}
