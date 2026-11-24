"""A compact SVG ancestry diagram with accessible HTML commit labels."""
from urllib.parse import quote
from dash import html


def build_commit_graph(commits):
    if not commits:
        return html.P('No commits yet.', className='git-graph-empty')

    lanes = []
    positions, edges = [], []
    max_lanes = 1
    for row, commit in enumerate(commits):
        sha = commit['sha']
        if sha not in lanes:
            lanes.append(sha)
        before = list(lanes)
        lane = lanes.index(sha)
        parents = commit['parents']
        if parents and parents[0] not in lanes:
            lanes[lane] = parents[0]
        else:
            lanes.pop(lane)
        for parent in parents[1:]:
            if parent not in lanes:
                lanes.append(parent)
        positions.append((lane, row))
        for other in before:
            if other != sha:
                edges.append((before.index(other), row, lanes.index(other), row + 1))
        for parent in parents:
            edges.append((lane, row, lanes.index(parent), row + 1))
        max_lanes = max(max_lanes, len(before), len(lanes))

    step, row_height = 18, 68
    width, height = max_lanes * step + 14, len(commits) * row_height
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">']
    for start_lane, start_row, end_lane, end_row in edges:
        x1, y1 = 12 + start_lane * step, 24 + start_row * row_height
        x2, y2 = 12 + end_lane * step, 24 + end_row * row_height
        mid = (y1 + y2) / 2
        svg.append(f'<path d="M{x1},{y1} C{x1},{mid} {x2},{mid} {x2},{y2}" fill="none" stroke="#8c9fb6" stroke-width="1.5"/>')
    for (lane, row), commit in zip(positions, commits):
        x, y = 12 + lane * step, 24 + row * row_height
        if commit['is_head']:
            svg.append(f'<circle cx="{x}" cy="{y}" r="7" fill="#e4ebf3"/>')
        svg.append(f'<circle cx="{x}" cy="{y}" r="3.5" fill="{"#244d74" if commit["is_head"] else "#fbfcfe"}" stroke="#244d74" stroke-width="1.5"/>')
    svg.append('</svg>')

    rows = []
    for commit in commits:
        labels = ([html.Span('HEAD', className='commit-ref commit-head')] if commit['is_head'] else [])
        labels += [html.Span(ref, className='commit-ref', title=ref) for ref in commit['refs']]
        rows.append(html.Li([
            html.Div(commit['summary'], className='commit-summary', title=commit['summary']),
            html.Div([html.Code(commit['sha'][:7]), *labels], className='commit-meta'),
        ], className='commit-row', title=f"{commit['sha']} · {', '.join(commit['refs'])}"))
    return html.Div([
        html.Img(src='data:image/svg+xml,' + quote(''.join(svg)),
                 alt='Commit ancestry diagram. Lines connect each commit to its parents.',
                 className='commit-lanes'),
        html.Ol(rows, className='commit-list', style={'marginLeft': f'{width}px'}),
    ], className='commit-diagram', style={'minWidth': f'{width + 140}px'})
