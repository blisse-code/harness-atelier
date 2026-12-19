#!/usr/bin/env python3
"""Generate the animated SVG diagrams used in the README and docs.

The SVGs are build products: edit this file, then run
    python3 docs/visuals/build_visuals.py
Never hand-edit the .svg files.

Motion rules (why the animations look the way they do):
  * CSS animations only, no SMIL, so `prefers-reduced-motion: reduce` can switch
    every animation off. With motion off, each diagram shows its complete,
    readable final state: animation only ever adds emphasis, never content.
  * One idea per animation: a cycle, a progression, a filter, a loop. Slow
    loops (8-16 s) so the README never feels busy.
  * Light and dark palettes via `prefers-color-scheme`, matching GitHub's theme.
  * Type is Atkinson Hyperlegible (Braille Institute, SIL OFL 1.1; see fonts/), chosen for
    legibility. GitHub shows README SVGs as images, which cannot load web fonts, so a small
    Latin subset (regular and bold) is embedded in each file. fonts/ holds the subsets and the licence.
"""
from __future__ import annotations

import base64
from pathlib import Path

OUT = Path(__file__).resolve().parent
FONTS = OUT / "fonts"


def font_face() -> str:
    faces = []
    for weight in (400, 700):
        data = base64.b64encode((FONTS / f"atkinson-hyperlegible-{weight}-subset.woff2").read_bytes()).decode()
        faces.append(f"@font-face {{ font-family: 'Atkinson Hyperlegible'; font-style: normal; font-weight: {weight}; "
                     f"src: url(data:font/woff2;base64,{data}) format('woff2'); }}")
    return "\n  ".join(faces)

PALETTE = """
  :root, svg { --bg:#fbfaf7; --panel:#ffffff; --ink:#1d1d1b; --muted:#6b6a66; --line:#e2dfd7;
    --accent:#2f5bd3; --accent-soft:#e6ecfb; --ok:#1e7a44; --ok-soft:#e3f3e9; --warn:#a36500; --warn-soft:#fdf0d6;
    --fail:#b3261e; --fail-soft:#fbe6e3; }
  @media (prefers-color-scheme: dark) {
    :root, svg { --bg:#0d1117; --panel:#161b22; --ink:#e6edf3; --muted:#8d96a0; --line:#30363d;
      --accent:#7ea2ff; --accent-soft:#1b2a4d; --ok:#56d38a; --ok-soft:#12301f; --warn:#f2c26b; --warn-soft:#3a2c10;
      --fail:#ff8a80; --fail-soft:#3d1a17; }
  }
  @media (prefers-reduced-motion: reduce) { * { animation: none !important; } }
  text { font-family: 'Atkinson Hyperlegible', ui-sans-serif, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: var(--ink); }
  .muted { fill: var(--muted); }
  .bg { fill: var(--bg); }
"""


def svg(w: int, h: int, title: str, desc: str, style: str, body: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'role="img" aria-labelledby="t d">\n<title id="t">{title}</title>\n<desc id="d">{desc}</desc>\n'
            f'<style>\n  {font_face()}{PALETTE}{style}</style>\n<rect class="bg" width="{w}" height="{h}" rx="16"/>\n{body}\n</svg>\n')


# ------------------------------------------------------------------ hero: seven parts on a ring, in two tiers
# Names, order and tiers follow the parts table in skills/harness-atelier/SKILL.md (an eval checks they match).
PARTS = [("Rails", "what output stays inside", "core"), ("Memory", "truth between sessions", "core"),
         ("Moves", "the workflow itself", "core"), ("Checks", "sensors, then a judge", "core"),
         ("Learning", "every miss, a fix", "core"), ("Automation", "work runs when due", "addon"),
         ("Ontology", "semantic layer, graph, GraphRAG", "addon")]


def hero() -> str:
    import math
    cx, cy, r = 840, 222, 136
    parts = PARTS
    period = 14.0
    nodes = []
    for i, (name, sub, tier) in enumerate(parts):
        a = -math.pi / 2 + i * 2 * math.pi / len(parts)
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        lx = x + (30 if math.cos(a) > 0.2 else -30 if math.cos(a) < -0.2 else 0)
        anchor = "start" if math.cos(a) > 0.2 else "end" if math.cos(a) < -0.2 else "middle"
        ly = y - 46 if math.sin(a) < -0.5 else y + 44 if math.sin(a) > 0.5 else y + 6
        if anchor != "middle":
            ly = y - 2  # beside the dot, centred on it, so bottom labels never touch the ring
        delay = i * period / len(parts)
        nodes.append(
            f'<g class="node {tier}" style="animation-delay:{delay:.2f}s">'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="17" class="dot"/>'
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="17" class="halo" style="animation-delay:{delay:.2f}s;transform-origin:{x:.1f}px {y:.1f}px"/>'
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" class="label">{name}</text>'
            f'<text x="{lx:.1f}" y="{ly + 20:.1f}" text-anchor="{anchor}" class="sub muted">{sub}</text></g>')
    style = f"""
  .ring {{ fill:none; stroke:var(--accent); stroke-opacity:.35; stroke-width:3; }}
  .ring-flow {{ fill:none; stroke:var(--accent); stroke-width:2; stroke-dasharray:6 14; animation: flow 6s linear infinite; }}
  .dot {{ fill:var(--panel); stroke:var(--accent); stroke-width:2.5; }}
  .addon .dot {{ fill:var(--bg); stroke-dasharray:5 4; }}
  .ring-add {{ fill:none; stroke:var(--accent); stroke-width:2; stroke-dasharray:3 7; opacity:.7; }}
  .lg {{ font-size:15px; }}
  .lgdot {{ fill:var(--panel); stroke:var(--accent); stroke-width:2.5; }}
  .lgdot.addon {{ fill:var(--bg); stroke-dasharray:4 3; }}
  .halo {{ fill:var(--accent); opacity:.0; animation: halo {period}s ease-out infinite; }}
  .orbit {{ transform-origin:{cx}px {cy}px; animation: spin {period}s linear infinite; }}
  .orbit circle {{ fill:var(--accent); }}
  .label {{ font-size:20px; font-weight:650; }}
  .sub {{ font-size:14px; }}
  .h1 {{ font-size:46px; font-weight:750; letter-spacing:-.5px; }}
  .lede {{ font-size:19px; }}
  .chip {{ fill:var(--accent-soft); }}
  .chiptext {{ font-size:14px; font-weight:600; fill:var(--accent); }}
  @keyframes spin {{ to {{ transform: rotate(360deg); }} }}
  @keyframes flow {{ to {{ stroke-dashoffset:-40; }} }}
  @keyframes halo {{ 0% {{ opacity:.35; transform:scale(1); }} 18% {{ opacity:0; transform:scale(2.1); }} 100% {{ opacity:0; transform:scale(2.1); }} }}
"""
    def at(i):  # point on the ring for part i
        a = -math.pi / 2 + i * 2 * math.pi / len(parts)
        return cx + r * math.cos(a), cy + r * math.sin(a)
    last_core = max(i for i, p in enumerate(parts) if p[2] == "core")
    (sx, sy), (ex, ey) = at(0), at(last_core)
    core_arc = f"M{sx:.1f} {sy:.1f} A{r} {r} 0 1 1 {ex:.1f} {ey:.1f}"  # clockwise through the Core parts
    addon_arc = f"M{ex:.1f} {ey:.1f} A{r} {r} 0 0 1 {sx:.1f} {sy:.1f}"  # dashed: the add-ons join here
    body = f"""
<text x="64" y="150" class="h1">Harness Atelier</text>
<text x="64" y="194" class="lede muted">A Claude skill that builds the harness around the AI,</text>
<text x="64" y="222" class="lede muted">fitted to how a designer or team really works.</text>
<rect x="64" y="258" width="196" height="34" rx="17" class="chip"/><text x="162" y="280" text-anchor="middle" class="chiptext">interview → map → build</text>
<rect x="272" y="258" width="168" height="34" rx="17" class="chip"/><text x="356" y="280" text-anchor="middle" class="chiptext">verified, not assumed</text>
<path d="{core_arc}" class="ring"/>
<path d="{core_arc}" class="ring-flow"/>
<path d="{addon_arc}" class="ring-add"/>
<circle cx="76" cy="338" r="9" class="lgdot"/><text x="94" y="343" class="lg"><tspan font-weight="700">Core</tspan><tspan class="muted"> every project</tspan></text>
<circle cx="250" cy="338" r="9" class="lgdot addon"/><text x="268" y="343" class="lg"><tspan font-weight="700">Add-ons</tspan><tspan class="muted"> when the work grows</tspan></text>
<g class="orbit"><circle cx="{cx}" cy="{cy - r}" r="6"/></g>
{''.join(nodes)}
"""
    names = [n for n, _, _ in parts]
    core = [n for n, _, t in parts if t == "core"]
    addons = [n for n, _, t in parts if t == "addon"]
    return svg(1200, 440, "Harness Atelier: seven parts of a design harness, in two tiers",
               f"A ring of seven parts, {', '.join(names[:-1])} and {names[-1]}, with a marker travelling around it. "
               f"The Core parts, {', '.join(core[:-1])} and {core[-1]}, sit on a solid arc: every project has them. "
               f"The add-ons, {' and '.join(addons)}, sit on a dashed arc: they join when the work grows. "
               "Each part lights up as the marker passes.", style, body)


