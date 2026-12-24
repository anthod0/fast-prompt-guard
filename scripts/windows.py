def windows(t):
    for i in range(0, max(1, len(t) - 400), 800):
        yield i, t[i : i + 1200]
