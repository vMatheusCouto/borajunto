import io
import json
import urllib.error
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import rotas
from .models import Carona

AMANHA = timezone.localtime() + timedelta(days=1)

TRAJETO = {
    'origem': 'Centro, Pau dos Ferros - RN',
    'destino': 'IFRN Campus Pau dos Ferros',
    'ponto_encontro': 'Praça da Matriz',
    'data': AMANHA.strftime('%Y-%m-%d'),
    'horario': '07:30',
}

COORDENADAS = {
    'origem_lat': '-6.110000',
    'origem_lng': '-38.200000',
    'destino_lat': '-6.090000',
    'destino_lng': '-38.290000',
    'ponto_encontro_lat': '-6.112345',
    'ponto_encontro_lng': '-38.204567',
}

ROTA_DE_EXEMPLO = rotas.Rota(13039, 1282, 'abc123')


class PublicarCaronaTestCase(TestCase):
    def setUp(self):
        self.motorista = get_user_model().objects.create_user('20231014040001')
        self.client.force_login(self.motorista)

    def enviar_passo_1(self, dados):
        return self.client.post(reverse('caronas:oferecer'), dados)

    def enviar_passo_2(self):
        return self.client.post(reverse('caronas:oferecer_vagas'), {'vagas': 3, 'observacoes': ''})


@override_settings(GOOGLE_MAPS_API_KEY='chave-de-teste')
class PublicarComRotaTests(PublicarCaronaTestCase):
    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_publica_com_coordenadas_distancia_e_duracao(self, calcular):
        self.enviar_passo_1(TRAJETO | COORDENADAS)
        self.enviar_passo_2()

        carona = Carona.objects.get()
        self.assertEqual(carona.origem_lat, Decimal('-6.110000'))
        self.assertEqual(carona.destino_lng, Decimal('-38.290000'))
        self.assertEqual(carona.ponto_encontro_lat, Decimal('-6.112345'))
        self.assertEqual(carona.distancia_metros, 13039)
        self.assertEqual(carona.duracao_segundos, 1282)
        self.assertEqual(carona.rota_polyline, 'abc123')

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_ponto_de_encontro_entra_como_parada(self, calcular):
        self.enviar_passo_1(TRAJETO | COORDENADAS)

        origem, destino, parada = calcular.call_args.args
        self.assertEqual(origem, (Decimal('-6.110000'), Decimal('-38.200000')))
        self.assertEqual(destino, (Decimal('-6.090000'), Decimal('-38.290000')))
        self.assertEqual(parada, (Decimal('-6.112345'), Decimal('-38.204567')))

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_passo_2_mostra_distancia_e_duracao_antes_de_publicar(self, calcular):
        self.enviar_passo_1(TRAJETO | COORDENADAS)

        resposta = self.client.get(reverse('caronas:oferecer_vagas'))

        self.assertContains(resposta, '13,0 km')
        self.assertContains(resposta, '21 min')
        self.assertFalse(Carona.objects.exists())

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_passo_2_mostra_o_mapa_da_rota(self, calcular):
        self.enviar_passo_1(TRAJETO | COORDENADAS)

        resposta = self.client.get(reverse('caronas:oferecer_vagas'))

        self.assertContains(resposta, 'id="mapa-rota"')
        self.assertContains(resposta, 'caronas/js/mapa_rota.js')
        self.assertEqual(resposta.context['mapa']['polyline'], 'abc123')
        self.assertEqual(resposta.context['mapa']['ponto_encontro'], {'lat': -6.112345, 'lng': -38.204567})

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_alterar_os_locais_volta_com_tudo_preenchido(self, calcular):
        self.enviar_passo_1(TRAJETO | COORDENADAS)

        resposta = self.client.get(reverse('caronas:oferecer'))

        self.assertContains(resposta, 'value="Praça da Matriz"')
        self.assertContains(resposta, 'value="-6.112345"')

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_arredonda_coordenadas_para_seis_casas(self, calcular):
        dados = TRAJETO | COORDENADAS
        dados['origem_lat'] = '-6.1100004999'

        self.enviar_passo_1(dados)
        self.enviar_passo_2()

        self.assertEqual(Carona.objects.get().origem_lat, Decimal('-6.110000'))

    @mock.patch('caronas.rotas.calcular')
    def test_exige_marcar_o_local_no_mapa(self, calcular):
        dados = TRAJETO | COORDENADAS
        dados['destino_lat'] = ''
        dados['destino_lng'] = ''

        resposta = self.enviar_passo_1(dados)

        self.assertFormError(resposta.context['form'], 'destino',
                             'Marque no mapa onde fica esse local (ícone ao lado).')
        calcular.assert_not_called()

    @mock.patch('caronas.rotas.calcular', side_effect=rotas.MapsIndisponivel('Maps fora do ar.'))
    def test_falha_do_maps_nao_avanca_e_mantem_os_dados(self, calcular):
        resposta = self.enviar_passo_1(TRAJETO | COORDENADAS)

        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, 'Maps fora do ar.')
        self.assertContains(resposta, 'value="Praça da Matriz"')
        self.assertContains(resposta, 'value="-6.112345"')
        self.assertNotIn('nova_carona', self.client.session)

    @mock.patch('caronas.rotas.calcular', side_effect=rotas.RotaNaoEncontrada('Sem caminho.'))
    def test_rota_nao_encontrada_pede_correcao(self, calcular):
        resposta = self.enviar_passo_1(TRAJETO | COORDENADAS)

        self.assertContains(resposta, 'Sem caminho.')
        self.assertNotIn('nova_carona', self.client.session)

    def test_carrega_o_google_maps_com_a_chave(self):
        resposta = self.client.get(reverse('caronas:oferecer'))

        self.assertContains(resposta, 'key=chave-de-teste')
        self.assertContains(resposta, 'caronas/js/locais.js')
        self.assertContains(resposta, 'data-local="ponto_encontro"')
        self.assertContains(resposta, 'id="modal-mapa"')
        self.assertContains(resposta, 'IFRN Campus Pau dos Ferros')
        self.assertContains(resposta, 'data-abrir-mapa="destino"')

    @mock.patch('caronas.rotas.calcular', return_value=ROTA_DE_EXEMPLO)
    def test_aceita_texto_livre_quando_o_local_foi_marcado_no_mapa(self, calcular):
        dados = TRAJETO | COORDENADAS
        dados['ponto_encontro'] = 'rodoviaria'

        self.enviar_passo_1(dados)
        self.enviar_passo_2()

        carona = Carona.objects.get()
        self.assertEqual(carona.ponto_encontro, 'rodoviaria')
        self.assertEqual(carona.ponto_encontro_lat, Decimal('-6.112345'))