# ------------------------------------------------------------------ workflow: seven phases
# What the tiers and add-ons change inside each phase (references/interview.md "Starting tier", SKILL.md phases 1-5).
# Shown as a chip that lights with its phase, so the phases stay seven and the story stays one line.
WORKFLOW_ADDS = {"Interview": ("starting tier", "regulated? team of 3+?"), "Map": ("Core + add-ons", "and why each one"),
                 "Generate": ("Core + add-ons", "add more later"), "Tailor": ("ontology pack", "taxonomy, sensitive fields"),
                 "Verify": ("ontology checks", "discernment metrics")}


def workflow() -> str:
    phases = [("0", "Look", "inventory first"), ("1", "Interview", "a real project"), ("2", "Map", "sign-off here"),
              ("3", "Generate", "never overwrites"), ("4", "Tailor", "failures → fixes"), ("5", "Verify", "run, don't claim"),
              ("6", "Hand over", "open questions")]
    n = len(phases)
    x0, x1, y = 90, 1110, 128
    step = (x1 - x0) / (n - 1)
    period = 14.0
    items = []
    for i, (num, name, sub) in enumerate(phases):
        x = x0 + i * step
        d = i * (period * 0.7) / (n - 1)
        key = " key" if name == "Map" else ""
        items.append(
            f'<g class="ph{key}"><circle cx="{x:.1f}" cy="{y}" r="24" class="pc" style="animation-delay:{d:.2f}s"/>'
            f'<text x="{x:.1f}" y="{y + 7}" text-anchor="middle" class="pn" style="animation-delay:{d:.2f}s">{num}</text>'
            f'<text x="{x:.1f}" y="{y + 62}" text-anchor="middle" class="pname">{name}</text>'
            f'<text x="{x:.1f}" y="{y + 84}" text-anchor="middle" class="psub muted">{sub}</text></g>')
        if name in WORKFLOW_ADDS:
            chip, note = WORKFLOW_ADDS[name]
            items.append(
                f'<rect x="{x - 76:.1f}" y="{y + 102}" width="152" height="28" rx="14" class="add" style="animation-delay:{d:.2f}s"/>'
                f'<text x="{x:.1f}" y="{y + 121}" text-anchor="middle" class="addt">{chip}</text>'
                f'<text x="{x:.1f}" y="{y + 150}" text-anchor="middle" class="addn muted">{note}</text>')
    length = x1 - x0
    style = f"""
  .track {{ stroke:var(--line); stroke-width:4; stroke-linecap:round; }}
  .fill {{ stroke:var(--accent); stroke-width:4; stroke-linecap:round; stroke-dasharray:{length}; stroke-dashoffset:0;
          animation: grow {period}s ease-in-out infinite; }}
  .pc {{ fill:var(--accent); stroke:var(--accent); stroke-width:2; animation: light {period}s ease-in-out infinite backwards; }}
  .pn {{ font-size:18px; font-weight:700; fill:var(--panel); animation: lightn {period}s ease-in-out infinite backwards; }}
  .key .pc {{ stroke-width:5; }}
  .pname {{ font-size:19px; font-weight:650; }}
  .psub {{ font-size:14px; }}
  .cap {{ font-size:15px; font-weight:600; fill:var(--accent); }}
  .add {{ fill:var(--accent-soft); stroke:var(--accent); stroke-width:1.5; animation: addlit {period}s ease-in-out infinite backwards; }}
  .addt {{ font-size:14px; font-weight:700; fill:var(--accent); }}
  .addn {{ font-size:13px; }}
  .legend {{ font-size:14px; }}
  @keyframes grow {{ 0% {{ stroke-dashoffset:{length}; }} 70% {{ stroke-dashoffset:0; }} 92% {{ stroke-dashoffset:0; opacity:1; }} 100% {{ stroke-dashoffset:0; opacity:0; }} }}
  @keyframes light {{ 0% {{ fill:var(--panel); }} 6% {{ fill:var(--accent); }} 92% {{ fill:var(--accent); }} 100% {{ fill:var(--panel); }} }}
  @keyframes lightn {{ 0% {{ fill:var(--accent); }} 6% {{ fill:var(--panel); }} 92% {{ fill:var(--panel); }} 100% {{ fill:var(--accent); }} }}
  @keyframes addlit {{ 0% {{ fill:var(--panel); stroke:var(--line); }} 6% {{ fill:var(--accent-soft); stroke:var(--accent); }}
    92% {{ fill:var(--accent-soft); stroke:var(--accent); }} 100% {{ fill:var(--panel); stroke:var(--line); }} }}
"""
    mapx = x0 + 2 * step
    body = f"""
<text x="{x0 - 24}" y="52" class="pname">Seven phases, one build</text>
<text x="{x1 + 24}" y="52" text-anchor="end" class="legend muted">boxes: the tier, and what the add-ons bring</text>
<text x="{mapx:.1f}" y="{y - 44}" text-anchor="middle" class="cap">cheapest moment to correct</text>
<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" class="track"/>
<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" class="fill"/>
{''.join(items)}
"""
    return svg(1200, 312, "The seven phases of a harness build",
               "Look, Interview, Map, Generate, Tailor, Verify, Hand over. A progress line fills from left to right and "
               "each phase lights up in turn. Map is marked as the cheapest moment to correct the structure. Boxes under "
               "five phases light with them: Interview picks the starting tier, asking whether the work is regulated and "
               "whether 3 or more people work on it; Map and Generate show and build the Core parts plus any add-on "
               "(Automation, Ontology), and more can be added later; Tailor sets the ontology pack "
               "(taxonomy and sensitive fields); Verify runs the ontology checks and the discernment metrics.", style, body)


