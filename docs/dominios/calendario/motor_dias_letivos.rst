Motor de dias letivos
=====================

O motor decide, para cada data do calendário, se ela é letiva, e soma os
dias letivos por mês, bimestre, semestre e ano. O resultado é gravado na
visão do calendário (``visao_calendario`` e ``visao_calendario_dia``) e
consultado sem recalcular. Código em ``apps/motor_dias_letivos/``; as
regras puras ficam em ``dominio/``, sem Django nem banco.

Políticas do calendário
-----------------------

A duração do tipo de calendário escolhe a política (ADR-002). Um período
novo entra criando uma política nova.

.. list-table::
   :header-rows: 1

   * - Política
     - Bimestres
     - Mínimo de dias letivos
     - Semestre nos totais
   * - Anual
     - 4
     - 200
     - bimestres 1 e 2 no 1º, 3 e 4 no 2º
   * - Semestral
     - 2
     - 100
     - o semestre do tipo de calendário

Os bimestres valem quando:

- o número está entre 1 e a quantidade da política, sem repetir;
- o início não é depois do fim;
- as datas ficam entre 01/01 e 31/12 do ano letivo (ano civil);
- nenhum começa antes do fim do bimestre anterior (começar no mesmo dia é
  aceito);
- o calendário completo tem a quantidade da política.

Feriados
--------

Os feriados de um ano somam os eventos de Feriado da SME, os feriados
fixos do catálogo (``feriado_calendario`` com tipo Fixo,
``TipoFeriado.FIXO`` em ``apps/core/constants.py``) e os móveis,
calculados pela Páscoa: Sexta-feira Santa, Páscoa e Corpus Christi. O
Carnaval depende do evento cadastrado pela COPED/SME.

Efeito de cada evento
---------------------

- Evento com letivo 1 torna o dia letivo; com letivo 2, tira o dia; com
  0, 3 ou 4, não altera.
- Reunião Pedagógica sempre tira o dia.
- Recreio nas Férias e eventos da DRE não alteram.

Decisão de cada data
--------------------

A visão cobre de 01/01 a 31/12 do ano letivo. A visão da SME usa os
eventos da SME; a de uma UE, os da SME e os da UE. Cada data recebe a
primeira decisão que se aplicar:

#. Fora de bimestre: não letiva.
#. Evento da SME que tira o dia: não letiva (a data fica travada).
#. Evento da UE que tira o dia: não letiva; o não letivo vence o letivo.
#. Evento letivo: letiva, inclusive no sábado. Em domingo ou feriado, só
   com Liberação Excepcional da UE na data.
#. Sem evento que decida: segunda a sexta letivas; sábado, domingo e
   feriado não letivos.

Quando um evento letivo não teve efeito, a data recebe um aviso, nesta
ordem de prioridade: bloqueado pela SME, não letivo prevaleceu, domingo
sem Liberação, feriado sem Liberação e evento fora do bimestre.

Dias que faltam = mínimo da política - total, nunca menor que zero.

Validação de evento
-------------------

Usada pelo CRUD de eventos antes de gravar
(``dominio/validacao_eventos.py``, ``validar_evento``):

- letivo do evento coerente com o do tipo; Reunião Pedagógica não
  letiva;
- início não depois do fim;
- evento letivo com todos os dias dentro de bimestre e fora das datas
  travadas pela SME;
- evento não letivo fora do bimestre só dos tipos Férias Docentes,
  Recreio nas Férias, Recesso e Organização, além de Feriado e
  Fechamento;
- evento letivo em feriado ou em qualquer domingo do intervalo só com
  Liberação Excepcional da UE; nesse caso, ele exige aprovação;
- Liberação Excepcional fora do período escolar só com a data confirmada;
- Fechamento de Bimestre da UE dentro do Fechamento da SME;
- Recesso, Reposição no Recesso e Fechamento da SME não passam pelas
  validações de data.

Funções públicas
----------------

.. list-table::
   :header-rows: 1

   * - Onde
     - Função
     - Para quê
   * - ``dominio/politicas_calendario.py``
     - ``obter_politica``, ``validar_bimestre``, ``validar_bimestres``
     - CRUD de períodos escolares
   * - ``dominio/feriados.py``
     - ``feriados_moveis``, ``feriados_do_ano``, ``feriados_dos_anos``
     - feriados de um ou mais anos
   * - ``dominio/validacao_eventos.py``
     - ``validar_evento``, ``exige_aprovacao``,
       ``letivo_coerente_com_tipo``
     - CRUD de eventos
   * - ``dominio/classificacao_dias.py``
     - ``classificar_calendario``, ``somar_totais``
     - decisão de cada data e totais
   * - ``repository.py``
     - ``montar_calendario``
     - calendário completo lido do banco
   * - ``services.py``
     - ``ServicoVisaoCalendario.calcular``, ``.gerar``, ``.consultar``
     - visão sem gravar, gravada e consultada
   * - ``services.py``
     - ``registrar_mudanca_no_calendario``
     - chamada pelos CRUDs na transação que gravou o dado; regera as
       visões depois do commit

Pela linha de comando::

    python manage.py gerar_visoes --calendario 95 [--ue 094765] [--sem-gravar]

Diferenças com o legado
-----------------------

A rodada anterior de comparação é referência para o comportamento anterior
à reunião de 18/11. As regras novas valem para todos os calendários; a
comparação de 2025 e 2026 será refeita depois da correção dos dados
antigos, combinada com o DBA e o arquiteto.

Banco
-----

As tabelas lidas pelo motor (``tipo_calendario``, ``periodo_escolar``,
``evento``, ``evento_tipo`` e ``feriado_calendario``) são dos CRUDs e
são lidas por SQL parametrizado em ``queries.py``. O schema vem da
variável ``BANCO_SCHEMA`` (padrão ``calendario,public``).

A visão é gravada em ``visao_calendario`` e ``visao_calendario_dia``,
criadas pela migration ``0001_initial`` do motor. No banco do DBA essas
tabelas já existem, e a migration é marcada como aplicada com
``python manage.py migrate --fake-initial``.

Decisões de 18/11
-----------------

- O Carnaval depende do cadastro da COPED/SME.
- Fechamento e Sondagem preservam a classificação da data.
- APM, Conselho de Escola e Responsáveis são informativos conforme o PDF v4.
- Conselho de Classe segue a letividade gravada, como no Novo SGP.
- Reunião Pedagógica é sempre não letiva.
- Reposição de Aula preserva a classificação de cada data,
  independentemente da letividade gravada.
- Dentro de bimestre, autorização excepcional permite evento letivo da
  UE em feriado, domingo ou dia bloqueado pela SME.
- A coincidência de eventos não gera recusa genérica.
- O calendário fica no ano civil, de 01/01 a 31/12.
- Fora do bimestre só se cadastram Férias Docentes, Recreio nas Férias,
  Recesso e Organização.
- As regras novas valem para todos os calendários; os dados antigos são
  corrigidos na base com o DBA e o arquiteto.

As dúvidas que restam estão no documento "Dúvidas sobre as regras de
contagem de dias letivos" (19/11) e no PRD da H1.
