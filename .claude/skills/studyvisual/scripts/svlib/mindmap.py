"""Mind map exports: static SVG (tree layout, mirrored for Arabic), PNG via PyMuPDF, Mermaid text."""
from __future__ import annotations

import html
import re
import textwrap

PALETTE = ["#2563eb", "#0d9488", "#d97706", "#7c3aed", "#dc2626", "#059669", "#db2777", "#4f46e5", "#0891b2", "#65a30d"]
REL_LABEL = {"depends_on": "depends on", "part_of": "part of", "contrasts_with": "contrasts with", "causes": "causes",
             "example_of": "example of", "uses": "uses", "leads_to": "leads to", "equivalent_to": "equivalent to",
             "generalizes": "generalizes"}


RTL_ATTR = ' direction="rtl" unicode-bidi="plaintext"'
BOLD_ATTR = ' font-weight="700"'


def build_tree(mm: dict, drop: set[str] | None = None) -> tuple[dict, dict]:
    """Return (node_by_id, children) without excluded nodes (and their subtrees)."""
    drop = drop or set()
    nodes = {n["id"]: n for n in mm["nodes"]}
    children: dict[str, list[str]] = {nid: [] for nid in nodes}
    for n in mm["nodes"]:
        if n.get("parent") in children:
            children[n["parent"]].append(n["id"])

    keep: dict[str, dict] = {}
    def walk(nid):
        if nid in drop or nid not in nodes:
            return
        keep[nid] = nodes[nid]
        for c in children[nid]:
            walk(c)
    walk(mm["root"])
    return keep, {k: [c for c in v if c in keep] for k, v in children.items() if k in keep}


def _wrap(label: str, width: int = 26) -> list[str]:
    return textwrap.wrap(label, width=width, break_long_words=True)[:3] or [label]


