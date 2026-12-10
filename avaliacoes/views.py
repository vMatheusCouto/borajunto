from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from caronas.models import Carona, Reserva

from .models import Avaliacao

NOTAS = range(1, 6)


def participantes(carona):
    """Motorista e passageiros confirmados de uma carona (RN19)."""
    passageiros = [r.passageiro for r in carona.reservas.filter(
        status=Reserva.Status.ACEITA).select_related('passageiro__perfil')]
    return [carona.motorista, *passageiros]


@login_required
def avaliar(request, pk):
    """Nota de 1 a 5 estrelas ao motorista de uma carona concluída (RF24)."""
    carona = get_object_or_404(Carona.objects.select_related('motorista'), pk=pk,
                               status=Carona.Status.CONCLUIDA)
    motorista = carona.motorista
    # Só os passageiros confirmados avaliam, e apenas o motorista.
    if request.user == motorista or request.user not in participantes(carona):
        raise Http404
    anterior = Avaliacao.objects.filter(
        carona=carona, avaliador=request.user, avaliado=motorista
    ).values_list('nota', flat=True).first()

    if request.method == 'POST':
        nota = request.POST.get('nota', '')
        if nota.isdigit() and int(nota) in NOTAS:
            # Na mesma carona, a nova nota substitui a anterior (RN20).
            Avaliacao.objects.update_or_create(
                carona=carona, avaliador=request.user, avaliado=motorista,
                defaults={'nota': int(nota)})
            messages.success(request, 'Avaliação registrada. Obrigado!')
            return redirect(reverse('caronas:viagens') + '?aba=solicitei')
        messages.error(request, 'Escolha de 1 a 5 estrelas para o motorista.')

    return render(request, 'avaliacoes/avaliar.html', {
        'carona': carona, 'motorista': motorista, 'anterior': anterior, 'notas': NOTAS})
