from __future__ import annotations

import heapq
import math
import time
from dataclasses import dataclass
from itertools import count
from typing import Dict, List, Optional, Tuple


# ============================================================
# 1) MODELOS DE DADOS
# ============================================================
# Estas classes representam as "coisas" do problema:
# - Client: quem precisa ser atendido.
# - Counter: o balcao/atendente.
# - Assignment: o atendimento ja marcado no tempo.
# - Scenario: o conjunto completo de clientes e balcoes.
# - SearchNode: um estado parcial usado na arvore Branch and Bound.


@dataclass(frozen=True)
class Client:
    """Dados de um cliente que precisa de atendimento."""

    id: str
    service_time: float
    priority: int
    arrival_time: float = 0.0
    sla_deadline: Optional[float] = None

    def __post_init__(self) -> None:
        # Validacao feita logo ao criar o cliente. Assim o algoritmo
        # nunca recebe dados impossiveis, como prioridade fora de 1..5.
        if not self.id.strip():
            raise ValueError("O cliente precisa de um identificador.")
        if self.service_time <= 0:
            raise ValueError(f"{self.id}: o tempo de atendimento deve ser positivo.")
        if self.arrival_time < 0:
            raise ValueError(f"{self.id}: a chegada nao pode ser negativa.")
        if not 1 <= self.priority <= 5:
            raise ValueError(f"{self.id}: a prioridade deve estar entre 1 e 5.")
        if self.sla_deadline is not None and self.sla_deadline < 0:
            raise ValueError(f"{self.id}: o SLA nao pode ser negativo.")


@dataclass(frozen=True)
class Counter:
    """Balcao/atendente disponivel para receber clientes."""

    id: str
    available_from: float = 0.0


@dataclass(frozen=True)
class Assignment:
    """Resultado de colocar um cliente num balcao em certo intervalo."""

    client_id: str
    counter_id: str
    arrival: float
    start: float
    end: float
    service_time: float
    priority: int
    sla_deadline: Optional[float]
    wait: float


@dataclass(frozen=True)
class Scenario:
    clients: Tuple[Client, ...]
    counters: Tuple[Counter, ...]


@dataclass(frozen=True)
class SearchNode:
    """Estado parcial da arvore de decisao do Branch and Bound."""

    assigned: Tuple[int, ...]
    counter_loads: Tuple[float, ...]
    cost: float
    lower_bound: float
    assignments: Tuple[Assignment, ...]


def default_scenario() -> Scenario:
    """Cenario usado quando a pagina abre pela primeira vez."""

    # Este exemplo tambem serve como demonstracao academica:
    # ha clientes com tempos, prioridades e SLAs diferentes.
    return Scenario(
        clients=(
            Client("C1", service_time=10, priority=2, arrival_time=0, sla_deadline=18),
            Client("C2", service_time=25, priority=5, arrival_time=5, sla_deadline=10),
            Client("C3", service_time=5, priority=3, arrival_time=10, sla_deadline=14),
            Client("C4", service_time=15, priority=4, arrival_time=0, sla_deadline=12),
            Client("C5", service_time=20, priority=2, arrival_time=12, sla_deadline=24),
            Client("C6", service_time=8, priority=5, arrival_time=7, sla_deadline=9),
            Client("C7", service_time=6, priority=1, arrival_time=16, sla_deadline=30),
            Client("C8", service_time=12, priority=4, arrival_time=14, sla_deadline=16),
        ),
        counters=(Counter("Balcao 1"), Counter("Balcao 2"), Counter("Balcao 3")),
    )


