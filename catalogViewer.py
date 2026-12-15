#!/usr/bin/env python3

# Copyright (c) 2026, Petr Bílek
# SPDX-License-Identifier: BSD-3-Clause
# See the LICENSE file in the repository root for full license text.

from __future__ import annotations

import argparse
import gzip
import json
import math
import sys
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

PAGE_SIZE = 200
CARD_W = 148
CARD_H = 152
CARD_PAD = 10


def open_text(path: Path):
    # Open plain or .gz UTF-8 text files consistently across platforms.
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8")
    return path.open("r", encoding="utf-8")


def load_atlas(path: Path) -> tuple[dict[int, list[tuple[int, int]]], int]:
    # Load index -> edge-list mapping from atlas_order.json.
    with open_text(path) as f:
        raw = json.load(f)

    atlas: dict[int, list[tuple[int, int]]] = {}
    max_node = 5
    for k, edges in raw.items():
        idx = int(k)
        edge_list = [(int(u), int(v)) for u, v in edges]
        atlas[idx] = edge_list
        for u, v in edge_list:
            if u > max_node:
                max_node = u
            if v > max_node:
                max_node = v

    return atlas, max_node + 1


def load_catalog(path: Path) -> list[tuple[int, int, int, tuple[int, ...], str]]:
    # Load .jsonl or .jsonl.gz catalog into compact tuples:
    # (index, dual_index, dimension, maximal_simplices, bitstring).

    records: list[tuple[int, int, int, tuple[int, ...], str]] = []
    with open_text(path) as f:
        for line_no, line in enumerate(f):
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            bits = rec["bitstring"]
            if not isinstance(bits, str):
                bits = "".join(str(b) for b in bits)
            records.append(
                (
                    int(rec.get("index", line_no)),
                    int(rec["dual_index"]),
                    int(rec["dimension"]),
                    tuple(int(x) for x in rec["maximal_simplices"]),
                    bits,
                )
            )
    return records


