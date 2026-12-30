from .grid import Grid

DENSITY_THRESHOLD = 2.0


class DensityAccumulator:
    def __init__(self, grid: Grid):
        self.grid = grid
        self.width = grid.width
        size = grid.width * grid.height

        self.visits = [0] * size

        self.peak_density = [0.0] * size
        self.ticks_above = [0] * size

        self.first_crowded = [-1] * size
        self.last_crowded = [-1] * size
        self.tick = 0

        self._window: list[list[int]] = []
        self._window_size: list[int] = []
        for y in range(grid.height):
            for x in range(grid.width):
                cells = [
                    ny * grid.width + nx
                    for ny in range(max(0, y - 1), min(grid.height, y + 2))
                    for nx in range(max(0, x - 1), min(grid.width, x + 2))
                    if grid.is_walkable(nx, ny)
                ]
                self._window.append(cells)
                self._window_size.append(len(cells))

    def record(self, occupancy: list[int], occupied: list[int], tick: int = 0) -> None:
        window_sums: dict[int, int] = {}
        window = self._window
        visits = self.visits

        for index in occupied:
            count = occupancy[index]
            visits[index] += count
            for neighbour in window[index]:
                window_sums[neighbour] = window_sums.get(neighbour, 0) + count

        peak = self.peak_density
        above = self.ticks_above
        sizes = self._window_size
        for index, total in window_sums.items():
            density = total / sizes[index]
            if density > peak[index]:
                peak[index] = density
            if density >= DENSITY_THRESHOLD:
                above[index] += 1
                if self.first_crowded[index] < 0:
                    self.first_crowded[index] = tick
                self.last_crowded[index] = tick

    def as_dict(self) -> dict:
        return {
            "width": self.grid.width,
            "height": self.grid.height,
            "visits": self.visits,
            "peak_density": [round(v, 2) for v in self.peak_density],
            "ticks_above_threshold": self.ticks_above,
            "first_crowded_tick": self.first_crowded,
            "last_crowded_tick": self.last_crowded,
            "threshold": DENSITY_THRESHOLD,
        }
