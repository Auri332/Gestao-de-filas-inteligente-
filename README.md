# Sistema de Gestao de Filas com Branch and Bound

Sistema web desenvolvido em Python e Flask para otimizar o atendimento de clientes em multiplos balcoes. O projeto usa o algoritmo Branch and Bound para encontrar uma distribuicao eficiente dos clientes, reduzindo o tempo medio de espera e respeitando prioridades e SLAs.

## Resumo do Projeto

O sistema simula uma fila de atendimento onde cada cliente possui:

- identificador;
- tempo de chegada;
- tempo estimado de atendimento;
- prioridade de 1 a 5;
- SLA, ou seja, tempo maximo aceitavel de espera.

A partir desses dados, o sistema decide em que ordem os clientes devem ser atendidos e em qual balcao cada um deve ser colocado.

O objetivo principal e minimizar o custo total da espera:

```text
custo = espera_do_cliente * prioridade_do_cliente
```

Assim, clientes mais prioritarios têm maior peso na otimizacao.

## Principais Funcionalidades

- Cadastro/editacao de clientes pela interface web.
- Definicao da quantidade de balcoes.
- Otimizacao com Branch and Bound.
- Comparacao entre Branch and Bound e FIFO.
- Comparacao com uma heuristica simples por prioridade.
- Poda por custo.
- Poda por violacao de SLA.
- Poda por dominancia de estados repetidos.
- Visualizacao do resultado em grafico de Gantt.
- Exibicao de metricas como tempo medio de espera, nos explorados e eficiencia da poda.
- API Flask para obter o cenario padrao ou otimizar cenarios personalizados.

## Onde Entra o Branch and Bound

O algoritmo principal esta no ficheiro:

```text
fila_bnb_gantt.py
```

Dentro da classe:

```python
class QueueScheduler:
```

No metodo:

```python
def branch_and_bound(self):
```

O funcionamento geral e:

1. Cria uma solucao inicial usando FIFO e uma heuristica gulosa.
   Tambem usa uma heuristica por prioridade como candidata inicial.
2. Cria o no raiz da arvore de decisao.
3. Usa uma Min-Heap para explorar primeiro o ramo com menor `lower_bound`.
4. Gera novos ramos tentando colocar cada cliente restante em cada balcao.
5. Calcula o limite inferior de cada ramo.
6. Descarta ramos que nao podem melhorar a melhor solucao atual.
7. Descarta ramos que violam SLA.
8. Continua ate encontrar a melhor solucao viavel.

## Estrutura do Projeto

```text
.
├── app.py
├── fila_bnb_gantt.py
├── requirements.txt
├── static/
│   ├── app.js
│   └── styles.css
└── templates/
    └── index.html
```

Descricao dos ficheiros:

```text
app.py
```

Servidor Flask. Define as rotas da aplicacao e chama o motor de simulacao.

```text
fila_bnb_gantt.py
```

Contem as classes principais, a validacao dos dados, FIFO, heuristica gulosa, Branch and Bound, metricas e preparacao da resposta para a interface.

```text
templates/index.html
```

Estrutura HTML da pagina.

```text
static/app.js
```

Codigo JavaScript da interface. Envia dados para o backend e desenha os resultados.

```text
static/styles.css
```

Estilos visuais do sistema.

```text
requirements.txt
```

Dependencias Python necessarias para executar o projeto.

## Requisitos

- Python 3.10 ou superior.
- Flask.
- Navegador web moderno.

O projeto nao precisa de base de dados.

## Como Instalar

Na pasta do projeto, crie um ambiente virtual:

```powershell
python -m venv .venv
```

Ative o ambiente virtual no Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Instale as dependencias:

```powershell
pip install -r requirements.txt
```

## Como Rodar o Sistema

Execute o servidor Flask:

```powershell
python app.py
```

Depois abra no navegador:

```text
http://127.0.0.1:5000/
```

## Como Testar Pelo Terminal

Tambem e possivel executar apenas a simulacao, sem abrir a interface web:

```powershell
python fila_bnb_gantt.py
```

Esse comando mostra no terminal:

- espera media com Branch and Bound;
- espera media com FIFO;
- quantidade de nos explorados;
- quantidade de podas;
- forca bruta teorica;
- ordem cronologica de atendimento.

## Rotas da API

### GET `/api/resultado`

Retorna o cenario padrao ja otimizado.

Exemplo:

```text
http://127.0.0.1:5000/api/resultado
```

### POST `/api/otimizar`

Recebe um cenario personalizado em JSON e retorna a solucao otimizada.

Exemplo de corpo JSON:

```json
{
  "counters": 2,
  "clients": [
    {
      "id": "C1",
      "arrival_time": 0,
      "service_time": 10,
      "priority": 5,
      "sla_deadline": 12
    },
    {
      "id": "C2",
      "arrival_time": 3,
      "service_time": 6,
      "priority": 3,
      "sla_deadline": 15
    }
  ]
}
```

## Metricas Mostradas no Sistema

```text
Espera media B&B
```

Tempo medio de espera usando a solucao otimizada.

```text
Espera media FIFO
```

Tempo medio de espera usando fila tradicional.

```text
Espera media Prioridade
```

Tempo medio de espera usando uma regra simples: clientes de maior prioridade sao atendidos primeiro.

```text
Melhoria vs FIFO
```

Percentual de reducao da espera media em relacao ao FIFO.

```text
Nos explorados
```

Quantidade de estados analisados pelo Branch and Bound.

```text
Podas custo/SLA
```

Quantidade de ramos descartados por custo e por violacao de SLA.

```text
Forca bruta teorica
```

Quantidade aproximada de possibilidades se todas fossem testadas:

```text
n! * m^n
```

Onde `n` e o numero de clientes e `m` e o numero de balcoes.

```text
Reducao da busca
```

Percentual do espaco de busca evitado pelo Branch and Bound.

## Observacoes Importantes

- O sistema limita cenarios personalizados a no maximo 11 clientes para manter a resposta em tempo real.
- Se todos os caminhos possiveis violarem SLA, a API retorna erro informando que nao existe solucao viavel.
- FIFO e usado apenas como comparacao, nao como solucao final.
- A heuristica por prioridade tambem e apenas comparativa; ela nao garante solucao otima.
- O grafico de Gantt ajuda a verificar visualmente a ordem de atendimento em cada balcao.

## Comandos Uteis

Verificar se os ficheiros Python compilam:

```powershell
python -m py_compile app.py fila_bnb_gantt.py
```

Executar a aplicacao:

```powershell
python app.py
```

Executar somente a simulacao:

```powershell
python fila_bnb_gantt.py
```
