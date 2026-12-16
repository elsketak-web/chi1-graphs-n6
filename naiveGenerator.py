# Copyright (c) 2026, Petr Bílek
# SPDX-License-Identifier: BSD-3-Clause
# See the LICENSE file in the repository root for full license text.

from GraphAtlasManager import GraphAtlasManager

def generate_next_prop_layer(properties, atlas_manager: GraphAtlasManager, curr_max):
    i = curr_max + 1
    prop_layer = []
    print(f"Generating properties by adding graphs with {i} edges... number of properties so far: {len(properties)}")
    for j in range(len(atlas_manager.graphs_by_edges[i])):
        new_properties = []
        for p, chi in properties:
            add = True
            if p[atlas_manager.graphs_by_edges[i][j]] == 1:
                add = False
            else:
                for l in range(len(atlas_manager.graphs)):
                    if atlas_manager.isomorph_subgraph_bitmap[atlas_manager.graphs_by_edges[i][j]][l] == 1 and p[l] == 0:
                        add = False
                        break
            if add:
                new_property = p.copy()
                new_property[atlas_manager.graphs_by_edges[i][j]] = 1
                new_properties.append((new_property, chi + atlas_manager.labeled_counts_with_signs[atlas_manager.graphs_by_edges[i][j]]))
        properties.extend(new_properties)
        prop_layer.extend(new_properties)
        
    new_chi_one_props = []
    for p, chi in prop_layer:
        if chi == 1:
            new_chi_one_props.append(p)
    return properties, new_chi_one_props

if __name__ == "__main__":
    atlas_manager = GraphAtlasManager(n=6, include_empty=False, include_complete=False)
    chi_one_properties = []
    first_property = [1] + [0 for _ in range(len(atlas_manager.graphs) - 1)]
    properties = [(first_property, atlas_manager.calculate_chi(first_property))]
    for i in range(6):
        properties, new_chi_one = generate_next_prop_layer(properties, atlas_manager, i)
        print(f"Found {len(new_chi_one)} new properties with Euler chracteristic 1")
        chi_one_properties.extend(new_chi_one)
    print(f"Found {len(chi_one_properties)} properties with Euler chracteristic 1 in total")
    print(f"Generated {len(properties)} in total")
