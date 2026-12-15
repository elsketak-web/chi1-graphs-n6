# Copyright (c) 2026, Petr Bílek
# SPDX-License-Identifier: BSD-3-Clause
# See the LICENSE file in the repository root for full license text.

import networkx as nx
import math
from networkx.algorithms import isomorphism
import json
from pathlib import Path

class GraphAtlasManager():
    # This class manages a collection of non-isomorphic graphs with a specified number of vertices.
    # It provides methods to generate graphs, group them by the number of edges, identify isomorphic subgraphs,
    # count labeled isomorphs, and compute properties like the Euler characteristic.

    def __init__(self, n: int = 6, include_empty: bool = False, include_complete: bool = False, load_graphs: bool = False, graphs_filepath: str | Path = None):
        self.graphs = []
        if load_graphs and graphs_filepath:
            self._load_graphs(graphs_filepath, n)
        else:
            self._generate_graphs(n, include_empty, include_complete)
        self.graphs_by_edges()
        self._isomorph_subgraphs()
        self._count_labeled_isomorphs_for_graphs()
        self._build_complement_map()

    def _generate_graphs(self, n: int, include_empty: bool, include_complete: bool):
        # Generates all non-isomorphic graphs with n vertices.
        atlas = nx.graph_atlas_g()
        self.graphs = [g for g in atlas if g.number_of_nodes() == n]
        self.graphs.sort(key=lambda g: (g.number_of_edges()))  # Sorts graphs by number of edges
        if not include_empty:
            self.graphs.pop(0)  # Removes the empty graph
        if not include_complete:
            self.graphs.pop() # Removes the complete graph

    def graphs_by_edges(self):
        # Groups graphs by their number of edges.
        self.graphs_by_edges = [[] for _ in range(self.graphs[len(self.graphs)-1].number_of_edges() + 1)]
        for i in range(len(self.graphs)):
            k = self.graphs[i].number_of_edges()
            self.graphs_by_edges[k].append(i)

    def _isomorph_subgraphs(self):
        # Initializes dictionaries with graphs and a list/bitmap of their subgraphs
        self.isomorph_subgraph_dict = {}
        self.isomorph_subgraph_bitmap = {}
        for i in range(1,len(self.graphs_by_edges)):
            for j in self.graphs_by_edges[i]:
                self.isomorph_subgraph_bitmap[j] = [0 for _ in range(len(self.graphs))]  # Initialize with zeros
                self.isomorph_subgraph_dict[j] = []
                for k in range(i):
                    for l in range(len(self.graphs_by_edges[k])):
                        g = self.graphs[j]
                        h = self.graphs[self.graphs_by_edges[k][l]]
                        if isomorphism.GraphMatcher(g, h).subgraph_is_monomorphic():
                            self.isomorph_subgraph_bitmap[j][self.graphs_by_edges[k][l]] = 1
                            self.isomorph_subgraph_dict[j].append(self.graphs_by_edges[k][l])

    def _count_labeled_isomorphs_for_graphs(self):
        # Counts the number of labeled graphs isomorphic to each graph, saved as list or list with appropriate signs
        self.labeled_counts = [0 for _ in range(len(self.graphs))]
        self.labeled_counts_with_signs = [0 for _ in range(len(self.graphs))]
        for i in range(len(self.graphs)):
            n_factorial = math.factorial(self.graphs[i].number_of_nodes())
            automorphism_group_size = len(list(isomorphism.GraphMatcher(self.graphs[i], self.graphs[i]).isomorphisms_iter()))
            self.labeled_counts[i] = n_factorial // automorphism_group_size
            self.labeled_counts_with_signs[i] = self.labeled_counts[i] * ((-1) ** (self.graphs[i].number_of_edges() - 1))

    def _build_complement_map(self):
        # Builds a map of graphs to their complements
        self.comp_map = [-1] * len(self.graphs)
        for i, g in enumerate(self.graphs):
            if self.comp_map[i] != -1:
                continue
            g_comp = nx.complement(g)
            for j in self.graphs_by_edges[g_comp.number_of_edges()]:
                if nx.is_isomorphic(g_comp, self.graphs[j]):
                    self.comp_map[i] = j
                    self.comp_map[j] = i
                    break

    def calculate_chi(self, property):
        # Calculates the Euler characteristic for a given property.
        chi = 0
        for i in range(len(self.graphs)):
            if property[i] == 1:
                chi += self.labeled_counts_with_signs[i]
        return chi

    def is_prop(self, property):
        # Checks if a given property is a monotone graph property
        for i in range(len(property)):
            if property[i] == 1:
                for j in range(len(self.isomorph_subgraph_bitmap[i])):
                    if self.isomorph_subgraph_bitmap[i][j] == 1 and property[j] != 1:
                        return False
        return True

    def generate_maximal_simplicies(self, property):
        # Generates the maximal simplices of a given property.
        maximal_simplicies = property.copy()
        for i, included in enumerate(maximal_simplicies):
            if included != 1:
                continue
            for j, ideal in enumerate(maximal_simplicies):
                if ideal != 1:
                        continue
                if self.isomorph_subgraph_bitmap[i][j] == 1:
                    maximal_simplicies[j] = 0
        maximal_simplicies_list = [i for i, included in enumerate(maximal_simplicies) if included == 1]
        return maximal_simplicies_list

    def alexander_dual(self, property):
        # Computes the Alexander dual of a given property.
        return [1 - property[j] for j in self.comp_map]

    def save_graphs(self, filepath: str | Path) -> None:
        # Save self.graphs as an index-mapped JSON dictionary of edge lists.
        path = Path(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)

        data = {
            str(i): [list(e) for e in g.edges()]
            for i, g in enumerate(self.graphs)
        }
        path.write_text(json.dumps(data, indent=2, ensure_ascii=True), encoding="utf-8")

    @staticmethod
    def _load_graphs(self, filepath: str | Path, n: int = 6):
        # Load index-mapped edge lists from JSON back into n-vertex NetworkX graphs.
        raw = json.loads(Path(filepath).read_text(encoding="utf-8"))

        self.graphs= []
        for i in range(len(raw)):
            key = str(i)
            if key not in raw:
                raise ValueError(f"Missing graph index {i} in {filepath}")
            g = nx.Graph()
            g.add_nodes_from(range(n))
            g.add_edges_from(raw[key])
            self.graphs.append(g)