def parse_scenario(data: Dict[str, object]) -> Scenario:
    """Converte o JSON recebido da interface para objetos do sistema."""

    # O frontend envia um JSON simples. Aqui transformamos esse JSON em
    # objetos Python validados, para o resto do codigo trabalhar com tipos claros.
    raw_clients = data.get("clients", [])
    raw_counters = data.get("counters", 3)

    if not isinstance(raw_clients, list) or not raw_clients:
        raise ValueError("Informe pelo menos um cliente.")

    clients: List[Client] = []
    for index, item in enumerate(raw_clients, start=1):
        # Cada item da lista precisa representar um cliente.
        if not isinstance(item, dict):
            raise ValueError("Cada cliente deve ser um objeto.")

        raw_sla = item.get("sla_deadline")
        # Aceitamos nomes vindos do frontend atual e tambem nomes antigos
        # em portugues, para nao quebrar compatibilidade.
        clients.append(
            Client(
                id=str(item.get("id") or f"C{index}"),
                arrival_time=float(item.get("arrival_time", item.get("chegada_min", 0))),
                service_time=float(item.get("service_time", item.get("atendimento_min", 1))),
                priority=int(item.get("priority", item.get("prioridade", 1))),
                sla_deadline=None if raw_sla in (None, "") else float(raw_sla),  # type: ignore[arg-type]
            )
        )

    if isinstance(raw_counters, list):
        # Caso o frontend envie uma lista de balcoes, respeitamos os nomes.
        counters = tuple(
            Counter(
                id=str(item.get("id") or f"Balcao {i + 1}") if isinstance(item, dict) else str(item),
                available_from=float(item.get("available_from", 0)) if isinstance(item, dict) else 0.0,
            )
            for i, item in enumerate(raw_counters)
        )
    else:
        # Caso o frontend envie apenas um numero, criamos Balcao 1, 2, 3...
        counters = tuple(Counter(f"Balcao {i + 1}") for i in range(int(raw_counters)))

    # Regras de seguranca antes de rodar a otimizacao.
    if not counters:
        raise ValueError("Informe pelo menos um balcao.")
    if len(clients) > 11:
        raise ValueError("Use no maximo 11 clientes para manter a resposta em tempo real.")

    return Scenario(tuple(clients), counters)


