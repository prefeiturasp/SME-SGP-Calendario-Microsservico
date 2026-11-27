Calendário Escolar
==================

O calendário é a base de tudo o que é registrado no SGP: nenhuma
atividade existe sem estar vinculada a um calendário.

Calendário escolar
------------------

Conjunto de eventos escolares vinculado a um ano civil, que determina o
funcionamento da escola durante o ano.

- Calendário anual: no mínimo 200 dias letivos.
- Calendário semestral: no mínimo 100 dias letivos.
- Não existe máximo de dias letivos.

Tipos de calendário
-------------------

Cada tipo é anual ou semestral e se vincula a uma modalidade de ensino.
Exemplos:

- Calendário 2026 para Ensino Fundamental e Médio.
- Calendário 1º Semestre 2024 para EJA Regular.

Modalidades com regras próprias: Fundamental, Médio, Infantil, EJA,
CELP e CIEJA. As diferenças entre calendários anuais e semestrais são
tratadas por políticas de domínio (ADR-002).

Eventos
-------

Registro do que acontece em um dia do calendário. Todo evento tem:

- **Tipo**: usado para validar dias letivos e contar os dias do
  calendário.
- **Nome**: texto amigável exibido no calendário. Exemplo: evento do
  tipo Reposição com o nome "Festa da Primavera".

Eventos podem ser letivos ou não letivos.

Hierarquia
----------

O calendário tem camadas: SME, DRE e UE. Cada camada superior obriga as
inferiores a seguir os eventos que criou. Se a SME define um dia como
não letivo, nenhum calendário de DRE ou UE pode torná-lo letivo.

Entidades do legado
-------------------

No SME-NovoSGP, as entidades do calendário ficam em
``src/SME.SGP.Dominio/Entidades/``:

- ``TipoCalendario``
- ``PeriodoEscolar``
- ``Evento``
- ``EventoTipo``
- ``FeriadoCalendario``


Cadastro de eventos
-------------------

O app ``eventos`` oferece listar, consultar, cadastrar, alterar e excluir
eventos de um calendário, em ``/api/v1/eventos/``. Os endpoints estão
descritos no Swagger (``/api/v1/docs/``).

Usuário
^^^^^^^

A API Key identifica o serviço que chama. O usuário que executa uma
escrita vem nos headers ``X-Usuario-Rf`` e ``X-Usuario-Nome`` e é gravado
nas colunas de auditoria. Sem o RF, a escrita é recusada com
``USUARIO_NAO_INFORMADO``.

Formato dos erros
^^^^^^^^^^^^^^^^^

Todo erro traz ``codigo``, ``mensagem`` e a lista ``erros`` com os
detalhes, como o campo e a regra de cada violação. Códigos que mudam o
status: ``EVENTO_NAO_ENCONTRADO`` e ``CALENDARIO_NAO_ENCONTRADO`` (404) e
``CONFIRMACAO_NECESSARIA`` (602). Os demais, inclusive ``VALIDACAO``, são
400.

Regras do cadastro
^^^^^^^^^^^^^^^^^^

As regras próprias do cadastro são verificadas antes do motor de dias
letivos:

- nome, calendário, tipo de evento e data de início são obrigatórios;
- o nome tem no máximo 200 caracteres e a descrição, 500;
- Reunião Pedagógica, Reunião de APM e Reunião de Conselho de Escola
  exigem descrição;
- o tipo Feriado exige o feriado;
- Fechamento do Bimestre exige ao menos um bimestre;
- tipos com início e fim exigem a data final; tipos de data única usam
  a data de início como data final;
- uma UE exige a DRE, e o nível do evento (SME, DRE ou UE) precisa ser
  um dos permitidos pelo local de ocorrência do tipo.

Em seguida, o evento é validado pelo motor de dias letivos contra o
calendário: o evento precisa ser letivo ou não letivo conforme o tipo, a
data tem de estar em um bimestre (salvo alguns tipos), e feriados,
domingos e datas travadas pela SME só aceitam evento letivo com
Liberação Excepcional. O motor também decide se o evento fica aprovado
ou aguardando aprovação.

A Liberação Excepcional fora do período escolar não é recusada: a
resposta é ``602`` e o pedido deve ser repetido com
``data_confirmada: true``.

Repetição
^^^^^^^^^

Um evento de data única pode se repetir (``recorrencia_eventos``) por
semana ou por mês:

- **Semanal**: dias da semana de 0 (domingo) a 6 (sábado), a cada N
  semanas.
- **Mensal**: em um dia do mês, ou na primeira, segunda, terceira,
  quarta ou última ocorrência de um dia da semana, a cada N meses.
  Meses sem o dia (31 em abril, por exemplo) ficam sem ocorrência.

Sem data final, a repetição vai até o fim do último bimestre. Cada data
vira um evento ligado ao original (``evento_pai_id``) e é validada como
um cadastro comum, sem a confirmação de data do original. Uma data
recusada é pulada e informada na resposta, e as demais são criadas. Uma
repetição inválida, ou com mais de 400 datas, recusa o pedido todo.

Ao alterar um evento que pertence a uma série, ``alterar_a_recorrencia_completa``
repassa nome, descrição, tipo, letivo, feriado, calendário, DRE e UE aos
eventos seguintes da série, que mantêm as próprias datas.

Cópia para outros calendários
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Com ``tipos_calendario_para_copiar``, o evento é cadastrado também nos
calendários indicados. Cada destino é validado contra o próprio
calendário, e a recusa de um destino não impede os demais. A resposta
traz uma linha por destino.

Alteração e exclusão
^^^^^^^^^^^^^^^^^^^^

Um evento aguardando aprovação, ou de tipo somente leitura, não pode ser
alterado. A exclusão é lógica e em lote.

Toda escrita avisa o calendário afetado, para que a visão de dias
letivos seja gerada de novo.

Calendário provisório
^^^^^^^^^^^^^^^^^^^^^

Enquanto o calendário completo do motor não está disponível, a variável
``EVENTOS_CALENDARIO_PROVISORIO=1`` valida os eventos contra um calendário
com o tipo e os bimestres, sem eventos nem feriados. Nesse modo, as regras
que dependem de outros eventos não encontram conflito.

.. toctree::
   :maxdepth: 1

   motor_dias_letivos
