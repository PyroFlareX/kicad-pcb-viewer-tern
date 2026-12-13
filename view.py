#!/usr/bin/python3
"""KiCad 10 flatpak plots -> one PNG, or a JSON-lines Tern worker."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import tempfile
import time

import gi
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import GdkPixbuf, GLib

COLORS = {'F.Cu': '#ff7064', 'B.Cu': '#519fff', 'In1.Cu': '#c591ff',
          'In2.Cu': '#ffaf56', 'In3.Cu': '#41dbac', 'In4.Cu': '#ea81c7',
          'Edge.Cuts': '#edf4ff'}
AREAS = {'north': (118, 99, 29, 14), 'south': (118, 131, 29, 15),
         'j3': (98, 144, 18, 30), 'j4': (155, 99, 28, 19)}
BG = '#101723'


def area(value):
    if value in AREAS:
        return AREAS[value]
    try:
        x, y, w, h = map(float, value.split(','))
    except ValueError:
        raise argparse.ArgumentTypeError('expected north/south/j3/j4 or x,y,width,height')
    if not all(map(math.isfinite, (x, y, w, h))) or min(w, h) <= 0:
        raise argparse.ArgumentTypeError('invalid area')
    return x, y, w, h


def layers(board):
    with board.open() as f:
        header = f.read(8192).split('(setup')[0]
    return {name: (alias or name).replace('.', '_') for name, alias in re.findall(
        r'\(\d+\s+"?([^"\s]+)"?\s+\w+(?:\s+"([^"/]+)")?\)', header) if name in COLORS}


def plot(board, folder, names, selected):
    cmd = ['flatpak', 'run', f'--filesystem={board.parent}:ro', f'--filesystem={folder}',
           '--command=kicad-cli', 'org.kicad.KiCad', 'pcb', 'export', 'svg',
           '--mode-multi', '--black-and-white', '--page-size-mode', '1',
           '--exclude-drawing-sheet', '-l', ','.join(selected), '-o', folder, board]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout or 'KiCad export failed')
    for name in selected:
        svg = (folder / f'{board.stem}-{names[name]}.svg').read_text()
        body = svg[svg.index('<g '):svg.rindex('</svg>')]
        if name == 'Edge.Cuts':
            body = body.replace('stroke-width:0.0500;', 'stroke-width:0.1200;')
        else:
            # KiCad 10 plots pad polygons first, stroked tracks, then solid pours.
            # Fade the latter so copper planes don't obscure the other layers.
            start = body.rfind('<path d="M', 0, body.find('#FFFFFF'))
            if start < 0 and name.startswith('In'):
                start = 0  # solid reference plane with no tracks
            if start >= 0:
                body = body[:start] + body[start:].replace('<path style="fill:#000000;',
                                                           '<path opacity="0.18" style="fill:#000000;')
        yield body.replace('#000000', COLORS[name]).replace('#FFFFFF', BG)


def bounds(edge):
    # Page mode 1 preserves the board's mm coordinates, unlike fit-page-to-board.
    points = re.findall(r'[ML](-?[\d.]+) (-?[\d.]+)', edge)
    if not points:
        raise ValueError('No outline lines; specify --area')
    xs, ys = zip(*((float(x), float(y)) for x, y in points))
    return min(xs)-1, min(ys)-1, max(xs)-min(xs)+2, max(ys)-min(ys)+2


def overlay(report, scale):
    lines, dots = [], []
    for row in report.read_text().splitlines():
        if not re.match(r'\|\s*\d+\s*\|', row):
            continue
        a, b = re.findall(r'@\s*(-?[\d.]+),\s*(-?[\d.]+)', row)
        lines.append(f'M{a[0]} {a[1]}L{b[0]} {b[1]}')
        for x, y in (a, b):
            dots.append(f'<circle cx="{x}" cy="{y}" r="{3.5/scale}"/>')
    if not lines:
        raise ValueError('No coordinate pairs in worklist')
    return (f'<g stroke="#fff37a" fill="none"><path d="{"".join(lines)}" '
            f'stroke-width="{1.6/scale}" stroke-dasharray="{6/scale} {4/scale}"/>'
            f'<g stroke-width="{2/scale}">{"".join(dots)}</g></g>'), len(lines)


def render(board, out, config, report):
    names = layers(board)
    requested = config['layers'] or [n for n in ('B.Cu', 'In3.Cu', 'F.Cu') if n in names]
    selected = list(dict.fromkeys(['Edge.Cuts', *requested]))
    if missing := set(selected) - names.keys():
        raise ValueError('Unavailable: ' + ', '.join(missing))
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)
        edge, *plots = plot(board, folder, names, selected)
        region = config.get('area')
        x, y, w, h = area(region) if isinstance(region, str) and region else region or bounds(edge)
        scale = 1800 / max(w, h)
        width, height = max(1, round(w*scale)), max(1, round(h*scale))
        links, count = overlay(report, scale) if config['links'] else ('', 0)
        opacity = 0.77 if len(plots) > 1 else 1
        loader = GdkPixbuf.PixbufLoader.new_with_type('svg')
        loader.write((f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                      f'viewBox="{x} {y} {w} {h}"><rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{BG}"/>').encode())
        for body in plots:
            loader.write(f'<g opacity="{opacity}">{body}</g>'.encode())
        loader.write(f'{edge}{links}</svg>'.encode())
        loader.close()
        png = folder / 'frame.png'
        loader.get_pixbuf().savev(str(png), 'png', ['compression'], ['2'])
        png.replace(out)
    return dict(path=str(out), layers=selected[1:], available=list(names), links=count,
                area=[x, y, w, h],
                stamp=time.strftime('%H:%M:%S', time.localtime(board.stat().st_mtime)))


def watch(board, out, config, report):
    # stdin EOF also shuts down the worker on daemon reload. No idle renders.
    previous = None
    pending = b''
    while True:
        try:
            inputs = [board, report] if config['links'] else [board]
            def signature():
                return [(s.st_ino, s.st_mtime_ns, s.st_size) for s in map(Path.stat, inputs)]
            current = signature()
            if current != previous:
                time.sleep(0.45)
                if current != signature():
                    continue
                previous = current
                frame = render(board, out, config, report)
                if current != signature():
                    continue
                print(json.dumps(frame), flush=True)
        except (OSError, ValueError, RuntimeError, GLib.Error, subprocess.TimeoutExpired) as exc:
            print(json.dumps({'error': str(exc)[:300]}), flush=True)
        if select.select([sys.stdin], [], [], 4)[0]:
            chunk = os.read(0, 4096)
            if not chunk:
                return
            pending += chunk
            if b'\n' in pending:
                complete, pending = pending.rsplit(b'\n', 1)
                config = json.loads(complete.splitlines()[-1])
                previous = None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('board', type=Path)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--layers', help='comma-separated KiCad names, back to front')
    p.add_argument('--area', type=area, help='north/south/j3/j4 or x,y,width,height (mm)')
    p.add_argument('--links', action='store_true')
    p.add_argument('--worker', action='store_true', help='read view changes as JSON lines on stdin')
    args = p.parse_args()
    board = args.board.resolve()
    out = args.output.absolute()
    if board.suffix != '.kicad_pcb' or out.suffix != '.png':
        p.error('expected .kicad_pcb input and .png output')
    out.parent.mkdir(parents=True, exist_ok=True)
    config = dict(layers=args.layers.split(',') if args.layers else [], area=args.area, links=args.links)
    report = board.parent / 'docs/open-links.md'
    if args.worker:
        watch(board, out, config, report)
    else:
        print(json.dumps(render(board, out, config, report)))


if __name__ == '__main__':
    main()
