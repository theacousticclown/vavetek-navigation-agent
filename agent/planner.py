def generate_routes(scene, max_altitude=None, max_distance=None, clearance=None, preference=None):
    start, goal = scene['start'], scene['goal']
    cap = scene['max_altitude'] if max_altitude is None else max_altitude
    obstacles = scene['obstacles']
    clearance = scene['clearance'] if clearance is None else clearance
    candidates = []
    y_values = []
    for obstacle in obstacles:
        y_values += [obstacle['min'][1]-clearance-0.1, obstacle['max'][1]+clearance+0.1]
    y_values += [1.0, 2.0, 8.0, 9.0]
    z_values = sorted(set([max(0.1, clearance), start[2], min(cap, start[2]+1.8)]))
    for y in sorted(set(round(y, 2) for y in y_values)):
        if 0 <= y <= scene['bounds']['max'][1]:
            for z in z_values:
                candidates.append([start, [3.4, y, z], [6.6, y, z], goal])
    for obstacle in obstacles:
        z = obstacle['max'][2]+clearance+0.1
        if z <= cap and z <= scene['bounds']['max'][2]:
            candidates.append([start, [3.4, 5, z], [6.6, 5, z], goal])
    for y in [7.6, 8.8, 9.8, 2.4, 1.2, 0.2]:
        for z in z_values:
            candidates.append([start, [3.4, y, z], [6.6, y, z], goal])
    output = []
    seen = set()
    for points in candidates:
        key = tuple(tuple(round(v, 3) for v in point) for point in points)
        if key not in seen:
            seen.add(key)
            output.append(points)
    return output
