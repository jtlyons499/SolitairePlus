"""Map hit testing in logical screen coordinates."""
from math import hypot

def marker_points(positions, image_size, rect, offset=(0,0)):
    x,y,w,h = rect
    iw,ih = image_size
    return {code:(x+int(px*w/iw)+offset[0], y+int(py*h/ih)+offset[1]) for code,(px,py) in positions.items()}

def hit(points, pos, radius=32):
    if not points: return None
    code = min(points, key=lambda k: hypot(points[k][0]-pos[0], points[k][1]-pos[1]))
    return code if hypot(points[code][0]-pos[0], points[code][1]-pos[1]) <= radius else None
