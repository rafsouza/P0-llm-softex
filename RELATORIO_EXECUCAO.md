# Relatório de Execução

## Evolução por nível


**Nível Básico:** Foi construída uma aplicação recebe uma mensagem de texto via protocolo HTTP e retorna um arquivo CSV ou JSON com os eventos para ser inseridos em uma agenda virtual. A aplicação roda em container Docker e utiliza a LLM institucional para extração dos eventos. 

**Nível Intermediário:** A aplicação foi reestruturada, com separação das responsabilidades em diferentes módulo. Também foi incluída uma opção para download da saída em formato csv ou json, além da saída própria em formato textual. Foram incluídos mais situações para tratamento de erros. Documentação foi reescrita para se tornar mais clara.

**Nível Avançado:** Foram realizados ajustes de melhoria nos logs, ajustes para evitar vazamentos de conteúdos pessoais e sensíveis e refinamentos de testes. Também foram introduzidas melhorias para reconhecimentos de mais de um evento no mesmo texto, e gerar respostas mais padronizadas.  



## Decisões principais

**Escolha inicial da LLM**

Para este projeto, foi escolhida a LLM institucional como IA da solução. Como alternativa, havia também a LLM do Google Gemini. A escolha da LLM institucional foi feita por possiur mais elementos que contibuiriam para a aprendizagem: Docker, LLM em outro formato, meio para recepção de texto dentro uma aplicação web.


**Opção de download de arquivos em CSV e JSON** 

Foi inserida uma opção para download da saída da aplicação, que pode ser escolhida nos formatos CSV e JSON. Alternativamente, a saída poderia ser enviada apenas pela reposta simples. Embora a alternativa de deixar apenas a resposta possa simplificar o código, a decisão de inserir os downloads está valorizando mais a utilidade prática da solução, pois está visando uma maneira prática para o usuário inserir direatamente o resultado em uma agenda virtual.

**Separação de responsabilidade em módulos**

Como foi solicitado que as responsabilidades não ficassem misturadas em um único bloco no nível intermediário, foi realizada a separação de responsabilidade em diferentes módulos da aplicação. O código contido em app.py e client.py foi refatorado em oito módulos, cada um contedo uma única responsabilidade específica: Principal (app.py), Cliente (client.py), Configurações (config.py), Exceções (exceptions.py), Solicitação (request_builder.py), Tratamento da resposta (response_parser.py), Apresentação (presenter.py), Entradas/rotas  (gateway.py). Esta configuração se apresenta de maneira melhor que a alternativa inicial, concentrando todo o código apenas nos módulos app.py e client.py, pois configura uma boa prática de programação (Princípio da Responsabilidade Única). 


## Testes e resultados

