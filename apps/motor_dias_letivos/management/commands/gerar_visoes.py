"""Gera a visão de dias letivos de um calendário pela linha de comando."""

from argparse import ArgumentParser
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.core.excecoes import ErroDominio
from apps.motor_dias_letivos.services import ServicoVisaoCalendario


class Command(BaseCommand):
    """Gera e grava a visão da SME ou de uma UE, ou só mostra o cálculo."""

    help = "Gera a visão de dias letivos de um calendário."

    def add_arguments(self, parser: ArgumentParser) -> None:
        """Define as opções do comando."""
        parser.add_argument(
            "--calendario",
            type=int,
            required=True,
            help="Id do tipo de calendário.",
        )
        parser.add_argument(
            "--ue", help="Código da UE; sem ele, gera a visão da SME."
        )
        parser.add_argument(
            "--sem-gravar",
            action="store_true",
            help="Só calcula e mostra os totais, sem gravar.",
        )

    def handle(self, *_args: Any, **opcoes: Any) -> None:
        """Gera a visão pedida e mostra os totais."""
        calendario = opcoes["calendario"]
        ue = opcoes["ue"]
        servico = ServicoVisaoCalendario()
        escopo = f"UE {ue}" if ue else "SME"
        try:
            if opcoes["sem_gravar"]:
                resultado = servico.calcular(calendario, ue)
                total = resultado.total
                minimo = resultado.minimo
                faltam = resultado.dias_faltantes
            else:
                cabecalho = servico.gerar(calendario, ue)
                total = cabecalho["total_dias_letivos"]
                minimo = cabecalho["minimo_dias_letivos"]
                faltam = cabecalho["dias_faltantes"]
        except ErroDominio as erro:
            raise CommandError(f"{erro.codigo}: {erro.mensagem}") from erro
        self.stdout.write(
            f"Calendário {calendario}, {escopo}: {total} dias letivos "
            f"(mínimo {minimo}, faltam {faltam})."
        )
        if opcoes["sem_gravar"]:
            bimestres = ", ".join(
                f"{numero}º {quantidade}"
                for numero, quantidade in sorted(
                    resultado.por_bimestre.items()
                )
            )
            self.stdout.write(f"Por bimestre: {bimestres}.")
            self.stdout.write("Sem gravar.")