class CatalogViewerApp(tk.Tk):
    def __init__(self, atlas_path: Path | None, catalog_path: Path | None) -> None:
        super().__init__()
        self.title("Graph Property Catalog Viewer")
        self.geometry("1220x780")
        self.minsize(920, 600)

        self.atlas: dict[int, list[tuple[int, int]]] = {}
        self.n_vertices: int = 6
        self.records: list[tuple[int, int, int, tuple[int, ...], str]] = []
        self.by_index: dict[int, tuple[int, int, int, tuple[int, ...], str]] = {}
        self.filtered: list[tuple[int, int, int, tuple[int, ...], str]] = []
        self.filtered_pos: dict[int, int] = {}
        self.sort_col: str = "index"
        self.sort_desc: bool = False

        self.page: int = 0
        self.current_record: tuple[int, int, int, tuple[int, ...], str] | None = None
        self._current_cols: int = 0

        self._build_ui()

        if atlas_path and atlas_path.exists():
            self._load_atlas_file(atlas_path)
        if catalog_path and catalog_path.exists():
            self.after(50, lambda: self._load_catalog_file(catalog_path))

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")

        # Top toolbar
        toolbar = ttk.Frame(self, padding=(8, 6))
        toolbar.pack(fill=tk.X)

        ttk.Button(toolbar, text="Open Atlas...", command=self._browse_atlas).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(toolbar, text="Open Catalog...", command=self._browse_catalog).pack(side=tk.LEFT, padx=(0, 14))

        ttk.Label(toolbar, text="Jump to Index:").pack(side=tk.LEFT)
        self.jump_var = tk.StringVar()
        jump_entry = ttk.Entry(toolbar, textvariable=self.jump_var, width=10)
        jump_entry.pack(side=tk.LEFT, padx=(4, 4))
        jump_entry.bind("<Return>", lambda _e: self._jump_from_entry())
        ttk.Button(toolbar, text="Go", width=5, command=self._jump_from_entry).pack(side=tk.LEFT)

        self.file_info_var = tk.StringVar(value="No files loaded.")
        ttk.Label(toolbar, textvariable=self.file_info_var, foreground="#475569").pack(side=tk.RIGHT)

        ttk.Separator(self, orient=tk.HORIZONTAL).pack(fill=tk.X)

        # Main split pane
        paned = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        # ---- Left panel: Filters + Paginated List ----
        left = ttk.Frame(paned, width=420)
        paned.add(left, weight=2)

        filter_box = ttk.LabelFrame(left, text="Filters", padding=8)
        filter_box.pack(fill=tk.X, pady=(0, 8))

        row1 = ttk.Frame(filter_box)
        row1.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(row1, text="Dimension:").pack(side=tk.LEFT)
        self.dim_var = tk.StringVar(value="All")
        self.dim_combo = ttk.Combobox(row1, textvariable=self.dim_var, values=["All"], width=7, state="readonly")
        self.dim_combo.pack(side=tk.LEFT, padx=(4, 12))

        self.self_dual_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row1, text="Self-dual only", variable=self.self_dual_var).pack(side=tk.LEFT)

        row2 = ttk.Frame(filter_box)
        row2.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(row2, text="Contains graph #:").pack(side=tk.LEFT)
        self.contains_var = tk.StringVar()
        e_contains = ttk.Entry(row2, textvariable=self.contains_var, width=7)
        e_contains.pack(side=tk.LEFT, padx=(4, 10))
        e_contains.bind("<Return>", lambda _e: self._apply_filters())

        ttk.Label(row2, text="Maximal graph #:").pack(side=tk.LEFT)
        self.maximal_var = tk.StringVar()
        e_maximal = ttk.Entry(row2, textvariable=self.maximal_var, width=7)
        e_maximal.pack(side=tk.LEFT, padx=(4, 0))
        e_maximal.bind("<Return>", lambda _e: self._apply_filters())

        row3 = ttk.Frame(filter_box)
        row3.pack(fill=tk.X)
        ttk.Button(row3, text="Apply Filters", command=self._apply_filters).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(row3, text="Reset", command=self._reset_filters).pack(side=tk.LEFT)
        self.match_count_var = tk.StringVar(value="0 matches")
        ttk.Label(row3, textvariable=self.match_count_var, foreground="#475569").pack(side=tk.RIGHT)

        # Treeview table
        tree_frame = ttk.Frame(left)
        tree_frame.pack(fill=tk.BOTH, expand=True)

        cols = ("index", "dim", "dual", "n_max", "n_inc")
        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", selectmode="browse")
        headings = [
            ("index", "Index", 78),
            ("dim", "Dim", 48),
            ("dual", "Dual #", 78),
            ("n_max", "#Max", 56),
            ("n_inc", "#Graphs", 68),
        ]
        for col_id, label, width in headings:
            self.tree.heading(
                col_id,
                text=label,
                command=lambda c=col_id: self._on_sort_column(c),
            )
            self.tree.column(col_id, width=width, anchor=tk.E)

        tree_scroll = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_scroll.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tree_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)

        # Pagination bar
        pager = ttk.Frame(left, padding=(0, 6, 0, 0))
        pager.pack(fill=tk.X)
        ttk.Button(pager, text="<<", width=4, command=lambda: self._go_page(0)).pack(side=tk.LEFT, padx=(0, 2))
        ttk.Button(pager, text="< Prev", width=7, command=lambda: self._go_page(self.page - 1)).pack(side=tk.LEFT, padx=(0, 6))
        self.page_var = tk.StringVar(value="Page 0 / 0")
        ttk.Label(pager, textvariable=self.page_var).pack(side=tk.LEFT, expand=True)
        ttk.Button(pager, text="Next >", width=7, command=lambda: self._go_page(self.page + 1)).pack(side=tk.RIGHT, padx=(6, 0))
        ttk.Button(pager, text=">>", width=4, command=self._go_last_page).pack(side=tk.RIGHT, padx=(2, 0))

        # ---- Right panel: Property Details + Visual Graph Grid ----
        right = ttk.Frame(paned)
        paned.add(right, weight=5)

        meta = ttk.LabelFrame(right, text="Selected Property", padding=10)
        meta.pack(fill=tk.X, pady=(0, 8))

        top_meta = ttk.Frame(meta)
        top_meta.pack(fill=tk.X)
        self.prop_title_var = tk.StringVar(value="Select a property from the list")
        ttk.Label(top_meta, textvariable=self.prop_title_var, font=("TkDefaultFont", 12, "bold")).pack(side=tk.LEFT)

        self.copy_btn = ttk.Button(top_meta, text="Copy Bitstring", command=self._copy_bitstring, state=tk.DISABLED)
        self.copy_btn.pack(side=tk.RIGHT, padx=(6, 0))
        self.dual_btn = ttk.Button(top_meta, text="Jump to Dual", command=self._jump_to_dual, state=tk.DISABLED)
        self.dual_btn.pack(side=tk.RIGHT)

        self.prop_stats_var = tk.StringVar(value="")
        ttk.Label(meta, textvariable=self.prop_stats_var, foreground="#334155").pack(anchor=tk.W, pady=(4, 4))

        self.max_list_var = tk.StringVar(value="")
        ttk.Label(meta, textvariable=self.max_list_var, foreground="#475569", wraplength=700).pack(anchor=tk.W)

        # View toggle (Maximal Simplices vs All Included Graphs)
        mode_bar = ttk.Frame(right, padding=(0, 0, 0, 6))
        mode_bar.pack(fill=tk.X)
        self.view_mode = tk.StringVar(value="maximal")
        ttk.Radiobutton(
            mode_bar,
            text="Maximal Simplices",
            variable=self.view_mode,
            value="maximal",
            command=self._render_graphs,
        ).pack(side=tk.LEFT, padx=(0, 14))
        ttk.Radiobutton(
            mode_bar,
            text="All Included Graphs",
            variable=self.view_mode,
            value="all",
            command=self._render_graphs,
        ).pack(side=tk.LEFT)

        self.canvas_hint_var = tk.StringVar(value="Click any graph card to inspect its edge list.")
        ttk.Label(mode_bar, textvariable=self.canvas_hint_var, foreground="#64748b").pack(side=tk.RIGHT)

        # Scrollable graph canvas
        canvas_frame = ttk.Frame(right)
        canvas_frame.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(canvas_frame, background="#f1f5f9", highlightthickness=1, highlightbackground="#cbd5e1")
        vbar = ttk.Scrollbar(canvas_frame, orient=tk.VERTICAL, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=vbar.set)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.canvas.bind("<Enter>", self._bind_mousewheel)
        self.canvas.bind("<Leave>", self._unbind_mousewheel)

        # Bottom status bar
        self.status_var = tk.StringVar(value="Ready.")
        status = ttk.Label(self, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W, padding=(8, 3))
        status.pack(fill=tk.X, side=tk.BOTTOM)

    # ------------------------------------------------------------------
    # File Loading
    # ------------------------------------------------------------------

    def _browse_atlas(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Select atlas_order.json",
            filetypes=[("JSON files", "*.json *.json.gz"), ("All files", "*.*")],
        )
        if chosen:
            self._load_atlas_file(Path(chosen))

    def _browse_catalog(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Select property catalog (.jsonl / .jsonl.gz)",
            filetypes=[("JSON Lines", "*.jsonl *.jsonl.gz"), ("All files", "*.*")],
        )
        if chosen:
            self._load_catalog_file(Path(chosen))

    def _load_atlas_file(self, path: Path) -> None:
        try:
            self.atlas, self.n_vertices = load_atlas(path)
        except Exception as exc:
            messagebox.showerror("Atlas Load Error", f"Could not load {path}:\n{exc}")
            return

        self.status_var.set(f"Loaded atlas: {len(self.atlas)} graphs ({self.n_vertices} vertices) from {path.name}")
        self._update_file_info()
        if self.current_record is not None:
            self._render_graphs()

    def _load_catalog_file(self, path: Path) -> None:
        self.status_var.set(f"Loading catalog {path.name}...")
        self.update_idletasks()
        try:
            self.records = load_catalog(path)
        except Exception as exc:
            messagebox.showerror("Catalog Load Error", f"Could not load {path}:\n{exc}")
            self.status_var.set("Catalog load failed.")
            return

        self.by_index = {rec[0]: rec for rec in self.records}
        dims = sorted({rec[2] for rec in self.records})
        self.dim_combo["values"] = ["All"] + [str(d) for d in dims]
        self.dim_var.set("All")

        self.status_var.set(f"Loaded {len(self.records):,} properties from {path.name}")
        self._update_file_info()
        self._apply_filters()

    def _update_file_info(self) -> None:
        parts = []
        if self.atlas:
            parts.append(f"Atlas: {len(self.atlas)} graphs")
        if self.records:
            parts.append(f"Catalog: {len(self.records):,} properties")
        self.file_info_var.set("  |  ".join(parts) if parts else "No files loaded.")

    # ------------------------------------------------------------------
    # Filtering & Pagination
    # ------------------------------------------------------------------

    def _parse_optional_int(self, raw: str, field_name: str) -> int | None:
        text = raw.strip()
        if not text:
            return None
        try:
            return int(text)
        except ValueError:
            messagebox.showwarning("Invalid Filter", f"'{field_name}' must be an integer.")
            raise

    def _apply_filters(self) -> None:
        try:
            contains_g = self._parse_optional_int(self.contains_var.get(), "Contains graph #")
            maximal_g = self._parse_optional_int(self.maximal_var.get(), "Maximal graph #")
        except ValueError:
            return

        dim_str = self.dim_var.get()
        dim_filter = None if dim_str == "All" else int(dim_str)
        self_dual_only = self.self_dual_var.get()

        result = []
        for rec in self.records:
            idx, dual_idx, dim, max_simplices, bits = rec
            if dim_filter is not None and dim != dim_filter:
                continue
            if self_dual_only and idx != dual_idx:
                continue
            if contains_g is not None:
                if not (0 <= contains_g < len(bits)) or bits[contains_g] != "1":
                    continue
            if maximal_g is not None and maximal_g not in max_simplices:
                continue
            result.append(rec)

        self.filtered = result
        self._sort_filtered()
        self.match_count_var.set(f"{len(result):,} matches")
        self._go_page(0)

        if self.filtered:
            first_id = str(self.filtered[0][0])
            self.tree.selection_set(first_id)
            self.tree.focus(first_id)
            self._show_property(self.filtered[0])

    def _reset_filters(self) -> None:
        self.dim_var.set("All")
        self.self_dual_var.set(False)
        self.contains_var.set("")
        self.maximal_var.set("")
        self.sort_col = "index"
        self.sort_desc = False
        self._update_heading_indicators()
        self._apply_filters()

    def _on_sort_column(self, col_id: str) -> None:
        if self.sort_col == col_id:
            self.sort_desc = not self.sort_desc
        else:
            self.sort_col = col_id
            self.sort_desc = False

        self._update_heading_indicators()
        self._sort_filtered()

        if self.current_record is not None and self.current_record[0] in self.filtered_pos:
            self._jump_to_index(self.current_record[0])
        else:
            self._go_page(0)

    def _update_heading_indicators(self) -> None:
        labels = {
            "index": "Index",
            "dim": "Dim",
            "dual": "Dual #",
            "n_max": "#Max",
            "n_inc": "#Graphs",
        }
        arrow = " ▼" if self.sort_desc else " ▲"
        for col_id, base_label in labels.items():
            text = f"{base_label}{arrow}" if col_id == self.sort_col else base_label
            self.tree.heading(col_id, text=text)

    def _sort_filtered(self) -> None:
        col = self.sort_col
        sign = -1 if self.sort_desc else 1

        if col == "index":
            self.filtered.sort(key=lambda r: sign * r[0])
        elif col == "dim":
            self.filtered.sort(key=lambda r: (sign * r[2], r[0]))
        elif col == "dual":
            self.filtered.sort(key=lambda r: (sign * r[1], r[0]))
        elif col == "n_max":
            self.filtered.sort(key=lambda r: (sign * len(r[3]), r[0]))
        elif col == "n_inc":
            self.filtered.sort(key=lambda r: (sign * r[4].count("1"), r[0]))

        self.filtered_pos = {rec[0]: pos for pos, rec in enumerate(self.filtered)}

    def _total_pages(self) -> int:
        return max(1, (len(self.filtered) + PAGE_SIZE - 1) // PAGE_SIZE)

    def _go_last_page(self) -> None:
        self._go_page(self._total_pages() - 1)

    def _go_page(self, page_num: int) -> None:
        total = self._total_pages()
        self.page = max(0, min(page_num, total - 1))
        self.page_var.set(f"Page {self.page + 1} / {total}" if self.filtered else "Page 0 / 0")

        self.tree.delete(*self.tree.get_children())
        start = self.page * PAGE_SIZE
        end = start + PAGE_SIZE
        for idx, dual_idx, dim, max_simplices, bits in self.filtered[start:end]:
            dual_label = f"{dual_idx} *" if dual_idx == idx else str(dual_idx)
            self.tree.insert(
                "",
                tk.END,
                iid=str(idx),
                values=(idx, dim, dual_label, len(max_simplices), bits.count("1")),
            )

    # ------------------------------------------------------------------
    # Selection & Navigation
    # ------------------------------------------------------------------

    def _on_tree_select(self, _event=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        rec = self.by_index.get(idx)
        if rec is not None:
            self._show_property(rec)

    def _jump_from_entry(self) -> None:
        raw = self.jump_var.get().strip()
        if not raw:
            return
        try:
            target = int(raw)
        except ValueError:
            messagebox.showwarning("Invalid Index", "Please enter an integer property index.")
            return
        self._jump_to_index(target)

    def _jump_to_dual(self) -> None:
        if self.current_record is None:
            return
        dual_idx = self.current_record[1]
        if dual_idx < 0:
            messagebox.showinfo("No Dual", "This property has no dual index recorded (-1).")
            return
        self._jump_to_index(dual_idx)

    def _jump_to_index(self, target_idx: int) -> None:
        rec = self.by_index.get(target_idx)
        if rec is None:
            messagebox.showinfo("Not Found", f"Property index {target_idx} is not in the loaded catalog.")
            return

        if target_idx in self.filtered_pos:
            pos = self.filtered_pos[target_idx]
            target_page = pos // PAGE_SIZE
            if target_page != self.page:
                self._go_page(target_page)
            iid = str(target_idx)
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.tree.see(iid)
        else:
            self.status_var.set(f"Showing property #{target_idx} (currently hidden by active filters).")

        self._show_property(rec)

    def _copy_bitstring(self) -> None:
        if self.current_record is None:
            return
        self.clipboard_clear()
        self.clipboard_append(self.current_record[4])
        self.status_var.set(f"Copied {len(self.current_record[4])}-bit string for property #{self.current_record[0]}.")

    def _show_property(self, rec: tuple[int, int, int, tuple[int, ...], str]) -> None:
        self.current_record = rec
        idx, dual_idx, dim, max_simplices, bits = rec
        is_self_dual = idx == dual_idx
        n_included = bits.count("1")

        badge = "  [Self-Dual]" if is_self_dual else ""
        self.prop_title_var.set(f"Property #{idx}{badge}")
        self.prop_stats_var.set(
            f"Dimension: {dim}    |    Dual Index: #{dual_idx}    |    "
            f"Maximal Simplices: {len(max_simplices)}    |    Included Graphs: {n_included} / {len(bits)}"
        )
        max_preview = ", ".join(str(x) for x in max_simplices)
        self.max_list_var.set(f"Maximal atlas indices: [{max_preview}]")

        self.copy_btn.configure(state=tk.NORMAL)
        self.dual_btn.configure(state=tk.NORMAL if dual_idx >= 0 else tk.DISABLED)
        self._render_graphs(force=True)

    # ------------------------------------------------------------------
    # Graph Drawing
    # ------------------------------------------------------------------

    def _on_canvas_resize(self, _event=None) -> None:
        width = max(1, self.canvas.winfo_width())
        cols = max(1, (width - CARD_PAD) // (CARD_W + CARD_PAD))
        if cols != self._current_cols and self.current_record is not None:
            self._render_graphs(force=True)

    def _render_graphs(self, force: bool = False) -> None:
        self.canvas.delete("all")
        if self.current_record is None:
            return

        if not self.atlas:
            self.canvas.create_text(
                20,
                20,
                anchor=tk.NW,
                text="Load atlas_order.json to visualize the graphs.",
                fill="#475569",
                font=("TkDefaultFont", 11),
            )
            return

        _, _, _, max_simplices, bits = self.current_record
        if self.view_mode.get() == "maximal":
            graph_indices = list(max_simplices)
        else:
            graph_indices = [i for i, ch in enumerate(bits) if ch == "1"]

        width = max(CARD_W + 2 * CARD_PAD, self.canvas.winfo_width())
        cols = max(1, (width - CARD_PAD) // (CARD_W + CARD_PAD))
        self._current_cols = cols

        max_set = set(max_simplices)
        for pos, g_idx in enumerate(graph_indices):
            row = pos // cols
            col = pos % cols
            x0 = CARD_PAD + col * (CARD_W + CARD_PAD)
            y0 = CARD_PAD + row * (CARD_H + CARD_PAD)
            edges = self.atlas.get(g_idx, [])
            is_max = g_idx in max_set
            self._draw_graph_card(x0, y0, g_idx, edges, highlight_max=is_max)

        total_rows = max(1, (len(graph_indices) + cols - 1) // cols)
        scroll_h = CARD_PAD + total_rows * (CARD_H + CARD_PAD)
        self.canvas.configure(scrollregion=(0, 0, width, scroll_h))
        if force:
            self.canvas.yview_moveto(0.0)

    def _draw_graph_card(
        self,
        x0: int,
        y0: int,
        atlas_idx: int,
        edges: list[tuple[int, int]],
        highlight_max: bool,
    ) -> None:
        tag = f"card_{atlas_idx}"
        border = "#2563eb" if highlight_max else "#cbd5e1"
        header_bg = "#eff6ff" if highlight_max else "#f8fafc"

        # Card background + header strip
        self.canvas.create_rectangle(x0, y0, x0 + CARD_W, y0 + CARD_H, fill="#ffffff", outline=border, width=1.5, tags=tag)
        self.canvas.create_rectangle(x0 + 1, y0 + 1, x0 + CARD_W - 1, y0 + 24, fill=header_bg, outline="", tags=tag)
        self.canvas.create_text(
            x0 + CARD_W / 2,
            y0 + 12,
            text=f"#{atlas_idx}  ({len(edges)} edges)",
            fill="#1e293b",
            font=("TkDefaultFont", 9, "bold"),
            tags=tag,
        )

        # Vertex positions on a regular n-gon
        cx = x0 + CARD_W / 2
        cy = y0 + 24 + (CARD_H - 24) / 2
        radius = 44
        n = self.n_vertices
        coords: list[tuple[float, float]] = []
        for v in range(n):
            angle = -math.pi / 2 + 2.0 * math.pi * v / n
            coords.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))

        # Edges
        for u, v in edges:
            if 0 <= u < n and 0 <= v < n:
                x1, y1 = coords[u]
                x2, y2 = coords[v]
                self.canvas.create_line(x1, y1, x2, y2, fill="#2563eb", width=2.0, tags=tag)

        # Vertices
        r_node = 8
        for v, (vx, vy) in enumerate(coords):
            self.canvas.create_oval(
                vx - r_node,
                vy - r_node,
                vx + r_node,
                vy + r_node,
                fill="#ffffff",
                outline="#1e293b",
                width=1.5,
                tags=tag,
            )
            self.canvas.create_text(vx, vy, text=str(v), fill="#0f172a", font=("TkDefaultFont", 7, "bold"), tags=tag)

        self.canvas.tag_bind(
            tag,
            "<Button-1>",
            lambda _e, idx=atlas_idx, elist=edges: self.status_var.set(
                f"Atlas #{idx} ({len(elist)} edges): {elist}"
            ),
        )

    # ------------------------------------------------------------------
    # Cross-Platform Mousewheel Scrolling
    # ------------------------------------------------------------------

    def _bind_mousewheel(self, _event=None) -> None:
        if sys.platform.startswith("linux"):
            self.canvas.bind_all("<Button-4>", lambda _e: self.canvas.yview_scroll(-3, "units"))
            self.canvas.bind_all("<Button-5>", lambda _e: self.canvas.yview_scroll(3, "units"))
        else:
            self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_mousewheel(self, _event=None) -> None:
        if sys.platform.startswith("linux"):
            self.canvas.unbind_all("<Button-4>")
            self.canvas.unbind_all("<Button-5>")
        else:
            self.canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event) -> None:
        delta = -1 if event.delta > 0 else 1
        if sys.platform == "darwin":
            self.canvas.yview_scroll(delta, "units")
        else:
            self.canvas.yview_scroll(delta * 3, "units")


def _default_catalog_path() -> Path | None:
    for candidate in (Path("data/solutions_catalog.jsonl"), Path("data/solutions_catalog.jsonl.gz")):
        if candidate.exists():
            return candidate
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="GUI viewer for the 6-vertex graph property catalog.")
    parser.add_argument("--atlas", type=Path, default=Path("data/atlas_order.json"), help="Path to atlas_order.json")
    parser.add_argument("--catalog", type=Path, default=None, help="Path to .jsonl or .jsonl.gz catalog file")
    args = parser.parse_args()

    catalog_path = args.catalog if args.catalog is not None else _default_catalog_path()
    app = CatalogViewerApp(atlas_path=args.atlas, catalog_path=catalog_path)
    app.mainloop()


if __name__ == "__main__":
    main()