# ------------------------------------------------------------------ checks: write gates, then three filters
# The ontology's write gates sit first because they run as hooks at write time (references/ontology.md);
# the discernment checks sit with the evaluator, which runs them from evals/rubrics/discernment.md.
def checks() -> str:
    period = 9.0
    gx = {1: 210, 2: 520, 3: 775, 4: 1124}  # bar x per gate; 4 = past people, ready for review
    lanes = [  # (y, stops_at, kind, label shown beside a write-gate block)
        (112, 1, "fail", "blocked: unverified claim"), (142, 4, "ok", ""), (172, 2, "fail", ""),
        (202, 3, "warn", ""), (232, 1, "fail", "blocked: unclassified sensitive field"), (262, 4, "ok", ""),
        (292, 2, "fail", "")]
    gates = [(gx[1], "Write gates", "Ontology, when on", ["pre: shape + policy", "post: provenance + ledger"], False),
             (gx[2], "Sensors", "deterministic, cheap", ["placeholders · schema", "leaks · off-system values"], False),
             (gx[3], "Evaluator", "a separate agent", ["scope · research fit · rails · taste", "discernment: neti neti strips the unproven", "shreyas over preyas: lasting over pleasing"], True),
             (1020, "People", "judgement only", ["lead → leadership → client", "a person decides last"], False)]
    stop_x = {k: (v - 30 if k < 4 else 1110) for k, v in gx.items()}
    style = f"""
  .gname {{ font-size:19px; font-weight:650; }}
  .gsub {{ font-size:14px; }}
  .gdet {{ font-size:13px; }}
  .item {{ animation-duration:{period}s; animation-iteration-count:infinite; animation-timing-function:cubic-bezier(.5,0,.3,1); animation-fill-mode:backwards; }}
  .ok {{ fill:var(--ok); }} .warn {{ fill:var(--warn); }} .fail {{ fill:var(--fail); }}
  .h {{ font-size:22px; font-weight:700; }}
  .bar {{ fill:var(--accent); opacity:.85; }}
  .bar.w {{ opacity:.55; }}
  .blk {{ font-size:13px; font-weight:700; fill:var(--fail); animation: blk {period}s ease-in-out infinite backwards; }}
  .disc {{ fill:var(--accent); font-weight:600; }}
  @keyframes blk {{ 0% {{ opacity:0; }} 50% {{ opacity:0; }} 58% {{ opacity:1; }} 82% {{ opacity:1; }} 100% {{ opacity:0; }} }}
""" + "".join(
        f"  @keyframes go{i} {{ 0% {{ transform:translateX(0); opacity:0; }} 6% {{ opacity:1; }} "
        f"55% {{ transform:translateX({stop_x[s] - 70}px); opacity:1; }} 80% {{ transform:translateX({stop_x[s] - 70}px); opacity:{1 if s == 4 else .25}; }} "
        f"100% {{ transform:translateX({stop_x[s] - 70}px); opacity:0; }} }}\n"
        for i, (_, s, _, _) in enumerate(lanes))
    gate_svg = []
    for x, n, s, dets, disc in gates:
        if n == "Write gates":  # two thin bars: before the write lands, and after it
            gate_svg.append(f'<rect x="{x}" y="94" width="6" height="214" rx="3" class="bar"/>'
                            f'<rect x="{x + 9}" y="94" width="6" height="214" rx="3" class="bar w"/>')
        else:
            gate_svg.append(f'<rect x="{x}" y="94" width="14" height="214" rx="7" class="bar"/>')
        gate_svg.append(f'<text x="{x + 7}" y="336" text-anchor="middle" class="gname">{n}</text>'
                        f'<text x="{x + 7}" y="356" text-anchor="middle" class="gsub muted">{s}</text>')
        for k, d in enumerate(dets):
            cls = "gdet disc" if disc and k else "gdet muted"
            gate_svg.append(f'<text x="{x + 7}" y="{378 + k * 18}" text-anchor="middle" class="{cls}">{d}</text>')
    items = "".join(
        f'<rect x="70" y="{y - 9}" width="18" height="18" rx="4" class="item {k}" '
        f'style="animation-name:go{i};animation-delay:{i * 0.35:.2f}s;transform:translateX({stop_x[s] - 70}px)"/>'
        + (f'<text x="{gx[1] + 26}" y="{y + 5}" class="blk" style="animation-delay:{i * 0.35:.2f}s">{lab}</text>' if lab else "")
        for i, (y, s, k, lab) in enumerate(lanes))
    body = f"""
<text x="56" y="56" class="h">Problems stop at the cheapest gate that can catch them</text>
<text x="56" y="80" class="gsub muted">red: blocked at a write gate or by a script · amber: caught by the evaluator · green: reaches people, who decide last</text>
{''.join(gate_svg)}
{items}
"""
    return svg(1200, 450, "The check ladder: write gates, sensors, evaluator, people",
               "Pieces of work move right through four gates. With the Ontology part on, write gates run first: the pre "
               "gate checks shape and policy and blocks an unverified claim or an unclassified sensitive field; the post gate "
               "records provenance in the ledger. Then the deterministic sensors catch what a script can find, and the "
               "separate evaluator catches the rest, including the discernment checks: neti neti strips what is unproven, "
               "and shreyas over preyas prefers the lasting fix over the pleasing one. Only clean work reaches people, "
               "and a person decides last.", style, body)


