"""Generate exact SVG diagrams in the Discord-to-AI-Agent documentation style."""

from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "assets"
NAVY, SLATE, PURPLE = "#101827", "#334155", "#5865F2"
BLUE, GREEN, AMBER = "#1e40af", "#166534", "#92400e"
INK, MUTED, LINE = "#ffffff", "#cbd5e1", "#94a3b8"


def start(height, title, description):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{height}" '
        f'viewBox="0 0 960 {height}" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)}</title><desc id="desc">{escape(description)}</desc>',
        '<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" '
        'orient="auto-start-reverse"><path d="M0 0 L8 4 L0 8" fill="#94a3b8"/></marker></defs>',
        f'<rect width="960" height="{height}" rx="20" fill="{NAVY}"/>',
        '<g font-family="Arial,sans-serif" text-anchor="middle">',
        text(480, 47, title, 28, bold=True),
    ]


def text(x, y, value, size=16, color=INK, bold=False):
    weight = ' font-weight="bold"' if bold else ""
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}"{weight}>{escape(value)}</text>'


def box(x, y, w, h, title, subtitle, color=SLATE):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{color}"/>'
            + text(x + w / 2, y + h / 2 - 4, title, 21, bold=True)
            + text(x + w / 2, y + h / 2 + 23, subtitle, 15, "#e2e8f0"))


def arrow(path, color=LINE, dashed=False):
    dash = ' stroke-dasharray="7 6"' if dashed else ""
    return (f'<path d="{path}" stroke="{color}" stroke-width="2.5" fill="none"'
            f'{dash} marker-end="url(#arrow)"/>')


def save(name, parts):
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text("\n".join(parts + ["</g></svg>"]) + "\n")


def build():
    p = start(260, "Ticker Gossip", "Two LangGraph workflows, one A2A handoff, and a sourced finance briefing.")
    p += [text(480, 85, "Your watchlist, with the news put in context.", 21, MUTED),
          box(42, 119, 270, 78, "LangGraph", "Explicit workflow and state", PURPLE),
          box(345, 119, 270, 78, "A2A", "Discovery, tasks, artifacts", BLUE),
          box(648, 119, 270, 78, "Streamlit", "A front end you can inspect", GREEN),
          text(480, 235, "GPT-5 nano in live mode  |  Zero external API calls in demo mode", 15, MUTED)]
    save("banner.svg", p)

    p = start(620, "Two services. One briefing.", "Streamlit invokes Watchlist. Watchlist fetches quotes and delegates company news to News Analyst over A2A.")
    p += [box(260, 85, 440, 83, "Streamlit front end", "Ticker input, progress, source links", PURPLE),
          arrow("M480 168 V198 H240 V231"), text(378, 196, "A2A request", 14, MUTED),
          box(50, 240, 360, 132, "Watchlist Agent", "LangGraph + GPT-5 nano summary", BLUE),
          text(230, 349, "Port 9000 · at most one model call", 14, MUTED),
          box(550, 240, 360, 132, "News Analyst Agent", "LangGraph + GPT-5 nano labels", PURPLE),
          text(730, 349, "Port 9001 · at most one model call", 14, MUTED),
          arrow("M410 283 H540"), text(480, 265, "Delegate", 14, MUTED),
          arrow("M550 331 H420"), text(480, 357, "Artifact", 14, MUTED),
          text(480, 311, "A2A", 18, bold=True),
          arrow("M230 372 V430"), arrow("M730 372 V430"),
          box(50, 440, 360, 85, "Quote API", "Finnhub · price, change, timestamp", SLATE),
          box(550, 440, 360, 85, "Company-news API", "Finnhub · headlines and source URLs", SLATE),
          text(480, 568, "Each service owns its workflow. A2A carries requests, progress, and results.", 17, MUTED),
          text(480, 596, "Live: up to two model calls total. Demo: fictional evidence and deterministic labels.", 15, MUTED)]
    save("architecture.svg", p)

    p = start(760, "From watchlist to briefing", "Six explicit stages from a submitted watchlist to a validated briefing artifact.")
    stages = [
        ("1  Submit a watchlist", "Streamlit validates up to five ticker symbols", PURPLE),
        ("2  Fetch quotes", "Watchlist gets prices and timestamps", BLUE),
        ("3  Delegate over A2A", "Discover News Analyst and start a remote task", AMBER),
        ("4  Classify the news", "News Analyst retrieves and labels source evidence", PURPLE),
        ("5  Compose the brief", "Watchlist combines quotes and classified news", BLUE),
        ("6  Deliver a JSON artifact", "Show the brief, sources, progress, and usage", GREEN),
    ]
    for i, (title, subtitle, color) in enumerate(stages):
        y = 82 + i * 100
        p.append(box(180, y, 600, 76, title, subtitle, color))
        if i < len(stages) - 1:
            p.append(arrow(f"M480 {y + 76} V{y + 94}"))
    p += [text(480, 715, "Fixed graph stages keep the work bounded and the handoff visible.", 17, MUTED),
          text(480, 742, "No broker integration. News labels describe the supplied evidence.", 15, MUTED)]
    save("workflow.svg", p)

    p = start(690, "What crosses the A2A boundary", "A JSON-RPC request over HTTP initiates an SSE response carrying task state, artifacts, and completion.")
    p += [box(58, 85, 340, 78, "Watchlist client", "Calls a remote capability", BLUE),
          box(562, 85, 340, 78, "News A2A endpoint", "Owns the remote task", PURPLE),
          '<path d="M228 164 V598 M732 164 V598" stroke="#334155" stroke-width="2" stroke-dasharray="6 6"/>']
    exchanges = [
        (203, True, "GET /.well-known/agent-card.json", SLATE),
        (269, False, "Agent Card: skills and capabilities", SLATE),
        (335, True, "POST message/stream + ticker data", AMBER),
        (401, False, "SSE: task ID and working updates", BLUE),
        (467, False, "SSE: classified-news JSON artifact", PURPLE),
        (533, False, "SSE: completed status", GREEN),
    ]
    for y, forward, label, color in exchanges:
        p.append(arrow(f"M{228 if forward else 732} {y} H{732 if forward else 228}"))
        p.append(f'<rect x="278" y="{y-23}" width="404" height="43" rx="10" fill="{color}"/>')
        p.append(text(480, y + 4, label, 15, bold=True))
    p += [text(480, 612, "HTTP transports the data. JSON-RPC names the operation. SSE frames the updates.", 16, MUTED),
          text(480, 642, "A2A defines the task and artifact contract. LangGraph executes the work.", 16, MUTED),
          text(480, 672, "Protocol 0.3 JSON-RPC binding · local loopback in this teaching version", 14, MUTED)]
    save("a2a-protocol.svg", p)


if __name__ == "__main__":
    build()
