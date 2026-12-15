# chi1-graphs-n6

Exhaustive enumeration and structural analysis of all **163,030** non-trivial monotone-decreasing graph properties on $6$ vertices with Euler characteristic $\chi(\Delta) = 1$, motivated by the **Aanderaa–Rosenberg–Karp (ARK) conjecture**.

## Repository Structure

```text
chi1-graphs-n6/
├── data/
│   ├── atlas_order.json            # Canonical index-to-edge-list mapping for the 154 non-trivial 6-vertex graphs
│   ├── solutions.txt.gz            # All 163,030 properties (χ = 1) stored as 154-bit strings (one per line)
│   └── solutions_catalog.jsonl.gz  # Enriched property catalog (index, dual_index, dimension, maximal_simplices, bitstring)
├── GraphAtlasManager.py            # Core atlas manager: subgraph bitmasks, χ calculation, monotonicity, maximal simplices, duality
├── solver.py                       # OR-Tools CP-SAT model enumerating all monotone properties with χ = 1
├── naiveGenerator.py               # Baseline enumerator for smaller/validation instances
├── seededNaiveGenerator.ipynb      # Notebook for seeded baseline generation experiments
├── solutionAnalysis.ipynb          # Post-enumeration analysis: Alexander duality pairing, dimension statistics, catalog export
├── catalogViewer.py                # Standalone cross-platform Tkinter GUI for browsing and visualizing the catalog
├── LICENSE                         # BSD 3-Clause License
└── README.md
```

## Setup

Python 3.10+ is recommended. Install the core dependencies for enumeration and graph operations:

```bash
pip install networkx ortools pandas matplotlib jupyter
```

> **Note:** `catalogViewer.py` uses only the Python standard library (`tkinter`, `json`, `gzip`, `math`, `pathlib`) and runs on Windows, macOS, and Linux without additional packages.

## Usage

### 1. Browse the Catalog (`catalogViewer.py`)

Launch the interactive desktop viewer to filter properties by dimension, self-duality, or subgraph membership, jump between Alexander dual pairs, sort columns, and inspect maximal simplices visually:

```bash
python catalogViewer.py --atlas data/atlas_order.json --catalog data/solutions_catalog.jsonl.gz
```

### 2. Enumerate Properties (`solver.py`)

Re-run the CP-SAT enumeration over the $154$ non-trivial $6$-vertex graphs ($1$ to $14$ edges):

```bash
python solver.py
```

`naiveGenerator.py` and `seededNaiveGenerator.ipynb` provide standalone reference/baseline generation routines.

### 3. Analyze & Export the Catalog (`solutionAnalysis.ipynb`)

Open `solutionAnalysis.ipynb` to run the post-enumeration analysis:
- Verify catalog closure under **Alexander duality** ($\Delta \leftrightarrow \Delta^*$) and pair each property with its dual index.
- Identify self-dual properties and extract inclusion-maximal simplices and simplicial dimensions.
- Export the enriched catalog to `data/solutions_catalog.jsonl.gz`.

## Data Formats

All files in `data/` use UTF-8 encoding with LF (`\n`) line endings for cross-platform compatibility.

### `data/atlas_order.json`

Maps each atlas index `"0"` through `"153"` (sorted by edge count, excluding $\overline{K_6}$ and $K_6$) to its edge list on vertices $\{0, \dots, 5\}$:

```json
{
  "0": [[4, 5]],
  "1": [[3, 5], [4, 5]]
}
```

### `data/solutions.txt.gz`

Gzip-compressed plain text containing $163{,}030$ lines. Each line is a $154$-character `'0'`/`'1'` bitstring aligned with `data/atlas_order.json`.

### `data/solutions_catalog.jsonl.gz`

Gzip-compressed JSON Lines (`.jsonl.gz`) where each line is a JSON object describing one monotone property:

```json
{
  "index": 0,
  "dual_index": 148219,
  "dimension": 5,
  "maximal_simplices": [27, 34, 41],
  "bitstring": "111010..."
}
```

| Field | Description |
| :--- | :--- |
| `index` | $0$-based index of the property in the catalog ($0 \dots 163{,}029$). |
| `dual_index` | Index of the Alexander dual property $\Delta^*$ (`dual_index == index` for self-dual properties). |
| `dimension` | Simplicial dimension $\max_{G \in \Delta} (\vert{}E(G)\vert{} - 1)$. |
| `maximal_simplices` | Atlas indices of the inclusion-maximal graphs (facets up to isomorphism) generating $\Delta$. |
| `bitstring` | $154$-character `'0'`/`'1'` indicator vector over `data/atlas_order.json`. |

#### Quick Python Loader

```python
import gzip
import json
from GraphAtlasManager import GraphAtlasManager

graphs = GraphAtlasManager.load_graphs("data/atlas_order.json")

with gzip.open("data/solutions_catalog.jsonl.gz", "rt", encoding="utf-8") as f:
    catalog = [json.loads(line) for line in f if line.strip()]

print(f"Loaded {len(graphs)} atlas graphs and {len(catalog):,} properties.")
```
## License

This project and its precomputed datasets are licensed under the BSD 3-Clause License — see the [LICENSE](LICENSE) file for details.