# ------------------------------------------------------------------ loop: miss becomes a fix
def loop() -> str:
    rows = [("Same comment, two review rounds", "a rule in CLAUDE.md or ux-context"),
            ("One-off UI built twice", "a component in system/"),
            ("A grep could have caught it", "a sensor in harness_check.py"),
            ("Only judgement catches it", "a line in the gate rubric"),
            ("Someone re-explains context", "a line in the brief or ux-context"),
            ("A rule quietly stops holding", "an eval case, re-run until 3 of 3")]
    period = 12.5
    each = period / len(rows)
    rws = []
    for i, (miss, fix) in enumerate(rows):
        y = 112 + i * 44
        d = i * each
        rws.append(
            f'<g class="row" style="animation-delay:{d:.2f}s">'
            f'<rect x="420" y="{y - 26}" width="720" height="38" rx="10" class="rowbg" style="animation-delay:{d:.2f}s"/>'
            f'<text x="440" y="{y}" class="miss">{miss}</text>'
            f'<text x="770" y="{y}" class="arrow muted">→</text>'
            f'<text x="800" y="{y}" class="fix">{fix}</text></g>')
    style = f"""
  .circ {{ fill:none; stroke:var(--line); stroke-width:10; }}
  .circflow {{ fill:none; stroke:var(--accent); stroke-width:10; stroke-linecap:round; stroke-dasharray:90 450;
              transform-origin:200px 210px; animation: rot 6s linear infinite; }}
  .ctext {{ font-size:20px; font-weight:700; }}
  .csub {{ font-size:14px; }}
  .h {{ font-size:22px; font-weight:700; }}
  .miss {{ font-size:16px; }}
  .fix {{ font-size:16px; font-weight:650; fill:var(--accent); }}
  .arrow {{ font-size:18px; }}
  .rowbg {{ fill:var(--accent-soft); opacity:0; animation: hl {period}s ease-in-out infinite; }}
  @keyframes rot {{ to {{ transform: rotate(360deg); }} }}
  @keyframes hl {{ 0% {{ opacity:0; }} 4% {{ opacity:1; }} 18% {{ opacity:1; }} 24% {{ opacity:0; }} 100% {{ opacity:0; }} }}
"""
    # With Ontology on, a resolved problem becomes a learning (references/ontology.md, "learning loop").
    steps = [("A person resolves it", ["a feedback row or", "failure marked fixed"]),
             ("Draft learning", ["with its reasoning,", "in the person's words"]),
             ("A person confirms", ["the resolver or a lead;", "nothing acts before"]),
             ("It acts next time", ["prevents, foresees;", "auto-resolves only", "if marked safe"]),
             ("Generic ones travel", ["from a master to", "every new harness"])]
    ly, lw, lg, lh = 444, 198, 24.5, 102
    lstep = period / len(steps)
    chain = ['<text x="56" y="420" class="h2">With Ontology on: a resolved problem becomes a learning</text>']
    for i, (name, subs) in enumerate(steps):
        x = 56 + i * (lw + lg)
        d = i * lstep
        chain.append(f'<rect x="{x:.1f}" y="{ly}" width="{lw}" height="{lh}" rx="12" class="lbox" style="animation-delay:{d:.2f}s"/>'
                     f'<text x="{x + 16:.1f}" y="{ly + 30}" class="lname">{name}</text>'
                     + "".join(f'<text x="{x + 16:.1f}" y="{ly + 52 + k * 19}" class="lsub muted">{t}</text>' for k, t in enumerate(subs)))
        if i:
            ax = x - lg
            chain.append(f'<path d="M{ax + 3:.1f} {ly + lh / 2} H{x - 4:.1f}" class="link"/>'
                         f'<path d="M{x - 10:.1f} {ly + lh / 2 - 5} L{x - 4:.1f} {ly + lh / 2} L{x - 10:.1f} {ly + lh / 2 + 5}" class="head"/>')
    pov_y = 572
    chain.append(f'<rect x="56" y="{pov_y}" width="1088" height="44" rx="12" class="pov"/>'
                 f'<circle cx="80" cy="{pov_y + 22}" r="7" class="alert"/>'
                 f'<text x="98" y="{pov_y + 28}" class="povt"><tspan class="povb">A point of view is allowed when a person owns it:</tspan>'
                 f' it passes with an alert, a one-line why and a revisit date. Claude can never own one.</text>')
    body = f"""
<circle cx="200" cy="210" r="86" class="circ"/>
<circle cx="200" cy="210" r="86" class="circflow"/>
<text x="200" y="206" text-anchor="middle" class="ctext">a miss</text>
<text x="200" y="230" text-anchor="middle" class="csub muted">becomes a fix,</text>
<text x="200" y="248" text-anchor="middle" class="csub muted">not a reminder</text>
<text x="420" y="56" class="h">Learning: every miss becomes a fix</text>
{''.join(rws)}
{''.join(chain)}
"""
    style += f"""
  .h2 {{ font-size:18px; font-weight:700; }}
  .lbox {{ fill:var(--panel); stroke:var(--line); stroke-width:1.5; animation: lit {period}s ease-in-out infinite backwards; }}
  .lname {{ font-size:16px; font-weight:700; }}
  .lsub {{ font-size:14px; }}
  .link {{ fill:none; stroke:var(--muted); stroke-width:2; }}
  .head {{ fill:none; stroke:var(--muted); stroke-width:2; stroke-linecap:round; stroke-linejoin:round; }}
  .pov {{ fill:var(--warn-soft); stroke:var(--warn); stroke-width:1.5; }}
  .alert {{ fill:var(--warn); animation: pulse 4s ease-in-out infinite; }}
  .povt {{ font-size:15px; }}
  .povb {{ font-weight:700; }}
  @keyframes lit {{ 0% {{ fill:var(--panel); stroke:var(--line); }} 4% {{ fill:var(--accent-soft); stroke:var(--accent); }}
    18% {{ fill:var(--accent-soft); stroke:var(--accent); }} 24% {{ fill:var(--panel); stroke:var(--line); }} 100% {{ fill:var(--panel); stroke:var(--line); }} }}
  @keyframes pulse {{ 0%, 100% {{ opacity:1; }} 50% {{ opacity:.35; }} }}
"""
    return svg(1200, 640, "Learning: every miss becomes a permanent fix",
               "A rotating loop labelled 'a miss becomes a fix, not a reminder' beside six rows that light up in turn: "
               "a repeated comment becomes a rule, a repeated one-off UI a component, a greppable problem a sensor, "
               "a judgement problem a rubric line, re-explained context a line in the brief, and a rule that stops holding an eval case. "
               "Below, with the Ontology part on, the learning loop for resolved problems: a person resolves a problem, a draft "
               "learning is written with its reasoning, a person confirms it, and then it prevents and foresees repeats and "
               "auto-resolves them only when marked safe; generic learnings travel from a master to every new harness. "
               "A point of view is allowed when a person owns it: it passes with an alert, a reason and a revisit date.",
               style, body)