O testes foram realizados com o comando **curl** em um terminal, alterando a *URL* e a *porta* de [**http://endereço-servidor.azure.com:porta**] com as informações fornecidas pelo servidor, e o texto marcado em [CONTEUDO] com a entrada textual apresentada en cada teste, seguindo conforme apresentado no comando abaixo: 

```bash
curl -X POST 'http://endereço-servidor.azure.com:porta/events'   -H "Content-Type: application/json"   -d '{ [CONTEUDO] }
```


| Teste | Entrada ( texto de [CONTEUDO] ) | Resultado esperado | Resultado obtido | Observação |
| :--- | :--- | :--- | :--- | :---: |
| Texto com output format e download option explicito  | "text": "Confraternização de final do ano na casa do Arnaldo, no dia 12/12. Começará às 19:30. Levar bebida de sua preferẽncia.",  "output_format": "csv",  "download": false | Código 200 e corpo da resposta com 1 evento identificado | Code: 200; Response body: [{ "titulo": "Confraternização de Final do Ano", "data_inicio": "2026-12-12", "hora_inicio": "19:30", "data_fim": "2026-12-12", "hora_fim": "20:30", "dia_inteiro": false, "local": "Casa do Arnaldo", "descricao": "Confraternização de final do ano. Levar bebida de sua preferência.", "prioridade": "média" }] |  |
| Apenas texto | "text": "O anivesrsário da Cristina será feito na casa da Isabel no sábado, com início às 14:00. Não esqueça de levar os presentes, sua presença é essencial. | Código 200 e corpo da resposta com 1 evento identificado | Code: 200; Response body: [{ "titulo": "Confraternização de Final do Ano", "data_inicio": "2026-12-12", "hora_inicio": "19:30", "data_fim": "2026-12-12", "hora_fim": "20:30", "dia_inteiro": false, "local": "Casa do Arnaldo", "descricao": "Confraternização de final do ano. Levar bebida de sua preferência.", "prioridade": "média" }] |  |
| LLM indisponível | "text": "Texto exemplo" | Erro de indispinibilidade | Code: 503; Response body: { "detail": "O servidor LLM escolhido está temporariamente indisponível (HTTP 502)." } | A requisição foi enviada antes da LLM iniciar, para forçar a saída de erro |
| Entrada inválida | "text": "FF FF FC 00 00 00 2D 18 5A C2 00 00 00 00 BF 32 AB CA 2C 04 E8" | Saída com formato inválido | Code: 502; Response body:  { "detail": "A resposta do LLM não contém informações válidas de eventos." } |  |
| Dois eventos | "text": "Reunião de fechamento do ano no dia 17 às 10:00 na sala 1. Reunião de confraternização no dia 19 às 17h na Lanchonete Delicious " | Código 200 e corpo da resposta com 2 eventos identificados | Code: 502; Response body: { "detail": "O servidor LLM retornou uma resposta vazia."} | LLM não retornou o resultado esperado |


## Falhas e limitações

**Indisponibilidade de LLM**

Ao enviar solicitações às LLMs, uma dificuldade muito comum foi a de indisponibilidade do serviço. Esta dificuladade foi identificada ao tentar enviar dados à LLM e receber os erros 503 e 504. Para tratar a situação, foram atribuidos timouts generosos (250s ou mais). Ainda assim, algumas vezes esta dificuldade persiste, devido a alta sobrecarga de solicitações que a LLM trata. 

**Resultado diferente do esperado no teste de dois eventos**

No teste 'Dois eventos' (último teste mostrado na tabela da seção anterior), a LLM retornou uma resposta vazia em vez de retornar a lista contendo dois eventos formatados. Pelo fato do resultado ter retornado vazio, possívelmente a LLM não realizou o processamento necessário para o teste em questão. Isto possívelmente pode ter ocorrido por limitação de processamento do uso da LLM ou por ter ultrapassado o número de tokens disponíveis.


## Uso de IA no desenvolvimento

Neste projeto , a ferramenta de IA Google Gemini foi utilizada para auxiliar na construção do código fonte. Foi solicitada à ferramenta, inicialmente, para criar um código em Python que extraísse informações de uma entrada textual através de uma LLM interna que rodasse em container Docker, apresentasse separação de CLI e cliente HTTP; e que apresentasse como saída alternativa, além da saída textual, o download em formato csv e json. Não foram apresentados dados sobre a LLM interna. Posteriormente foi solicitado que a aplicação separasse a aplicação em módulos com responsabilidades separadas. Também foi solicitado a criação de testes offline através do pytest.
O código de cada módulo solicitado, assim como os testes foram aprovitados para a criação do projeto, com correções pontuais de determinados trechos de código. As informações exclusivas da LLM interna também foram introduzidas posteriormete no código, para não serem usadas para o treinamento da IA do Gemini. 
O resultado foi verificada, primeiramente, através da execução dos testes offline do pytest. Posteriormente, foram realizados testes locais (sem acesso à LLM) rodando a aplicação pelo uvicorn. Os testes finais (com a LLM institucional) foram feitos com o upload da aplicação em container no Devel LLM Portal.  


## Reflexão final

No decorrer do projeto, uma imensa carga de aprendizado foi obtida, uma vez que não tive contato antes com a maioria das informações, ferramentas, processos e algumas bibliotecas em Python anteriormente. Nunca tive oportunidade de participar do desenvolvimento completo de uma solução de maneira formal e técnica, e vejo isto como meu principal aprendizado neste projeto. A competência mais desenvolvida foi a de manuseiio de uma LLM interna, este conceito foi muito novo para mim. Alguns aspectos ainda precisam ser melhorados, como a melhorar minha capacitação técnica e aprender mais sobre LLMs.     