class QueueScheduler:
    """Resolve o problema de fila e tambem monta os dados para a tela."""

    def __init__(self, scenario: Scenario):
        # Guardamos o cenario inteiro e tambem atalhos para clientes/balcoes,
        # porque essas listas sao usadas muitas vezes durante a busca.
        self.scenario = scenario
        self.clients = scenario.clients
        self.counters = scenario.counters

        # Contadores usados no painel de resultados para provar a eficiencia
        # do Branch and Bound em relacao a uma busca por forca bruta.
        self.nodes_explored = 0
        self.nodes_generated = 0
        self.pruned_by_cost = 0
        self.pruned_by_sla = 0

    def schedule_fifo(self) -> List[Assignment]:
        # FIFO: quem chega primeiro entra primeiro.
        # Serve como comparacao contra a solucao otimizada.
        return self._simple_schedule(
            sorted(self.clients, key=lambda client: (client.arrival_time, client.id))
        )

    def schedule_by_priority(self) -> List[Assignment]:
        # Heuristica inspirada no codigo proposto:
        # atende primeiro clientes de maior prioridade e usa a chegada como desempate.
        #
        # Importante: isto nao substitui o Branch and Bound, porque nao testa
        # todas as combinacoes viaveis nem garante a melhor solucao. Serve como
        # comparacao simples e facil de explicar.
        return self._simple_schedule(
            sorted(self.clients, key=lambda client: (-client.priority, client.arrival_time, client.id))
        )

    def schedule_greedy(self) -> List[Assignment]:
        # Solucao gulosa: nao garante otimo, mas cria uma boa solucao inicial.
        # Essa solucao inicial vira o "melhor custo conhecido" e ajuda a podar
        # ramos ruins mais cedo no Branch and Bound.
        return self._simple_schedule(
            sorted(
                self.clients,
                key=lambda client: (
                    client.sla_deadline if client.sla_deadline is not None else float("inf"),
                    -client.priority,
                    client.service_time,
                    client.arrival_time,
                    client.id,
                ),
            )
        )

    def _simple_schedule(self, ordered_clients: List[Client]) -> List[Assignment]:
        # Agenda uma lista de clientes ja ordenada.
        # A regra e simples: cada cliente vai para o balcao que ficar livre primeiro.
        loads = [counter.available_from for counter in self.counters]
        assignments: List[Assignment] = []

        for client in ordered_clients:
            # Escolhe o balcao com menor carga/tempo de disponibilidade.
            counter_index = min(range(len(loads)), key=lambda idx: (loads[idx], idx))

            # O atendimento so pode comecar depois da chegada do cliente
            # e depois do balcao estar livre.
            start = max(client.arrival_time, loads[counter_index])
            end = start + client.service_time

            # Atualiza a carga do balcao e guarda o atendimento.
            loads[counter_index] = end
            assignments.append(self._assignment(client, counter_index, start, end))

        return assignments

    def _assignment(self, client: Client, counter_index: int, start: float, end: float) -> Assignment:
        # Monta um atendimento completo, incluindo o tempo de espera.
        return Assignment(
            client_id=client.id,
            counter_id=self.counters[counter_index].id,
            arrival=client.arrival_time,
            start=start,
            end=end,
            service_time=client.service_time,
            priority=client.priority,
            sla_deadline=client.sla_deadline,
            wait=max(0.0, start - client.arrival_time),
        )

    def _cost(self, assignments: Tuple[Assignment, ...] | List[Assignment]) -> float:
        # Funcao objetivo do sistema:
        # custo = soma(espera do cliente * prioridade do cliente).
        # Assim, atrasar um cliente de prioridade 5 pesa mais que atrasar prioridade 1.
        return sum(item.priority * item.wait for item in assignments)

    def _metrics(self, assignments: Tuple[Assignment, ...] | List[Assignment]) -> Dict[str, float]:
        # Metricas usadas pela interface: espera total, espera media e makespan.
        # Makespan e o tempo em que o ultimo atendimento termina.
        total_wait = sum(item.wait for item in assignments)
        return {
            "total_wait": total_wait,
            "average_wait": total_wait / len(assignments) if assignments else 0.0,
            "makespan": max((item.end for item in assignments), default=0.0),
        }

    def _lower_bound(self, assigned: Tuple[int, ...], counter_loads: Tuple[float, ...], current_cost: float) -> float:
        # Lower bound = uma estimativa otimista do menor custo possivel
        # a partir deste estado parcial.
        #
        # Ele e "otimista" porque imagina que todos os clientes restantes
        # poderiam usar o balcao que fica livre mais cedo, ignorando conflitos
        # entre eles. Por isso, nunca deve ficar acima do custo real minimo.
        assigned_set = set(assigned)
        first_available_counter = min(counter_loads)
        lower_bound = current_cost

        for index, client in enumerate(self.clients):
            if index in assigned_set:
                continue
            # Estimativa de inicio ideal para este cliente restante.
            optimistic_start = max(client.arrival_time, first_available_counter)
            lower_bound += client.priority * max(0.0, optimistic_start - client.arrival_time)

        return lower_bound

    def _initial_solution(self) -> Tuple[float, Tuple[Assignment, ...]]:
        # Antes de explorar a arvore, procuramos uma solucao completa rapida.
        # Isso da ao B&B um limite superior inicial para comparar e podar.
        valid_solutions = []
        for solution in (self.schedule_fifo(), self.schedule_by_priority(), self.schedule_greedy()):
            # Uma solucao inicial so pode ser usada se respeitar todos os SLAs.
            if all(item.sla_deadline is None or item.wait <= item.sla_deadline for item in solution):
                valid_solutions.append(tuple(solution))

        if not valid_solutions:
            # Ainda pode haver solucao viavel, mesmo que FIFO/gulosa falhem.
            # Por isso retornamos infinito e deixamos o B&B procurar.
            return float("inf"), ()

        # Entre FIFO e gulosa, ficamos com a de menor custo.
        best = min(valid_solutions, key=self._cost)
        return self._cost(best), best

    def branch_and_bound(self) -> Dict[str, object]:
        # Inicio da otimizacao principal.
        # Esta funcao devolve a melhor distribuicao encontrada, mais metricas.
        start_time = time.perf_counter()
        total_clients = len(self.clients)

        # Melhor solucao conhecida ate agora. Se FIFO/gulosa forem validas,
        # elas ajudam a cortar ramos desde o inicio.
        best_cost, best_assignments = self._initial_solution()

        # No raiz: ainda nao alocamos nenhum cliente.
        initial_loads = tuple(counter.available_from for counter in self.counters)
        root = SearchNode(
            assigned=(),
            counter_loads=initial_loads,
            cost=0.0,
            lower_bound=self._lower_bound((), initial_loads, 0.0),
            assignments=(),
        )

        # Min-Heap usada para Best-First Search.
        # O primeiro elemento da tupla e o lower_bound, entao o Python sempre
        # retira primeiro o estado mais promissor.
        order = count()
        heap: List[Tuple[float, float, int, SearchNode]] = []
        heapq.heappush(heap, (root.lower_bound, root.cost, next(order), root))

        self.nodes_generated = 1

        # Guarda estados ja vistos. Se chegarmos ao mesmo conjunto de clientes
        # e mesmas cargas dos balcoes com custo pior, esse estado nao compensa.
        known_states: Dict[Tuple[int, Tuple[float, ...]], float] = {}

        while heap:
            # 1. Escolhe o no parcial mais promissor.
            _, _, _, node = heapq.heappop(heap)
            self.nodes_explored += 1

            # 2. Poda por custo:
            # se nem a estimativa otimista consegue melhorar a melhor solucao,
            # nao vale a pena expandir este ramo.
            if node.lower_bound >= best_cost:
                self.pruned_by_cost += 1
                continue

            # 3. Se todos os clientes ja foram alocados, temos uma solucao completa.
            if len(node.assigned) == total_clients:
                if node.cost < best_cost:
                    best_cost = node.cost
                    best_assignments = node.assignments

                # Como a heap esta ordenada por lower_bound, se o proximo no
                # ja nao pode melhorar, podemos encerrar com garantia de otimo.
                if not heap or heap[0][0] >= best_cost:
                    break
                continue

            # 4. Lista os clientes ainda nao alocados.
            assigned_set = set(node.assigned)
            remaining_clients = [idx for idx in range(total_clients) if idx not in assigned_set]

            # A ordem de geracao favorece clientes prioritarios e chegadas mais cedo.
            # Isso nao altera a garantia de otimo, apenas ajuda a encontrar bons ramos antes.
            remaining_clients.sort(
                key=lambda idx: (
                    -self.clients[idx].priority,
                    self.clients[idx].arrival_time,
                    self.clients[idx].service_time,
                    self.clients[idx].id,
                )
            )

            # 5. Ramificacao:
            # para cada cliente restante, tentamos coloca-lo em cada balcao possivel.
            for client_index in remaining_clients:
                client = self.clients[client_index]
                equivalent_counters = set()

                for counter_index, available in enumerate(node.counter_loads):
                    # Balcoes livres no mesmo instante geram ramos simetricos.
                    availability_key = round(available, 6)
                    if availability_key in equivalent_counters:
                        continue
                    equivalent_counters.add(availability_key)

                    # Calcula quando o cliente comecaria e quanto esperaria
                    # se fosse colocado neste balcao.
                    start = max(client.arrival_time, available)
                    wait = max(0.0, start - client.arrival_time)

                    # 6. Poda por SLA:
                    # se esta escolha ja estoura o SLA do cliente, o ramo e invalido.
                    if client.sla_deadline is not None and wait > client.sla_deadline:
                        self.pruned_by_sla += 1
                        continue

                    # Atualiza a carga do balcao apos atender este cliente.
                    end = start + client.service_time
                    new_loads = list(node.counter_loads)
                    new_loads[counter_index] = end
                    new_loads_tuple = tuple(new_loads)

                    # Atualiza o caminho parcial: mais um cliente foi alocado.
                    new_assigned = node.assigned + (client_index,)
                    new_cost = node.cost + client.priority * wait
                    new_lower_bound = self._lower_bound(new_assigned, new_loads_tuple, new_cost)

                    # 7. Nova poda por custo, agora no filho gerado.
                    if new_lower_bound >= best_cost:
                        self.pruned_by_cost += 1
                        continue

                    # 8. Poda por dominancia:
                    # se ja existe outro caminho que alocou os mesmos clientes,
                    # deixou os balcoes com as mesmas cargas e custou menos,
                    # este caminho nunca sera melhor.
                    state_key = (
                        sum(1 << idx for idx in new_assigned),
                        tuple(sorted(round(load, 6) for load in new_loads_tuple)),
                    )
                    if known_states.get(state_key, float("inf")) <= new_cost:
                        self.pruned_by_cost += 1
                        continue
                    known_states[state_key] = new_cost

                    # 9. Cria o filho e coloca na heap para exploracao futura.
                    assignment = self._assignment(client, counter_index, start, end)
                    child = SearchNode(
                        assigned=new_assigned,
                        counter_loads=new_loads_tuple,
                        cost=new_cost,
                        lower_bound=new_lower_bound,
                        assignments=node.assignments + (assignment,),
                    )
                    heapq.heappush(heap, (child.lower_bound, child.cost, next(order), child))
                    self.nodes_generated += 1

        # Se terminou sem solucao, os SLAs informados tornam o problema inviavel.
        if not best_assignments:
            raise ValueError("Nenhuma solucao viavel respeita os SLAs informados.")

        # Calcula metricas finais para o relatorio e para a interface.
        metrics = self._metrics(best_assignments)

        # Quantidade teorica de combinacoes se fossemos testar tudo por forca bruta:
        # n! ordens possiveis * m^n escolhas de balcao.
        brute_force = math.factorial(total_clients) * (len(self.counters) ** total_clients)

        return {
            "assignments": list(best_assignments),
            "custo_total": best_cost,
            "espera_media": metrics["average_wait"],
            "espera_total": metrics["total_wait"],
            "makespan": metrics["makespan"],
            "tempo_execucao_ms": (time.perf_counter() - start_time) * 1000.0,
            "nos_explorados": self.nodes_explored,
            "nos_gerados": self.nodes_generated,
            "podas_custo": self.pruned_by_cost,
            "podas_sla": self.pruned_by_sla,
            "forca_bruta_combinacoes": brute_force,
            "eficiencia": {
                "reducoes": max(0.0, 1.0 - (self.nodes_explored / brute_force)) if brute_force else 0.0,
            },
        }

    def payload(self) -> Dict[str, object]:
        # Esta funcao prepara a resposta no formato que o JavaScript espera.
        # Ela nao resolve uma segunda vez: apenas pega o resultado do B&B,
        # calcula FIFO/prioridade para comparacao e organiza tudo em dicionarios.
        bnb = self.branch_and_bound()
        fifo = self.schedule_fifo()
        priority_schedule = self.schedule_by_priority()
        bnb_assignments: List[Assignment] = bnb["assignments"]  # type: ignore[assignment]

        # Metricas principais da solucao otimizada.
        bnb_metrics = {
            "custo_total": float(bnb["custo_total"]),
            "espera_media": float(bnb["espera_media"]),
        }

        # Metricas da abordagem FIFO, usada como referencia simples.
        fifo_metrics = self._metrics(fifo)
        fifo_cost = self._cost(fifo)

        # Metricas da heuristica por prioridade proposta pelo utilizador.
        priority_metrics = self._metrics(priority_schedule)
        priority_cost = self._cost(priority_schedule)

        # Percentual de melhoria: quanto a espera media do B&B ficou menor
        # do que a espera media do FIFO.
        improvement = 0.0
        if fifo_metrics["average_wait"] > 0:
            improvement = 1.0 - (bnb_metrics["espera_media"] / fifo_metrics["average_wait"])

        # Facilita montar a tabela "cliente -> resultado".
        assigned_by_client = {item.client_id: item for item in bnb_assignments}

        return {
            # Devolvemos o cenario tambem para a tela poder preencher os campos.
            "scenario": {
                "clients": [
                    {
                        "id": client.id,
                        "arrival_time": client.arrival_time,
                        "service_time": client.service_time,
                        "priority": client.priority,
                        "sla_deadline": client.sla_deadline,
                    }
                    for client in self.clients
                ],
                "counters": [
                    {"id": counter.id, "available_from": counter.available_from}
                    for counter in self.counters
                ],
            },
            # Resumo geral da solucao B&B.
            "num_balcoes": len(self.counters),
            "ordem_global": [item.client_id for item in sorted(bnb_assignments, key=lambda item: (item.start, item.end))],
            "custo_total": bnb_metrics["custo_total"],
            "espera_media": bnb_metrics["espera_media"],
            "espera_total": float(bnb["espera_total"]),
            "makespan": float(bnb["makespan"]),
            "tempo_execucao_ms": float(bnb["tempo_execucao_ms"]),
            "nos_explorados": int(bnb["nos_explorados"]),
            "nos_gerados": int(bnb["nos_gerados"]),
            "podas_custo": int(bnb["podas_custo"]),
            "podas_sla": int(bnb["podas_sla"]),
            "forca_bruta_combinacoes": int(bnb["forca_bruta_combinacoes"]),
            "eficiencia": bnb["eficiencia"],

            # Dados organizados por balcao para desenhar o grafico de Gantt.
            "balcoes": self._for_gantt(bnb_assignments),

            # Dados por cliente para a tabela de espera individual e SLA.
            "clientes": [
                {
                    "id": client.id,
                    "chegada_min": client.arrival_time,
                    "atendimento_min": client.service_time,
                    "prioridade": client.priority,
                    "sla_deadline": client.sla_deadline,
                    "balcao": assigned_by_client[client.id].counter_id,
                    "inicio": assigned_by_client[client.id].start,
                    "fim": assigned_by_client[client.id].end,
                    "espera_min": assigned_by_client[client.id].wait,
                    "sla_ok": client.sla_deadline is None or assigned_by_client[client.id].wait <= client.sla_deadline,
                }
                for client in self.clients
            ],
            # Resultado FIFO para a comparacao visual e numerica.
            "fifo": {
                "custo_total": fifo_cost,
                "espera_media": fifo_metrics["average_wait"],
                "espera_total": fifo_metrics["total_wait"],
                "makespan": fifo_metrics["makespan"],
                "balcoes": self._for_gantt(fifo),
            },
            # Resultado da heuristica por prioridade.
            "prioridade": {
                "custo_total": priority_cost,
                "espera_media": priority_metrics["average_wait"],
                "espera_total": priority_metrics["total_wait"],
                "makespan": priority_metrics["makespan"],
                "balcoes": self._for_gantt(priority_schedule),
            },
            # Texto e percentual usados pelo painel comparativo.
            "comparacao": {
                "melhoria_espera_media": max(0.0, improvement),
                "descricao": "B&B minimiza espera ponderada por prioridade com poda por custo e SLA.",
            },
        }

    def _for_gantt(self, assignments: List[Assignment] | Tuple[Assignment, ...]) -> List[List[Dict[str, object]]]:
        # A interface desenha uma linha por balcao.
        # Por isso convertemos a lista de atendimentos para:
        # [
        #   [atendimentos do Balcao 1],
        #   [atendimentos do Balcao 2],
        #   ...
        # ]
        by_counter: Dict[str, List[Dict[str, object]]] = {counter.id: [] for counter in self.counters}

        # Ordena para o Gantt aparecer cronologico dentro de cada balcao.
        for item in sorted(assignments, key=lambda assignment: (assignment.counter_id, assignment.start, assignment.end)):
            by_counter[item.counter_id].append(
                {
                    "cliente_id": item.client_id,
                    "counter_id": item.counter_id,
                    "chegada": item.arrival,
                    "prioridade": item.priority,
                    "sla_deadline": item.sla_deadline,
                    "inicio": item.start,
                    "fim": item.end,
                    "atendimento": item.service_time,
                    "espera": item.wait,
                }
            )

        return [by_counter[counter.id] for counter in self.counters]


def run_simulacao(data: Optional[Dict[str, object]] = None) -> Dict[str, object]:
    # Ponto de entrada usado pelo Flask:
    # - sem data: usa o cenario padrao;
    # - com data: usa o cenario editado pelo utilizador na pagina.
    scenario = parse_scenario(data) if data else default_scenario()
    return QueueScheduler(scenario).payload()


if __name__ == "__main__":
    # Execucao direta pelo terminal, util para testar sem abrir o Flask.
    result = run_simulacao()
    print("Sistema de Gestao de Filas - Branch and Bound")
    print(f"Espera media B&B: {result['espera_media']:.3f} min")
    print(f"Espera media FIFO: {result['fifo']['espera_media']:.3f} min")  # type: ignore[index]
    print(f"Nos explorados: {result['nos_explorados']}")
    print(f"Podas por custo/SLA: {result['podas_custo']}/{result['podas_sla']}")
    print(f"Forca bruta teorica: {result['forca_bruta_combinacoes']}")
    print("Ordem cronologica:", " -> ".join(result["ordem_global"]))  # type: ignore[arg-type]