# ------------------------------------------------------------------ evals: the harness checks itself
def evals() -> str:
    rows = [("Scripts", "sensors, guard, records and dashboard give the right result", "free, seconds"),
            ("Behaviour", "Claude follows the rules in a throwaway copy, 3 runs each", "a few dollars"),
            ("Gate", "catches planted problems; invents none on a clean copy", "per project"),
            ("Flows", "no unlinked boxes, no dead ends, labelled branches", "per project"),
            ("Ontology", "adversarial writes are blocked: unevidenced claims, unclassified fields", "when on, free")]
    period = 10.0
    dots, labels = [], []
    for r, (name, what, cost) in enumerate(rows):
        y = 124 + r * 56
        labels.append(f'<text x="56" y="{y}" class="name">{name}</text>'
                      f'<text x="56" y="{y + 20}" class="what muted">{what}</text>'
                      f'<text x="1144" y="{y + 10}" text-anchor="end" class="cost muted">{cost}</text>')
        for k in range(3):
            d = r * 0.9 + k * 0.45
            anim = "flip" if (r, k) == (1, 1) else "pass"
            dots.append(f'<circle cx="{780 + k * 44}" cy="{y + 4}" r="13" class="dot" style="animation-name:{anim};animation-delay:{d:.2f}s"/>')
    # Meta-harness band: a candidate change is scored on the same evals and kept only if it beats main.
    my = 404
    meta = (f'<rect x="56" y="{my}" width="1088" height="76" rx="12" class="band"/>'
            f'<text x="76" y="{my + 32}" class="name">Meta-harness <tspan class="what muted">(Automation)</tspan></text>'
            f'<text x="76" y="{my + 54}" class="what muted">keeps one harness change only if these evals score better, with no regression</text>'
            f'<text x="756" y="{my + 32}" text-anchor="end" class="what muted">main</text>'
            f'<rect x="768" y="{my + 21}" width="240" height="12" rx="6" class="trk"/>'
            f'<rect x="768" y="{my + 21}" width="192" height="12" rx="6" class="base"/>'
            f'<text x="756" y="{my + 56}" text-anchor="end" class="what muted">change</text>'
            f'<rect x="768" y="{my + 45}" width="240" height="12" rx="6" class="trk"/>'
            f'<rect x="768" y="{my + 45}" width="228" height="12" rx="6" class="cand"/>'
            f'<text x="1024" y="{my + 56}" class="kept">kept, as a PR</text>')
    style = f"""
  .h {{ font-size:22px; font-weight:700; }}
  .sub {{ font-size:14px; }}
  .name {{ font-size:18px; font-weight:700; }}
  .what {{ font-size:14px; }}
  .cost {{ font-size:13px; }}
  .runs {{ font-size:13px; }}
  .dot {{ fill:var(--ok); animation-duration:{period}s; animation-iteration-count:infinite; animation-fill-mode:backwards; }}
  .note {{ font-size:13px; fill:var(--fail); opacity:0; animation: note {period}s ease-in-out infinite; animation-delay:1.35s; }}
  .band {{ fill:var(--panel); stroke:var(--line); stroke-width:1.5; }}
  .trk {{ fill:var(--line); }}
  .base {{ fill:var(--muted); }}
  .cand {{ fill:var(--ok); transform-box:fill-box; transform-origin:left center; animation: grow {period}s cubic-bezier(.4,0,.2,1) infinite backwards; animation-delay:4.5s; }}
  .kept {{ font-size:14px; font-weight:700; fill:var(--ok); animation: kept {period}s ease-in-out infinite backwards; animation-delay:4.5s; }}
  @keyframes pass {{ 0% {{ fill:var(--line); }} 8% {{ fill:var(--ok); }} 100% {{ fill:var(--ok); }} }}
  @keyframes flip {{ 0% {{ fill:var(--line); }} 8% {{ fill:var(--fail); }} 40% {{ fill:var(--fail); }} 48% {{ fill:var(--ok); }} 100% {{ fill:var(--ok); }} }}
  @keyframes note {{ 0% {{ opacity:0; }} 8% {{ opacity:1; }} 40% {{ opacity:1; }} 48% {{ opacity:0; }} 100% {{ opacity:0; }} }}
  @keyframes grow {{ 0% {{ transform:scaleX(0); }} 20% {{ transform:scaleX(1); }} 100% {{ transform:scaleX(1); }} }}
  @keyframes kept {{ 0% {{ opacity:0; }} 20% {{ opacity:0; }} 26% {{ opacity:1; }} 100% {{ opacity:1; }} }}
"""
    body = f"""
<text x="56" y="56" class="h">The harness checks itself</text>
<text x="56" y="80" class="sub muted">The gate checks the work. Evals check the harness: a rule only counts as holding at 3 of 3 runs.</text>
<text x="824" y="96" text-anchor="middle" class="runs muted">run 1 · 2 · 3</text>
{''.join(labels)}
{''.join(dots)}
<text x="824" y="222" text-anchor="middle" class="note">fails → becomes a task → fixed → re-run</text>
{meta}
<text x="56" y="514" class="sub muted">Every miss in the failure register and every rule the owner adds gets a case. Nothing fixes itself: a failure is a task with an owner.</text>
"""
    return svg(1200, 540, "The harness checks itself: evals in five layers, and the meta-harness that reads them",
               "Five rows, Scripts, Behaviour, Gate, Flows and Ontology, each with three run dots that turn green in turn. "
               "The ontology tests throw adversarial writes at the gates, an unevidenced claim and an unclassified sensitive "
               "field, and pass only when both are blocked. One behaviour run turns red first, is labelled 'fails, becomes a "
               "task, fixed, re-run', then turns green: a rule counts as holding only at three passes out of three. Below, "
               "the meta-harness scores one harness change against main on these evals and keeps it, as a pull request, only "
               "if it scores better with no regression.", style, body)


# ------------------------------------------------------------------ loops: two lanes, one rhythm
def _box(x, y, w, h, name, subs, cls, delay):
    out = [f'<g class="{cls}" style="animation-delay:{delay:.2f}s">'
           f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" class="box" style="animation-delay:{delay:.2f}s"/>'
           f'<text x="{x + 16}" y="{y + 30}" class="bname">{name}</text>']
    for k, s in enumerate(subs):
        out.append(f'<text x="{x + 16}" y="{y + 52 + k * 19}" class="bsub muted">{s}</text>')
    return "".join(out) + "</g>"


