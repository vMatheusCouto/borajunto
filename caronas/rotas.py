import requests
from django.conf import settings
from haversine import Unit, haversine

URL_DA_ROUTES_API = 'https://routes.googleapis.com/directions/v2:computeRoutes'
CAMPOS_QUE_QUEREMOS = 'routes.distanceMeters,routes.duration,routes.polyline.encodedPolyline'


class ErroRota(Exception):
    pass


class RotaNaoEncontrada(ErroRota):
    pass


class MapsIndisponivel(ErroRota):
    pass


class Rota:
    def __init__(self, distancia_metros, duracao_segundos, polyline):
        self.distancia_metros = distancia_metros
        self.duracao_segundos = duracao_segundos
        self.polyline = polyline


def montar_ponto(coordenadas):
    lat, lng = coordenadas
    return {
        'location': {
            'latLng': {
                'latitude': float(lat),
                'longitude': float(lng),
            }
        }
    }


def montar_intermediarios(parada, pontos_no_caminho):
    intermediarios = [montar_ponto(parada)]

    for ponto in pontos_no_caminho:
        intermediario = montar_ponto((ponto['lat'], ponto['lng']))
        if ponto['tipo'] == 'passagem':
            intermediario['via'] = True
        intermediarios.append(intermediario)

    return intermediarios


def calcular(origem, destino, parada, pontos_no_caminho=()):
    corpo = {
        'origin': montar_ponto(origem),
        'destination': montar_ponto(destino),
        'intermediates': montar_intermediarios(parada, pontos_no_caminho),
        'travelMode': 'DRIVE',
        'languageCode': 'pt-BR',
        'units': 'METRIC',
    }

    cabecalhos = {
        'X-Goog-Api-Key': settings.GOOGLE_MAPS_API_KEY,
        'X-Goog-FieldMask': CAMPOS_QUE_QUEREMOS,
    }

    try:
        resposta = requests.post(URL_DA_ROUTES_API, json=corpo, headers=cabecalhos, timeout=10)
        dados = resposta.json()
    except (requests.RequestException, ValueError):
        raise MapsIndisponivel(
            'Não conseguimos falar com o Google Maps agora. '
            'Seus dados foram mantidos, tente de novo em instantes.'
        )

    if 'routes' not in dados or len(dados['routes']) == 0:
        raise RotaNaoEncontrada(
            'Não encontramos um caminho de carro entre esses locais. Confira os endereços.'
        )

    primeira_rota = dados['routes'][0]

    distancia_metros = primeira_rota['distanceMeters']

    duracao_texto = primeira_rota['duration']
    duracao_segundos = int(duracao_texto.replace('s', ''))

    polyline = primeira_rota['polyline']['encodedPolyline']

    return Rota(distancia_metros, duracao_segundos, polyline)


def distancia_em_metros(ponto_a, ponto_b):
    return haversine(ponto_a, ponto_b, unit=Unit.METERS)


def formatar_distancia(metros):
    if metros is None:
        return ''

    if metros < 1000:
        return f'{metros} m'

    quilometros = metros / 1000
    texto = f'{quilometros:.1f} km'
    return texto.replace('.', ',')


def formatar_duracao(segundos):
    if segundos is None:
        return ''

    minutos = round(segundos / 60)
    if minutos < 1:
        minutos = 1

    if minutos < 60:
        return f'{minutos} min'

    horas = minutos // 60
    minutos_que_sobram = minutos % 60

    if minutos_que_sobram == 0:
        return f'{horas} h'

    return f'{horas} h {minutos_que_sobram:02d} min'
