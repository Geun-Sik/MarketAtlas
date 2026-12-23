"""Deterministic, zoom-level spatial bins. Query complete cells, not clipped viewports."""
import math

MAX_CELLS=2500

def grid_window(west,south,east,north,zoom,kind="grid"):
    if not (west<east and south<north): raise ValueError("Invalid bounds")
    # Binary powers are exactly representable, so server and client align globally.
    step=2.0**(4-min(zoom,18))
    if kind=="cluster": step*=8
    # Only coarsen by powers of two for abnormally large extents/hardware viewports.
    while (math.ceil((east-west)/step)+1)*(math.ceil((north-south)/step)+1)>MAX_CELLS:
        step*=2
    x0,y0=math.floor(west/step),math.floor(south/step)
    x1,y1=math.ceil(east/step),math.ceil(north/step)
    return step,(x0*step,y0*step,x1*step,y1*step)