def loops() -> str:
    period = 12.0
    x0, w, gap, h = 56, 196, 27, 92
    lanes = [
        (150, "Orchestration loop", "runs the work", [
            ("Task queue", ["every open task"]),
            ("Route", ["person's work → a request", "the rest → a fresh worker"]),
            ("Script checks", ["records, QA, journeys"]),
            ("Separate judge", ["no tools, fresh context"]),
            ("PR a person merges", ["the loop never merges"])]),
        (356, "Meta-harness", "improves the harness itself", [
            ("Score main", ["behaviour evals, as is"]),
            ("Proposer", ["reads scores, failures", "and every earlier try"]),
            ("One change", ["to the harness only;", "the eval set is off limits"]),
            ("Keep only if better", ["more passes,", "no regression"]),
            ("PR a person merges", ["otherwise discarded"])]),
    ]
    step = period / 2 / 5
    body = []
    for li, (y, title, sub, nodes) in enumerate(lanes):
        base = li * period / 2  # the second lane starts half a period later: one rhythm, two lanes
        body.append(f'<text x="{x0}" y="{y - 16}"><tspan class="lane">{title}</tspan>'
                    f'<tspan dx="12" class="lsub muted">{sub}</tspan></text>')
        for i, (name, subs) in enumerate(nodes):
            x = x0 + i * (w + gap)
            body.append(_box(x, y, w, h, name, subs, "node", base + i * step))
            if i:
                ax = x - gap
                body.append(f'<path d="M{ax + 3} {y + h / 2} H{x - 4}" class="link"/>'
                            f'<path d="M{x - 10} {y + h / 2 - 5} L{x - 4} {y + h / 2} L{x - 10} {y + h / 2 + 5}" class="head"/>')
    # retry: judge back to route, under the lane
    y1 = lanes[0][0] + h
    xa, xb = x0 + 3 * (w + gap) + w / 2, x0 + 1 * (w + gap) + w / 2
    body.append(f'<path d="M{xa} {y1 + 4} C{xa} {y1 + 52}, {xb} {y1 + 52}, {xb} {y1 + 8}" class="retry"/>'
                f'<path d="M{xb - 6} {y1 + 16} L{xb} {y1 + 6} L{xb + 6} {y1 + 16}" class="rhead"/>'
                f'<text x="{(xa + xb) / 2}" y="{y1 + 62}" text-anchor="middle" class="rtext">fails → retry with only the failure evidence</text>')
    body.insert(0, f'<text x="{x0}" y="56" class="h">Automation: two loops, one rhythm</text>'
                f'<text x="{x0}" y="80" class="lsub muted">The orchestration loop runs the work; the meta-harness improves the harness. Neither merges its own work.</text>')
    body.append(f'<text x="{x0}" y="506" class="due">Both run only when due:</text>'
                f'<text x="{x0 + 196}" y="506" class="duesub muted">someone asks · 2 working days before a review · once a week otherwise. Each run costs real usage.</text>')
    style = f"""
  .h {{ font-size:22px; font-weight:700; }}
  .lane {{ font-size:20px; font-weight:700; fill:var(--ink); }}
  .lsub {{ font-size:15px; fill:var(--muted); }}
  .box {{ fill:var(--panel); stroke:var(--line); stroke-width:1.5; animation: lit {period}s ease-in-out infinite backwards; }}
  .bname {{ font-size:17px; font-weight:700; }}
  .bsub {{ font-size:14px; }}
  .link {{ fill:none; stroke:var(--muted); stroke-width:2; }}
  .head {{ fill:none; stroke:var(--muted); stroke-width:2; stroke-linecap:round; stroke-linejoin:round; }}
  .retry {{ fill:none; stroke:var(--warn); stroke-width:2; stroke-dasharray:6 8; animation: flow 6s linear infinite; }}
  .rhead {{ fill:none; stroke:var(--warn); stroke-width:2; stroke-linecap:round; stroke-linejoin:round; }}
  .rtext {{ font-size:14px; font-weight:600; fill:var(--warn); }}
  .due {{ font-size:16px; font-weight:700; }}
  .duesub {{ font-size:15px; }}
  @keyframes flow {{ to {{ stroke-dashoffset:-56; }} }}
  @keyframes lit {{ 0% {{ fill:var(--panel); stroke:var(--line); }} 4% {{ fill:var(--accent-soft); stroke:var(--accent); }}
    16% {{ fill:var(--accent-soft); stroke:var(--accent); }} 24% {{ fill:var(--panel); stroke:var(--line); }} 100% {{ fill:var(--panel); stroke:var(--line); }} }}
"""
    return svg(1200, 540, "Automation: the orchestration loop and the meta-harness",
               "The Automation add-on: two lanes that light up in one rhythm. The orchestration loop takes every open task, routes a person's work "
               "to a request and the rest to a fresh worker, checks the result with scripts and a separate judge, retries "
               "with only the failure evidence, and opens a pull request a person merges. The meta-harness scores main, "
               "has a proposer make one harness change, keeps it only if the evals pass more often with no regression, and "
               "opens a pull request. Both run only when due: on request, two working days before a review, or weekly.",
               style, "\n".join(body))


