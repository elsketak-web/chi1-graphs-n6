# Copyright (c) 2026, Petr Bílek
# SPDX-License-Identifier: BSD-3-Clause
# See the LICENSE file in the repository root for full license text.

from ortools.sat.python import cp_model
from GraphAtlasManager import GraphAtlasManager
import networkx as nx
from pathlib import Path
import gzip


class SolutionCollector(cp_model.CpSolverSolutionCallback):
    def __init__(self, variables):
        cp_model.CpSolverSolutionCallback.__init__(self)
        self._variables = variables
        self._solution_count = 0
        self.solutions = []

    def on_solution_callback(self):
        self._solution_count += 1
        
        current_solution = [self.Value(v) for v in self._variables]
        self.solutions.append(current_solution)

        if self._solution_count % 1000 == 0:
            print('.', end='', flush=True)
            # print(f"Found {self._solution_count} solutions so far...")

def sanityCheck(atlas_manager: GraphAtlasManager, solutions):
    graphs_in_example_props = []

    g1 : nx.graph.Graph = nx.graph.Graph()
    g1.add_edge(1,2)
    g1.add_edge(1,3)
    g1.add_edge(1,4)
    g1.add_edge(1,5)
    g1.add_edge(1,6)

    graphs_in_example_props.append(g1)

    g2 : nx.graph.Graph = nx.graph.Graph()
    g2.add_edge(1,2)
    g2.add_edge(2,3)
    g2.add_edge(1,3)
    g2.add_edge(4,5)
    g2.add_edge(5,6)
    g2.add_edge(4,6)

    graphs_in_example_props.append(g2)

    g3 : nx.graph.Graph = nx.graph.Graph()
    g3.add_edge(1,2)
    g3.add_edge(3,4)
    g3.add_edge(4,5)
    g3.add_edge(5,6)
    g3.add_edge(3,6)
    g3.add_edge(4,6)
    g3.add_edge(3,5)
    graphs_in_example_props.append(g3)

    g4 : nx.graph.Graph = nx.graph.Graph()
    g4.add_edge(1,2)
    g4.add_edge(3,4)
    g4.add_edge(3,5)
    g4.add_edge(3,6)
    graphs_in_example_props.append(g4)

    g5 : nx.graph.Graph = nx.graph.Graph()
    g5.add_edge(1,2)
    g5.add_edge(3,4)
    g5.add_edge(5,6)
    graphs_in_example_props.append(g5)

    g6 = g1.copy()
    g6.add_edge(2,3)
    g6.add_edge(2,4)
    g6.add_edge(2,5)
    g6.add_edge(2,6)
    graphs_in_example_props.append(g6)

    atlas_graphs = []
    for g in graphs_in_example_props:
        for i in atlas_manager.graphs_by_edges[g.number_of_edges()]:
            graph = atlas_manager.graphs[i]
            if nx.algorithms.isomorphism.GraphMatcher(g, graph).is_isomorphic():
                atlas_graphs.append(i)

    props = [[0, 1, 3, 4], [0, 1, 2], [1, 5]]
    example_properties = []
    for p in props:
        prop = atlas_manager.isomorph_subgraph_bitmap[atlas_graphs[p[0]]].copy()
        for g in p:
            prop[atlas_graphs[g]] = 1
            for i in range(len(prop)):
                if atlas_manager.isomorph_subgraph_bitmap[atlas_graphs[g]][i] == 1:
                    prop[i] = 1
        example_properties.append(prop)
    passed = True
    found = [False, False, False]
    for i in range(len(solutions)):
        if not atlas_manager.is_prop(solutions[i]):
            print(f"{i} not property")
            passed = False
            break
        elif atlas_manager.calculate_chi(solutions[i]) != 1:
            print(f"{i} wrong chi")
            passed = False
            break
        if solutions[i] == example_properties[0]:
            print(f"First example property found, index {i}")
            found[0] = True
        if solutions[i] == example_properties[1]:
            print(f"Second example property found, index {i}")
            found[1] = True
        if solutions[i] == example_properties[2]:
            print(f"Third example property found, index {i}")
            found[2] = True

    if not all(found):
        print(f"Not all example properties found, found: {found}")
        passed = False
    return passed

def save_solutions(solutions: list[list[int]], filepath: str | Path) -> None:
    #Save a list of 0/1 property vectors with one bitstring per line.
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)

    with gzip.open(path, "wt", encoding="utf-8", newline="\n") as f:
        for prop in solutions:
            f.write("".join(str(bit) for bit in prop) + "\n")


if __name__ == "__main__":
    atlas_manager = GraphAtlasManager(n=6, include_empty=False, include_complete=False)
    model: cp_model.CpModel = cp_model.CpModel()

    coefs = []
    for i in range(len(atlas_manager.graphs)):
        coefs.append(atlas_manager.labeled_counts_with_signs[i])

    variables = [model.NewBoolVar(f'x_{i}') for i in range(len(atlas_manager.graphs))]

    model.Add(sum(coefs[i] * variables[i] for i in range(len(atlas_manager.graphs))) == 1)
    for i in range(len(atlas_manager.graphs)):
        for g in atlas_manager.isomorph_subgraph_dict[i]:
            model.add_implication(variables[i], variables[g])

    solver = cp_model.CpSolver()
    solver.parameters.enumerate_all_solutions = True
    solution_collector = SolutionCollector(variables)

    print(f"Searching...")
    status = solver.Solve(model, solution_collector)
    print(f"\nSearch finished.")
    
    if sanityCheck(atlas_manager, solution_collector.solutions):
        print("Sanity check passed.")
        save_solutions(solution_collector.solutions, "data/solutions.txt.gz")
        atlas_manager.save_graphs("data/atlas_order.json")
    else:
        print("Sanity check failed.")

    resp = solver.response_proto
    print(f"Wall time:            {solver.wall_time:.2f} s")
    print(f"User time:            {solver.user_time:.2f} s")
    print(f"Deterministic time:   {resp.deterministic_time:.2f}")
    print(f"Branches:             {solver.num_branches:,}")
    print(f"Conflicts:            {solver.num_conflicts:,}")
    print(f"Boolean propagations: {resp.num_binary_propagations:,}")
    print(f"Integer propagations: {resp.num_integer_propagations:,}")
    print(f"Restarts:             {resp.num_restarts:,}")

    print(model.model_stats())
    print(solver.response_stats())
    
        
