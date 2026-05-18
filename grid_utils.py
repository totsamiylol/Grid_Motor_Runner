def linspace(a, b, n):
    a = float(a)
    b = float(b)
    n = int(n)
    if n <= 0:
        return []
    if n == 1:
        return [(a + b) / 2.0]
    step = (b - a) / (n - 1)
    return [a + i * step for i in range(n)]

def build_grid_points(n, m, spacing, path_mode="row_major"):
    """Visit (row r, col c) in motor order. path_mode: row_major | snake_rows."""
    points = []
    for r in range(m):
        if path_mode == "snake_rows":
            cols = range(n) if (r % 2 == 0) else range(n - 1, -1, -1)
        else:
            cols = range(n)
        for c in cols:
            gx = c - (n // 2)
            gy = r - (m // 2)
            points.append((r, c, gx * spacing, gy * spacing))
    return points


if __name__ == "__main__":
    points = build_grid_points(5, 5, 100)
    print(points)