# ------------------------------------------------------------------ ontology: gates, graph, learning loop
def ontology() -> str:
    period = 12.0
    pre, post = 236, 456
    lanes = [(146, pre, "fail"), (196, 600, "ok"), (246, pre, "fail")]
    items = "".join(
        f'<rect x="80" y="{y - 9}" width="18" height="18" rx="4" class="item {k}" '
        f'style="animation-name:wr{i};animation-delay:{i * 0.5:.2f}s;transform:translateX({stop - 80 - (30 if k == "fail" else 0)}px)"/>'
        for i, (y, stop, k) in enumerate(lanes))
    keys = "".join(
        f"  @keyframes wr{i} {{ 0% {{ transform:translateX(0); opacity:0; }} 6% {{ opacity:1; }} "
        f"45% {{ transform:translateX({stop - 80 - (30 if k == 'fail' else 0)}px); opacity:1; }} "
        f"75% {{ transform:translateX({stop - 80 - (30 if k == 'fail' else 0)}px); opacity:{1 if k == 'ok' else .35}; }} "
        f"100% {{ transform:translateX({stop - 80 - (30 if k == 'fail' else 0)}px); opacity:0; }} }}\n"
        for i, (y, stop, k) in enumerate(lanes))
    gates = "".join(
        f'<rect x="{x}" y="118" width="14" height="156" rx="7" class="bar"/>'
        f'<text x="{x + 7}" y="300" text-anchor="middle" class="gname">{n}</text>'
        f'<text x="{x + 7}" y="320" text-anchor="middle" class="gsub muted">{s}</text>'
        for x, n, s in ((pre, "Pre-gate", "shape + policy"), (post, "Post-gate", "provenance + ledger")))
    blocks = "".join(
        f'<rect x="56" y="{y}" width="500" height="56" rx="10" class="blk"/>'
        f'<text x="72" y="{y + 24}" class="btitle">Blocked: {t}</text>'
        f'<text x="72" y="{y + 44}" class="bhint">fix hint: {h}</text>'
        for y, t, h in ((350, "a high-confidence claim with no evidence", "cite an evidence row whose source resolves"),
                        (416, "a sensitive field with no classification", "tag it from the pack, with its restrictions")))
    gx, gy = 640, 150
    graph = [  # (row, left, edge, right, tag)
        ("Claim", "supportedBy", "Evidence", "means: observation"),
        ("Decision", "explainedBy", "Rationale", "a person's words"),
        ("Point of view", "ownedBy", "Person", "a named person, never Claude")]
    g = [f'<text x="{gx}" y="{gy - 14}" class="h2">Knowledge graph: every link has a source</text>']
    for r, (a, e, b, tag) in enumerate(graph):
        y = gy + 12 + r * 92
        d = 5.5 + r * 0.6
        g.append(f'<rect x="{gx}" y="{y}" width="168" height="44" rx="22" class="gnode"/>'
                 f'<text x="{gx + 84}" y="{y + 28}" text-anchor="middle" class="gtext">{a}</text>'
                 f'<path d="M{gx + 172} {y + 22} H{gx + 330}" class="edge" style="animation-delay:{d:.2f}s"/>'
                 f'<path d="M{gx + 322} {y + 16} L{gx + 330} {y + 22} L{gx + 322} {y + 28}" class="ehead"/>'
                 f'<text x="{gx + 251}" y="{y + 14}" text-anchor="middle" class="elabel">{e}</text>'
                 f'<rect x="{gx + 336}" y="{y}" width="168" height="44" rx="22" class="gnode"/>'
                 f'<text x="{gx + 420}" y="{y + 28}" text-anchor="middle" class="gtext">{b}</text>'
                 f'<text x="{gx + 420}" y="{y + 64}" text-anchor="middle" class="gtag">{tag}</text>')
    # The three layers the part is made of, on the definitions they rest on (references/ontology.md).
    layers = [("Definitions and rules", ["classes, shapes, policies", "and a project pack"]),
              ("Semantic layer", ["one shared vocabulary;", "every record tagged with", "the concepts it names"]),
              ("Knowledge graph", ["records become nodes;", "every link keeps its source"]),
              ("GraphRAG", ["text and concept hits,", "expanded through the graph,", "go into the prompt as data"])]
    lw, lgap, ly = 251, 28, 528
    lp = ['<text x="56" y="512" class="h2">Three layers on one set of definitions</text>']
    for i, (t, subs) in enumerate(layers):
        x = 56 + i * (lw + lgap)
        lp.append(f'<rect x="{x}" y="{ly}" width="{lw}" height="92" rx="12" class="chip" style="animation-delay:{i * 1.2:.2f}s"/>'
                  f'<text x="{x + 16}" y="{ly + 28}" class="ltitle">{t}</text>'
                  + "".join(f'<text x="{x + 16}" y="{ly + 50 + k * 18}" class="lsub2 muted">{u}</text>' for k, u in enumerate(subs)))
        if i:
            lp.append(f'<path d="M{x - lgap + 4} {ly + 46} H{x - 5}" class="link"/>'
                      f'<path d="M{x - 11} {ly + 41} L{x - 5} {ly + 46} L{x - 11} {ly + 51}" class="head"/>')
    style = f"""
  .h {{ font-size:22px; font-weight:700; }}
  .h2 {{ font-size:18px; font-weight:700; }}
  .sub {{ font-size:15px; }}
  .lsub {{ font-size:15px; }}
  .bar {{ fill:var(--accent); opacity:.85; }}
  .gname {{ font-size:18px; font-weight:700; }}
  .gsub {{ font-size:14px; }}
  .wlabel {{ font-size:15px; font-weight:600; }}
  .item {{ animation-duration:{period}s; animation-iteration-count:infinite; animation-timing-function:cubic-bezier(.5,0,.3,1); animation-fill-mode:backwards; }}
  .ok {{ fill:var(--ok); }} .fail {{ fill:var(--fail); }}
  .blk {{ fill:var(--fail-soft); }}
  .btitle {{ font-size:15px; font-weight:700; fill:var(--fail); }}
  .bhint {{ font-size:14px; }}
  .gnode {{ fill:var(--panel); stroke:var(--accent); stroke-width:2; }}
  .gtext {{ font-size:16px; font-weight:700; }}
  .gtag {{ font-size:14px; fill:var(--ok); font-weight:600; }}
  .elabel {{ font-size:14px; fill:var(--accent); font-weight:600; }}
  .edge {{ fill:none; stroke:var(--accent); stroke-width:2; animation: emph {period}s ease-in-out infinite; }}
  .ehead {{ fill:none; stroke:var(--accent); stroke-width:2; stroke-linecap:round; stroke-linejoin:round; }}
  .link {{ fill:none; stroke:var(--muted); stroke-width:2; }}
  .head {{ fill:none; stroke:var(--muted); stroke-width:2; stroke-linecap:round; stroke-linejoin:round; }}
  .chip {{ fill:var(--panel); stroke:var(--line); stroke-width:1.5; animation: lit {period}s ease-in-out infinite backwards; }}
  .ltitle {{ font-size:16px; font-weight:700; }}
  .lsub2 {{ font-size:14px; }}
  @keyframes emph {{ 0% {{ stroke-width:2; }} 4% {{ stroke-width:5; }} 14% {{ stroke-width:2; }} 100% {{ stroke-width:2; }} }}
  @keyframes lit {{ 0% {{ fill:var(--panel); stroke:var(--line); }} 5% {{ fill:var(--accent-soft); stroke:var(--accent); }}
    30% {{ fill:var(--accent-soft); stroke:var(--accent); }} 40% {{ fill:var(--panel); stroke:var(--line); }} 100% {{ fill:var(--panel); stroke:var(--line); }} }}
{keys}"""
    body = f"""
<text x="56" y="56" class="h">Ontology: semantic layer, knowledge graph, GraphRAG</text>
<text x="56" y="82" class="sub muted">An add-on for regulated or evidence-heavy work. Every write is checked, then remembered; the records stay the truth.</text>
<text x="56" y="128" class="wlabel muted">a write</text>
{gates}
{items}
{blocks}
{''.join(g)}
{''.join(lp)}
"""
    return svg(1200, 650, "Ontology: semantic layer, knowledge graph and GraphRAG, with gates on every write",
               "A write passes a pre-gate that checks shape and policy: a high-confidence claim with no evidence and a "
               "sensitive field with no classification are blocked, each with a fix hint. A clean write passes the post-gate, "
               "which records its provenance in the graph and the ledger. In the graph a Claim is supportedBy Evidence tagged "
               "with its means of knowledge, a Decision is explainedBy a Rationale, and a point of view is owned by a named "
               "person. Below, the part's three layers on one set of definitions and rules (classes, shapes, policies and a "
               "project pack): a semantic layer, one shared vocabulary that tags every record with the concepts it names; "
               "a knowledge graph, where records become nodes and every link keeps its source; and GraphRAG, where text "
               "and concept hits are expanded through the graph and go into the prompt context, labelled as data.",
               style, body)


