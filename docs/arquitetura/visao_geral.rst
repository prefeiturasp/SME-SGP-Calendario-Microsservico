Visão geral
===========

Objetivo
--------

Gerenciar o calendário escolar da Rede Municipal de Ensino: definição,
manutenção e disponibilização dos calendários letivos para SME, COPED,
DRE, UE, professores e sistemas do ecossistema SGP.

O domínio contempla calendários, períodos escolares (bimestres,
trimestres e semestres), eventos, feriados, pontos facultativos,
fechamentos, reaberturas, cálculo de dias letivos e auditoria das
alterações.

Papel na arquitetura
--------------------

O microsserviço do Calendário Escolar implementa as regras de negócio
e gerencia o acesso ao banco ``SGP_CALENDARIO_DB``. A API atende às
requisições HTTP e o Celery Worker executa tarefas em segundo plano.

.. code-block:: text

   SME-SGP-Calendario-Microfrontend (ReactJS)
           |
           v
   SME-SGP-Calendario-BFF (Django)
           |  API Key
           v
   SME-SGP-Calendario-Microsservico ---> SGP_CALENDARIO_DB
           |                                  |
           |                        Transactional Outbox
           |                                  v
           |                              RabbitMQ
           |                                  |
           v                                  v
   Consumidores REST             SyncWorker ---> SGP_DB (legado)

Processamento assíncrono
------------------------

A API e o ``SGP-Calendario-Api-Celery-Worker`` usam a mesma imagem e
rodam em processos separados. A API envia as tarefas do Celery para
uma fila no KeyDB. O worker consome essa fila e executa as tarefas.
O Flower acompanha os workers e as tarefas pelos eventos do Celery.

.. code-block:: text

   API do Calendário -> KeyDB (fila de tarefas) -> Celery Worker
   Celery Worker -> KeyDB (eventos do Celery) -> Flower

O RabbitMQ continua responsável pela entrega das mensagens da
Transactional Outbox para a integração com o legado.

Componentes do domínio
----------------------

.. list-table::
   :header-rows: 1
   :widths: auto

   * - Componente
     - Responsabilidade
   * - SME-SGP-Calendario-Microfrontend
     - Interface do domínio, integrada ao portal NOVO-SGP.
   * - SME-SGP-Calendario-BFF
     - Agregação e adaptação de APIs para o frontend.
   * - SME-SGP-Calendario-Microsservico
     - Regras de negócio e persistência do domínio.
   * - SGP-Calendario-Api-Celery-Worker
     - Execução das tarefas assíncronas da API do Calendário.
   * - SME-SGP-Calendario-SyncWorker
     - Sincronização com o banco legado.
   * - SME-SGP-Calendario-ProjectionWorker
     - Atualização de projeções e consultas agregadas.

O PostgreSQL armazena os dados do domínio. O KeyDB atua como broker
do Celery e o RabbitMQ atende à integração com o legado. A arquitetura
prevê também o Apache Airflow para cargas e reconciliações e o
SME-Identidade para autenticação.

Integrações
-----------

.. list-table::
   :header-rows: 1
   :widths: auto

   * - Sistema
     - Finalidade
   * - NOVO-SGP legado
     - Compatibilidade durante a migração.
   * - PAP
     - Consumo de períodos escolares.
   * - Frequência
     - Consulta de períodos e dias letivos.
   * - Planejamento
     - Consumo do calendário acadêmico.
   * - Portal Família
     - Consulta de eventos acadêmicos.
   * - Comunicados
     - Consumo de eventos do calendário.

Limites de responsabilidade
---------------------------

- O domínio é o dono exclusivo dos dados de calendário.
- Nenhum sistema externo acessa o banco diretamente: toda integração é
  por API REST ou por eventos no RabbitMQ.
- Os eventos de integração são publicados via Transactional Outbox.
- O comportamento funcional do legado é preservado.

Estratégia de migração
----------------------

A migração segue o padrão Strangler Fig, em fases:

#. Extração do frontend.
#. Introdução do BFF (pode ser feita depois).
#. Extração do domínio Calendário.
#. Introdução da mensageria.
#. Sincronização com o legado.
#. Substituição gradual dos consumidores.
#. Desativação do módulo legado.

Durante a coexistência, o ``SGP_DB`` continua ativo, mas a fonte oficial
do domínio é o ``SGP_CALENDARIO_DB``.

Camadas da aplicação
--------------------

Cada requisição passa pelas camadas na mesma ordem:

.. code-block:: text

   HTTP -> api/views.py -> services.py -> repository.py -> models.py

- ``apps/core``: autenticação, autorização por ação e endpoint de health.
- ``apps/abrangencia``: consulta ao MS-Abrangência, resolução do usuário e
  conferências de acesso, inclusive as regras específicas dos eventos.
- ``apps/calendario``: domínio do Calendário Escolar.
- ``apps/eventos``: eventos do Calendário Escolar.
- ``apps/motor_dias_letivos``: cálculo e visão dos dias letivos de cada
  calendário da SME e da UE.
- ``apps/fechamento``: abertura e reabertura de fechamento de bimestres
  (Períodos de Fechamento - Reabertura).

Proteção das rotas de usuário
-----------------------------

Tipos de calendário, tipos de feriado, bimestres, eventos, tipos de
evento e reaberturas exigem ``Authorization: Bearer <token do NOVO-SGP>``.

A consulta de modalidades exige um Bearer válido e aceita um perfil
sem permissões. O NOVO-SGP pode omitir ``roles`` se o perfil não tiver
permissões ou enviar um único ID.

Os CRUDs herdam de ``ViewAutenticadaComPermissao``. Cada método informa as
permissões aceitas com ``@exige_permissao``. Para uma rota que só exige
Bearer válido, use ``ViewAutenticada``. Na consulta
de tipos de calendário, por exemplo, consultar tipo de calendário escolar
ou consultar evento autoriza a operação. Em tipos de feriado, o POST e o
PUT aceitam as permissões de incluir ou alterar tipo de feriado.
Depois de validar o token, o autenticador lê o login, o perfil e suas permissões.
O nome e o RF do token são usados na auditoria.

O middleware confere a proteção declarada após o CORS. Credencial ausente ou inválida
recebe 401. O perfil sem permissão recebe 403.
