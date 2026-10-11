"""One look for every chart: fixed provider colors, one accent, recessive axes, KPI strip.

Colors were validated with the dataviz palette checker (light mode, white card surface,
all pairs, colour-blind checks). Change them only by re-running that check.
"""
import plotly.graph_objects as go
import plotly.io as pio
from IPython.display import HTML

PROVIDER = {"Uber": "#2a78d6", "Lyft": "#4a3aa7"}  # color follows the provider, on every page
ACCENT = "#c98500"   # "the point" of a chart: headline series, highlighted bar
SECOND = "#0e8c63"   # the other half of a non-provider comparison (weekday/weekend, pay/keep)
INK, MUTED, GRID, NEUTRAL = "#1a1a1a", "#52514e", "#ececec", "#b8b8b4"  # NEUTRAL = de-emphasized bars
SEQUENTIAL = ["#fff6d6", "#ffe08a", "#f5b800", "#c98500", "#7a4f00"]  # one hue, light -> dark

pio.templates["pulse"] = go.layout.Template(
    layout=dict(
        font=dict(family="Inter, system-ui, sans-serif", size=13, color=INK),
        paper_bgcolor="white",
        plot_bgcolor="white",
        colorway=list(PROVIDER.values()),
        xaxis=dict(showgrid=False, linecolor=GRID, ticks="", automargin=True),
        yaxis=dict(gridcolor=GRID, zeroline=False, automargin=True),  # automargin: tick labels never clipped
        # entrywidth: fixed slots, because Plotly measures labels before the card is laid out
        # and got 0 px, stacking every entry at x=0.
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title_text="", entrywidth=90),
        hovermode="x unified",
        margin=dict(l=8, r=8, t=40, b=8),  # t: room for the legend that sits above the plot
    ),
    data=dict(scatter=[go.Scatter(line=dict(width=2), marker=dict(size=8))]),
)
pio.templates.default = "pulse"
# Load plotly.js once from its CDN (browser-cached across pages) instead of embedding ~4.8 MB
# into every page.
pio.renderers.default = "notebook_connected"


def tidy(fig):
    """Drop axis and legend titles: every card already has a title saying what is plotted."""
    return fig.update_xaxes(title_text=None).update_yaxes(title_text=None).update_layout(legend_title_text=None)


def label_ends(fig):
    """Name each line at its last point, so identity never rests on color alone."""
    for trace in fig.data:
        if len(trace.x):
            fig.add_annotation(x=trace.x[-1], y=trace.y[-1], text=trace.name, showarrow=False,
                               xanchor="left", xshift=8, font=dict(color=INK))
    return fig


def kpi_strip(tiles):
    """A row of KPI tiles from (label, value, note) tuples. All text is ours, never user input."""
    cells = "".join(
        f'<div class="kpi"><div class="kpi-label">{label}</div>'
        f'<div class="kpi-value">{value}</div><div class="kpi-note">{note}</div></div>'
        for label, value, note in tiles
    )
    return HTML(f'<div class="kpi-strip">{cells}</div>')
