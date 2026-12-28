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
Cada modalidade informa os códigos das modalidades pedagógicas associadas e
se exige semestre. Essa configuração define se o tipo de calendário deve ser
semestral com semestre informado ou anual sem semestre.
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

Tipos de feriado
----------------

Catálogo dos feriados usados nos calendários (tabela
``feriado_calendario``). Cadastrar um tipo de feriado não cria evento nem
vínculo com calendário: os feriados entram nos calendários por outros fluxos,
e o motor de dias letivos lê os fixos ativos.

- **Campos obrigatórios**: nome (até 50 caracteres), abrangência (Nacional,
  Estadual ou Municipal), tipo (Fixo ou Móvel), data do feriado e situação.
- **Fixo** repete o dia e o mês todo ano e é gravado no ano 1900, como no
  legado. Não pode ser 29/02. **Móvel** guarda a data completa.
- **Nome único**, sem diferenciar maiúsculas, entre os não excluídos: no Fixo,
  entre os fixos; no Móvel, no mesmo ano.
- **Listagem** traz só os ativos e não excluídos.
- **Vínculo**: tipo de feriado usado por algum evento (``evento.feriado_id``)
  não pode ser alterado, nem a situação, nem excluído.
- **Exclusão** é sempre lógica. Em lote, é tudo ou nada: se algum código
  for recusado, nenhum é excluído e as mensagens trazem o motivo de cada
  recusa.
- **Auditoria**: criação e alteração gravam nome, RF e data de quem fez.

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

A lista é paginada: ``pagina_atual`` começa em 1 (padrão 1) e
``tamanho_pagina`` vai de 1 a 100 (padrão 10). A resposta traz os itens,
o tamanho da página, o total de eventos encontrados e a página atual.

A lista começa pelo evento criado ou alterado mais recentemente. Eventos
com a mesma data de criação, como os de uma série, saem do último gravado
ao primeiro.

A lista é cumulativa por nível: sem ``dre_id``, entram só os eventos de
toda a rede; com ``dre_id``, os da rede e os da DRE; com ``dre_id`` e
``ue_id``, também os da UE. ``ue_id`` sem ``dre_id`` é recusado (400).
``eh_eventos_toda_rede`` traz só os eventos da rede, qualquer que seja a
DRE ou a UE.

O calendário e o feriado podem ser informados pela chave interna
(``tipo_calendario_id``, ``feriado_id``) ou pelo código UUID
(``tipo_calendario_uuid``, ``feriado_uuid``), inclusive nos calendários
de cópia. A lista e o detalhe devolvem os dois.

Usuário
^^^^^^^

O usuário envia o JWT do NOVO-SGP como Bearer. A API usa o perfil ativo
para verificar a permissão da ação e lê o nome e o RF do token para
gravar a autoria da escrita.

As conferências de calendário, DRE e UE ficam em
``apps/abrangencia/conferencia.py``, com ``ConferenciaAbrangencia`` e
``AbrangenciaEventos``. A resolução da abrangência do usuário fica em
``apps/abrangencia/services.py``. O app ``eventos`` consome essas regras.

A lista, o detalhe e as escritas respeitam a abrangência do perfil ativo,
consultada no MS-Abrangência com os vínculos atuais e os históricos.
Fora da abrangência, a resposta é ``403`` com o código
``PERMISSION_DENIED``; se o MS-Abrangência não responder, ``503``.

.. list-table::
   :header-rows: 1

   * - Nível do perfil
     - Grava, altera e exclui
   * - SME
     - Rede, qualquer DRE e qualquer UE.
   * - DRE
     - Só UEs das suas DREs; a UE é obrigatória.
   * - UE
     - Só as suas UEs, em calendários das modalidades do perfil.

Os perfis de UE fora da gestão (diferentes de Diretor, Assistente de
Diretor, Coordenador Pedagógico e Administrador SGP da UE) não veem os
eventos da DRE. A UE gravada precisa pertencer à DRE (``UE_FORA_DA_DRE``,
400). A lista e o detalhe informam em
``pode_alterar_excluir_por_perfil_abrangencia`` se o usuário pode alterar
e excluir o evento; a permissão da ação continua vindo do token.

Formato dos erros
^^^^^^^^^^^^^^^^^

Todo erro traz ``codigo``, ``mensagem`` e a lista ``erros`` com os
detalhes, como o campo e a regra de cada violação. Códigos que mudam o
status: ``EVENTO_NAO_ENCONTRADO``, ``CALENDARIO_NAO_ENCONTRADO`` e
``FERIADO_NAO_ENCONTRADO`` (404), ``PERMISSION_DENIED`` (403) e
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

Um evento aguardando aprovação, de tipo somente leitura ou gerado pelo
sistema (criado em nome do usuário ``Sistema``, como os feriados
registrados na criação do calendário) não pode ser alterado. A exclusão é lógica e em lote; se
algum evento do lote estiver fora da abrangência do usuário, nenhum é
excluído.

Toda escrita avisa o calendário afetado, para que a visão de dias
letivos seja gerada de novo.

.. toctree::
   :maxdepth: 1

   motor_dias_letivos
   reabertura_fechamento
   periodos_escolares
   evidencias_periodos_escolares