# ------------------------------------------------------------------ growth: Core first, add a part when a signal fires
# Signals and thresholds follow check_growth() in the template's scripts/harness_check.py.
def growth() -> str:
    period = 10.0
    lanes = [(104, "a team of 3 or more", "or 8+ weeks, or 20 open tasks", "automation", "Automation"),
             (204, "a regulated brief", "or 20+ insights to keep traceable", "ontology", "Ontology")]
    body = ['<text x="56" y="56" class="h">Start at Core; add a part when a signal fires</text>',
            '<text x="56" y="80" class="sub muted">The harness check reports the signals. One command adds the part, '
            'and never touches the records.</text>',
            '<rect x="56" y="104" width="280" height="170" rx="14" class="core"/>',
            '<text x="76" y="136" class="t">Core</text><text x="132" y="136" class="s muted">every project</text>']
    for k, name in enumerate(["Rails", "Memory", "Moves", "Checks", "Learning"]):
        y = 164 + k * 22
        body.append(f'<circle cx="82" cy="{y - 5}" r="5" class="cdot"/><text x="96" y="{y}" class="s">{name}</text>')
    for i, (y, sig, sig2, arg, part) in enumerate(lanes):
        d = i * period / 2
        mid = y + 35
        body.append(
            f'<path d="M336 {mid} H372" class="link"/><path d="M366 {mid - 5} L372 {mid} L366 {mid + 5}" class="head"/>'
            f'<rect x="380" y="{y}" width="280" height="70" rx="12" class="sig" style="animation-delay:{d:.2f}s"/>'
            f'<text x="398" y="{y + 30}" class="t2">{sig}</text><text x="398" y="{y + 52}" class="s muted">{sig2}</text>'
            f'<path d="M660 {mid} H696" class="link"/><path d="M690 {mid - 5} L696 {mid} L690 {mid + 5}" class="head"/>'
            f'<rect x="704" y="{y + 11}" width="220" height="48" rx="24" class="cmd" style="animation-delay:{d:.2f}s"/>'
            f'<text x="814" y="{y + 41}" text-anchor="middle" class="ct">add_part.py {arg}</text>'
            f'<path d="M924 {mid} H960" class="link"/><path d="M954 {mid - 5} L960 {mid} L954 {mid + 5}" class="head"/>'
            f'<rect x="968" y="{y}" width="176" height="70" rx="12" class="add" style="animation-delay:{d:.2f}s"/>'
            f'<text x="988" y="{y + 30}" class="t2">+ {part}</text><text x="988" y="{y + 52}" class="s muted">joins Core</text>')
    body.append('<text x="56" y="312" class="s muted">Nothing is forced on a project: each add-on costs upkeep and usage, '
                'so it joins when the work needs it.</text>')
    style = f"""
  .h {{ font-size:22px; font-weight:700; }}
  .sub {{ font-size:15px; }}
  .t {{ font-size:20px; font-weight:700; }}
  .t2 {{ font-size:16px; font-weight:700; }}
  .s {{ font-size:14px; }}
  .ct {{ font-size:15px; font-weight:700; fill:var(--accent); }}
  .core {{ fill:var(--panel); stroke:var(--accent); stroke-width:2; }}
  .cdot {{ fill:var(--accent); }}
  .link {{ fill:none; stroke:var(--muted); stroke-width:2; }}
  .head {{ fill:none; stroke:var(--muted); stroke-width:2; stroke-linecap:round; stroke-linejoin:round; }}
  .sig {{ fill:var(--panel); stroke:var(--line); stroke-width:1.5; animation: sig {period}s ease-in-out infinite backwards; }}
  .cmd {{ fill:var(--accent-soft); stroke:var(--accent); stroke-width:1.5; animation: cmd {period}s ease-in-out infinite backwards; }}
  .add {{ fill:var(--accent-soft); stroke:var(--accent); stroke-width:2; stroke-dasharray:6 0;
          animation: add {period}s ease-in-out infinite backwards; }}
  @keyframes sig {{ 0% {{ stroke:var(--line); fill:var(--panel); }} 6% {{ stroke:var(--warn); fill:var(--warn-soft); }}
    30% {{ stroke:var(--warn); fill:var(--warn-soft); }} 40% {{ stroke:var(--line); fill:var(--panel); }} 100% {{ stroke:var(--line); fill:var(--panel); }} }}
  @keyframes cmd {{ 0%, 14% {{ fill:var(--panel); stroke:var(--line); }} 20% {{ fill:var(--accent-soft); stroke:var(--accent); }}
    100% {{ fill:var(--accent-soft); stroke:var(--accent); }} }}
  @keyframes add {{ 0%, 26% {{ fill:var(--bg); stroke-dasharray:6 5; }} 34% {{ fill:var(--accent-soft); stroke-dasharray:6 0; }}
    100% {{ fill:var(--accent-soft); stroke-dasharray:6 0; }} }}
"""
    return svg(1200, 340, "Growth path: start at Core, add a part when a signal fires",
               "A Core box holds Rails, Memory, Moves, Checks and Learning: every project has them. Two lanes lead out of it. "
               "When a team reaches 3 or more people, or the project runs past 8 weeks or 20 open tasks, the signal lights "
               "and add_part.py automation adds the Automation part, whose dashed outline turns solid. When the brief "
               "mentions regulated work, or the insights pass 20, add_part.py ontology adds the Ontology part. The harness "
               "check reports the signals, and adding a part never touches the records.", style, "\n".join(body))


def main() -> None:
    for name, fn in [("hero", hero), ("workflow", workflow), ("checks", checks), ("loop", loop), ("evals", evals),
                     ("loops", loops), ("ontology", ontology), ("growth", growth)]:
        (OUT / f"{name}.svg").write_text(fn(), encoding="utf-8")
        print(f"wrote docs/visuals/{name}.svg")


if __name__ == "__main__":
    main()
