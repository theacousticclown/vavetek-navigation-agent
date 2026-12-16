import math

def dist(a, b):
    return math.sqrt(sum((x-y)**2 for x, y in zip(a, b)))

def point_box_distance(p, box):
    return math.sqrt(sum((max(lo-v, 0.0, v-hi))**2 for v, lo, hi in zip(p, box['min'], box['max'])))

def segment_box_distance(a, b, box):
    def at(t):
        return point_box_distance([a[i]+t*(b[i]-a[i]) for i in range(3)], box)
    lo, hi = 0.0, 1.0
    for _ in range(70):
        m1 = lo+(hi-lo)/3
        m2 = hi-(hi-lo)/3
        if at(m1) < at(m2):
            hi = m2
        else:
            lo = m1
    return min(at(0), at(1), at((lo+hi)/2))

def route_metrics(points, obstacles):
    length = sum(dist(a, b) for a, b in zip(points, points[1:]))
    clearance = min((segment_box_distance(a, b, o) for a, b in zip(points, points[1:]) for o in obstacles), default=float('inf'))
    return length, clearance

def validate(points, scene, clearance=None, max_distance=None, max_altitude=None):
    clearance = scene['clearance'] if clearance is None else clearance
    max_distance = scene['max_distance'] if max_distance is None else max_distance
    max_altitude = scene['max_altitude'] if max_altitude is None else max_altitude
    fails = []
    lo = scene['bounds']['min']
    hi = scene['bounds']['max']
    if len(points) < 2 or len(points) > 30 or points[0] != scene['start'] or points[-1] != scene['goal']:
        return ['bounds']
    if any(any(p[i] < lo[i]-1e-6 or p[i] > hi[i]+1e-6 for i in range(3)) for p in points):
        fails.append('bounds')
    if any(p[2] > max_altitude+1e-6 for p in points):
        fails.append('altitude')
    length, minimum_clearance = route_metrics(points, scene['obstacles'])
    if minimum_clearance < clearance-1e-6:
        fails.append('obstacle_clearance')
    if length > max_distance+1e-6:
        fails.append('distance')
    return fails
