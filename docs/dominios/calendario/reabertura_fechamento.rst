Reabertura de fechamento
========================

Na interface, a funcionalidade se chama Períodos de Fechamento
(Reabertura). A reabertura libera de novo o fechamento de bimestres de um
calendário durante um período. O app ``fechamento`` oferece listar,
consultar, cadastrar, alterar e excluir reaberturas em
``/api/v1/reaberturas/``. Os endpoints estão descritos no Swagger
(``/api/v1/docs/``).

Os dados ficam nas tabelas ``fechamento_reabertura`` e
``fechamento_reabertura_bimestre``. Código em ``apps/fechamento/``. As
regras puras ficam em ``validators.py``.

Abrangência
-----------

A DRE e a UE informadas definem o alcance da reabertura:

.. list-table::
   :header-rows: 1
   :widths: auto

   * - Abrangência
     - DRE
     - UE
   * - Toda a rede
     - vazia
     - vazia
   * - DRE
     - informada
     - vazia
   * - UE
     - informada
     - informada

Uma UE sem DRE é recusada (``UE_SEM_DRE``), e a UE precisa pertencer à
DRE informada (``UE_FORA_DA_DRE``). O MS Institucional informa se elas
existem.

O perfil ativo precisa ter o escopo na sua abrangência, com os vínculos
atuais e os históricos do MS-Abrangência:

.. list-table::
   :header-rows: 1
   :widths: auto

   * - Perfil
     - Grava
     - Consulta
     - Calendário
   * - SME
     - tudo
     - tudo
     - qualquer um
   * - DRE
     - as suas DREs e as UEs delas
     - o que grava e a rede
     - qualquer um
   * - UE
     - as suas UEs
     - o que grava, a rede e a sua DRE
     - só das suas modalidades no ano

Bimestres do calendário
-----------------------

A quantidade de bimestres depende da modalidade e do ano letivo do tipo
de calendário:

- EJA e CELP têm 2 bimestres a partir de 2022 e tinham 4 até 2021.
- As demais modalidades têm 4.

A reabertura precisa de ao menos um bimestre, sem repetição, entre 1 e a
quantidade do calendário.

Situação
--------

A situação de uma reabertura pode ser Aprovada (1), Aguardando aprovação
(2) ou Recusada (3). Uma reabertura cadastrada ou alterada por esta API
fica Aprovada em qualquer abrangência e ano. A aprovação da reabertura de
UE em calendário de outro ano fica para quando houver mensageria.

Ficam ativas as reaberturas não excluídas e não recusadas, inclusive as
que estão sem situação. Listagem, consulta, alteração e exclusão só
enxergam reaberturas ativas.

Listagem
--------

A listagem exige o calendário e traz as reaberturas de exatamente um
escopo:

- sem DRE: as de toda a rede;
- com DRE: as da DRE;
- com DRE e UE: as da UE.

O escopo não inclui os níveis abaixo: a listagem da rede não traz as
reaberturas das DREs. A ordem é por início, fim e cadastro. A paginação
segue o padrão da API: ``pagina_atual`` começa em 1, e ``tamanho_pagina``
vai de 1 a 100 (padrão 10). Cada item traz a quantidade de bimestres do
calendário.

Cadastro e alteração
--------------------

As mesmas regras valem nos dois casos:

- calendário, descrição, data de início, data de fim e bimestres são
  obrigatórios;
- o calendário, a DRE e a UE precisam existir;
- a data de início não pode ser maior que a data de fim (datas iguais são
  aceitas);
- os bimestres seguem a regra do calendário;
- o período não pode cruzar com o de outra reabertura ativa do mesmo
  calendário e do mesmo escopo. As bordas contam: terminar no dia em que
  a outra começa também é cruzar. A mensagem traz as datas da primeira
  reabertura que cruza.

Na alteração, o calendário não muda: o pedido precisa informar o
calendário atual da reabertura (``CALENDARIO_NAO_PODE_SER_ALTERADO``).
A alteração troca os bimestres pelos informados.

A reabertura não cria evento e não altera os períodos escolares nem os
períodos de fechamento.

Exclusão
--------

A exclusão é lógica e em lote, com até 100 códigos, e é tudo ou nada. Se
algum código não for de uma reabertura ativa, nada é excluído e a
resposta é 400 com ``EXCLUSAO_SEM_REGISTROS``. Códigos repetidos contam
uma vez. Quando tudo dá certo, a resposta é ``204``, sem corpo. Os
bimestres da reabertura também são excluídos.

Auditoria e mensageria
----------------------

Cadastro, alteração e exclusão gravam o nome e o RF do usuário do token.
Cada linha gravada de reabertura ou de bimestre gera uma mensagem na
Transactional Outbox (ADR-005), na mesma transação. Uma escrita recusada
não grava nada.

Permissões
----------

.. list-table::
   :header-rows: 1
   :widths: auto

   * - Operação
     - Permissão
   * - Listar e consultar
     - ``PERIODO_FECHAMENTO_REABERTURA_CONSULTA``
   * - Cadastrar
     - ``PERIODO_FECHAMENTO_REABERTURA_INCLUSAO``
   * - Alterar
     - ``PERIODO_FECHAMENTO_REABERTURA_ALTERACAO``
   * - Excluir
     - ``PERIODO_FECHAMENTO_REABERTURA_EXCLUSAO``

Uma permissão de escrita não autoriza a consulta.

Erros
-----

Todo erro traz ``codigo``, ``mensagem`` e a lista ``erros``.

.. list-table::
   :header-rows: 1
   :widths: auto

   * - Código
     - Status
     - Quando
   * - ``VALIDACAO``
     - 400
     - Campo ausente ou em formato inválido.
   * - ``PERMISSION_DENIED``
     - 403
     - Escopo ou calendário fora da abrangência do perfil.
   * - ``REABERTURA_NAO_ENCONTRADA``
     - 404
     - Reabertura inexistente, excluída ou recusada.
   * - ``CALENDARIO_NAO_ENCONTRADO``
     - 404
     - Tipo de calendário inexistente ou excluído.
   * - ``DRE_NAO_ENCONTRADA``
     - 404
     - DRE informada não existe.
   * - ``UE_NAO_ENCONTRADA``
     - 404
     - UE informada não existe.
   * - ``UE_SEM_DRE``
     - 400
     - UE informada sem DRE.
   * - ``UE_FORA_DA_DRE``
     - 400
     - UE não pertence à DRE informada.
   * - ``PERIODO_INVALIDO``
     - 400
     - Data de início maior que a data de fim.
   * - ``BIMESTRES_INVALIDOS``
     - 400
     - Bimestres vazios, repetidos ou fora do calendário.
   * - ``SOBREPOSICAO_REABERTURA``
     - 400
     - Período cruza com outra reabertura do mesmo escopo.
   * - ``CALENDARIO_NAO_PODE_SER_ALTERADO``
     - 400
     - Alteração com um calendário diferente do atual.
   * - ``EXCLUSAO_SEM_REGISTROS``
     - 400
     - Algum código do lote não é de uma reabertura ativa.
   * - ``ABRANGENCIA_INDISPONIVEL``
     - 503
     - MS-Abrangência sem resposta. Nada é gravado.
   * - ``INSTITUCIONAL_INDISPONIVEL``
     - 503
     - MS Institucional sem resposta. Nada é gravado.

Legado
------

No SME-NovoSGP, a entidade é ``FechamentoReabertura``, em
``src/SME.SGP.Dominio/Entidades/``, com os bimestres em
``FechamentoReaberturaBimestre``.