def to_svg(mm: dict, rtl: bool = False, drop: set[str] | None = None) -> str:
    nodes, children = build_tree(mm, drop)
    root = mm["root"]
    box_w = 200
    col_w, row_h, font = (310 if mm.get("relations") else 250), 64, 14
    gap = col_w - box_w
    leaves: dict[str, int] = {}

    def count(nid):
        leaves[nid] = sum(count(c) for c in children[nid]) or 1
        return leaves[nid]
    count(root)

    pos: dict[str, tuple[float, float]] = {}
    depth_of: dict[str, int] = {}
    branch_of: dict[str, int] = {}

    def place(nid, depth, top, branch):
        h = leaves[nid] * row_h
        pos[nid] = (depth * col_w, top + h / 2)
        depth_of[nid] = depth
        branch_of[nid] = branch
        y = top
        for i, c in enumerate(children[nid]):
            place(c, depth + 1, y, i if depth == 0 else branch)
            y += leaves[c] * row_h
    place(root, 0, 0, -1)

    max_depth = max(depth_of.values())
    width = max_depth * col_w + box_w + 40 + (gap if mm.get("relations") else 0)
    height = leaves[root] * row_h + 40

    def X(x):
        return (width - 20 - x - box_w) if rtl else (x + 20)

    def outer(nid):
        """x of the box side facing away from the root (right in LTR, left in RTL)."""
        return X(pos[nid][0]) if rtl else X(pos[nid][0]) + box_w

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
             f'font-family="Noto Naskh Arabic, Segoe UI, Arial, sans-serif" font-size="{font}">',
             '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
             '<path d="M0,0 L10,5 L0,10 z" fill="#64748b"/></marker></defs>',
             f'<rect width="{width}" height="{height}" fill="#ffffff"/>']

    legend: list[str] = []
    arrow = "←" if rtl else "→"

    def marker(x, y, text):
        """Numbered dot on a relation; the text goes in the legend under the map."""
        legend.append(text)
        n = len(legend)
        parts.append(f'<circle cx="{x}" cy="{y}" r="9" fill="#ffffff" stroke="#64748b" stroke-width="1.4"/>')
        parts.append(f'<text x="{x}" y="{y + 4}" font-size="11" fill="#334155" text-anchor="middle" font-weight="700">{n}</text>')

    parent = {c: p for p, kids in children.items() for c in kids}
    edge_labels: dict[tuple[str, str], str] = {}
    cross = []
    for r in mm.get("relations", []):
        a, b = r.get("from"), r.get("to")
        if a not in pos or b not in pos or a == b:
            continue
        lbl = r.get("label") or REL_LABEL.get(r.get("type"), r.get("type") or "")
        if parent.get(b) == a or parent.get(a) == b:      # same as a tree edge: label that edge
            key = (a, b) if parent.get(b) == a else (b, a)
            edge_labels[key] = lbl
        else:
            cross.append((a, b, lbl))
    # edges
    for nid, kids in children.items():
        x1, y1 = pos[nid]
        for c in kids:
            x2, y2 = pos[c]
            color = PALETTE[branch_of[c] % len(PALETTE)] if branch_of[c] >= 0 else "#94a3b8"
            if rtl:
                sx, ex = X(x1), X(x2) + box_w
            else:
                sx, ex = X(x1) + box_w, X(x2)
            mx = (sx + ex) / 2
            parts.append(f'<path d="M{sx},{y1 + 20} C{mx},{y1 + 20} {mx},{y2 + 20} {ex},{y2 + 20}" fill="none" '
                         f'stroke="{color}" stroke-width="2" opacity="0.8"/>')
            if (nid, c) in edge_labels:
                marker(sx + (ex - sx) * 0.5, (y1 + y2) / 2 + 20,
                       f'{nodes[nid]["label"]} {arrow} {nodes[c]["label"]}: {edge_labels[(nid, c)]}')
    # cross-links: curve around the outer side of both boxes
    for lane, (a, b, lbl) in enumerate(cross):
        ya, yb = pos[a][1] + 20, pos[b][1] + 20
        sa, sb = outer(a), outer(b)
        bulge = gap * (0.45 + 0.4 * (lane % 2))     # alternate lanes; stays inside the gap
        cx = (min(sa, sb) - bulge) if rtl else (max(sa, sb) + bulge)
        parts.append(f'<path d="M{sa},{ya} C{cx},{ya} {cx},{yb} {sb},{yb}" fill="none" stroke="#64748b" '
                     f'stroke-dasharray="5 4" stroke-width="1.4" marker-end="url(#arr)"/>')
        tx = (min(sa, sb) + 3 * cx) / 4 if rtl else (max(sa, sb) + 3 * cx) / 4
        my = (ya + yb) / 2
        if any(abs(my - (y + 20)) < 14 for _, y in pos.values()):   # off node rows / tree edges
            my -= row_h / 3
        marker(tx, my, f'{nodes[a]["label"]} {arrow} {nodes[b]["label"]}: {lbl}')
    # nodes
    for nid, n in nodes.items():
        x, y = pos[nid]
        color = "#0f172a" if nid == root else PALETTE[branch_of[nid] % len(PALETTE)]
        lines = _wrap(n["label"])
        h = 18 * len(lines) + 14
        fill = color if nid == root or depth_of[nid] == 1 else "#ffffff"
        txt = "#ffffff" if fill != "#ffffff" else "#0f172a"
        bx = X(x)
        parts.append(f'<g><title>{html.escape(n.get("detail") or n["label"])}</title>'
                     f'<rect x="{bx}" y="{y + 20 - h / 2}" width="{box_w}" height="{h}" rx="10" fill="{fill}" '
                     f'stroke="{color}" stroke-width="2"/>')
        for i, line in enumerate(lines):
            ty = y + 20 - h / 2 + 22 + i * 18
            parts.append(f'<text x="{bx + box_w / 2}" y="{ty}" text-anchor="middle" fill="{txt}"'
                         + (RTL_ATTR if rtl else "") + (BOLD_ATTR if depth_of[nid] <= 1 else "")
                         + f'>{html.escape(line)}</text>')
        parts.append("</g>")
    if legend:
        lx = (width - 20) if rtl else 20
        anchor = "start"   # with direction="rtl", "start" is the right edge
        bidi = RTL_ATTR if rtl else ""
        for i, text in enumerate(legend, 1):
            parts.append(f'<text x="{lx}" y="{height + 22 * i}" font-size="12" fill="#334155" text-anchor="{anchor}"{bidi}>'
                         f'{i}. {html.escape(text)}</text>')
        total = height + 22 * len(legend) + 16
        parts[0] = parts[0].replace(f'viewBox="0 0 {width} {height}" width="{width}" height="{height}"',
                                    f'viewBox="0 0 {width} {total}" width="{width}" height="{total}"')
        parts[2] = f'<rect width="{width}" height="{total}" fill="#ffffff"/>'
    parts.append("</svg>")
    return "\n".join(parts)


def to_png(svg: str, path) -> tuple[bool, str]:
    """Rasterize with PyMuPDF. Its SVG renderer does not shape Arabic, so Arabic maps skip PNG."""
    if re.search(r"[؀-ۿ]", svg):
        return False, "PNG skipped: the PyMuPDF SVG renderer cannot shape Arabic text; use mindmap.svg or mindmap.html"
    try:
        import pymupdf
        doc = pymupdf.open("svg", svg.encode("utf-8"))
        pix = doc[0].get_pixmap(dpi=144)
        pix.save(str(path))
        return True, ""
    except Exception as e:  # pragma: no cover
        return False, f"PNG export failed: {e}"


def _mm_label(s: str) -> str:
    s = re.sub(r"[\"\n\r]", " ", s).strip()
    return s.replace("(", "❨").replace(")", "❩").replace("[", "❲").replace("]", "❳")


def to_mermaid(mm: dict, drop: set[str] | None = None) -> str:
    nodes, children = build_tree(mm, drop)
    out = ["mindmap"]
    def walk(nid, depth):
        n = nodes[nid]
        label = _mm_label(n["label"])
        safe_id = re.sub(r"[^A-Za-z0-9_]", "_", nid)
        if depth == 0:
            out.append(f"  {safe_id}((\"{label}\"))")
        else:
            out.append("  " * (depth + 1) + f"{safe_id}[\"{label}\"]")
        for c in children[nid]:
            walk(c, depth + 1)
    walk(mm["root"], 0)
    return "\n".join(out) + "\n"