@override_settings(GOOGLE_MAPS_API_KEY='')
class PublicarSemChaveTests(PublicarCaronaTestCase):
    @mock.patch('caronas.rotas.calcular')
    def test_sem_chave_publica_sem_rota(self, calcular):
        self.enviar_passo_1(TRAJETO)
        self.enviar_passo_2()

        carona = Carona.objects.get()
        self.assertIsNone(carona.origem_lat)
        self.assertIsNone(carona.distancia_metros)
        calcular.assert_not_called()

    def test_sem_chave_passo_2_nao_mostra_mapa(self):
        self.enviar_passo_1(TRAJETO)

        resposta = self.client.get(reverse('caronas:oferecer_vagas'))

        self.assertNotContains(resposta, 'id="mapa-rota"')

    def test_sem_chave_nao_carrega_o_google_maps(self):
        resposta = self.client.get(reverse('caronas:oferecer'))

        self.assertNotContains(resposta, 'maps.googleapis.com')


def resposta_do_google(dados):
    return io.BytesIO(json.dumps(dados).encode())


@override_settings(GOOGLE_MAPS_API_KEY='chave-de-teste')
class CalcularRotaTests(TestCase):
    @mock.patch('urllib.request.urlopen')
    def test_le_distancia_duracao_e_tracado(self, urlopen):
        urlopen.return_value = resposta_do_google({
            'routes': [{
                'distanceMeters': 13039,
                'duration': '1282s',
                'polyline': {'encodedPolyline': 'abc123'},
            }]
        })

        rota = rotas.calcular((-6.11, -38.2), (-6.09, -38.29), (-6.1123, -38.2045))

        self.assertEqual(rota.distancia_metros, 13039)
        self.assertEqual(rota.duracao_segundos, 1282)
        self.assertEqual(rota.polyline, 'abc123')

        requisicao = urlopen.call_args.args[0]
        corpo = json.loads(requisicao.data)
        self.assertEqual(requisicao.get_header('X-goog-api-key'), 'chave-de-teste')
        self.assertEqual(corpo['intermediates'][0]['location']['latLng'],
                         {'latitude': -6.1123, 'longitude': -38.2045})

    @mock.patch('urllib.request.urlopen', return_value=resposta_do_google({}))
    def test_sem_rotas_e_rota_nao_encontrada(self, urlopen):
        with self.assertRaises(rotas.RotaNaoEncontrada):
            rotas.calcular((-6.11, -38.2), (-6.09, -38.29), (-6.1123, -38.2045))

    @mock.patch('urllib.request.urlopen', side_effect=urllib.error.URLError('sem rede'))
    def test_falha_de_rede_e_maps_indisponivel(self, urlopen):
        with self.assertRaises(rotas.MapsIndisponivel):
            rotas.calcular((-6.11, -38.2), (-6.09, -38.29), (-6.1123, -38.2045))


class FormatarTests(TestCase):
    def test_distancia(self):
        self.assertEqual(rotas.formatar_distancia(850), '850 m')
        self.assertEqual(rotas.formatar_distancia(13039), '13,0 km')
        self.assertEqual(rotas.formatar_distancia(None), '')

    def test_duracao(self):
        self.assertEqual(rotas.formatar_duracao(20), '1 min')
        self.assertEqual(rotas.formatar_duracao(1282), '21 min')
        self.assertEqual(rotas.formatar_duracao(3900), '1 h 05 min')
        self.assertEqual(rotas.formatar_duracao(7200), '2 h')
