"""
Live 3D viewer for our Rubik's Cube. You can drag with the mouse to rotate the view. Buttons at the footer allow for resetting the view.
"""
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

HEX = {"White": "#ffffff", "Yellow": "#ffd500", "Red": "#c41e3a",
       "Orange": "#ff5800", "Blue": "#0051ba", "Green": "#009b48"}


class CubeView:
    def __init__(self, delay=0.1):
        self.delay = delay  # seconds to pause after each move
        self.fig = None

    @staticmethod
    def _plot_xyz(p):
        # Cube coords are (x, y-up, z-toward-front) matplotlib wants z-up.
        x, y, z = p
        return (x, -z, y)

    def _polygons(self, cube, size=0.96):
        polys = []
        for face in cube.FACE_COLORS:
            normal = cube.FACE_VECTORS[face]
            a, b = [i for i in range(3) if normal[i] == 0]
            for r in range(3):
                for c in range(3):
                    pos = cube._3D_position(face, r, c)
                    center = [pos[i] + 0.5 * normal[i] for i in range(3)]
                    corners = []
                    for da, db in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                        p = center[:]
                        p[a] += da * size / 2
                        p[b] += db * size / 2
                        corners.append(self._plot_xyz(p))
                    polys.append(corners)
        return polys

    @staticmethod
    def _colors(cube):
        return [HEX[cube.faces[face][r][c]] for face in cube.FACE_COLORS for r in range(3) for c in range(3)]

    def _setup(self, cube):
        plt.ion()
        self.fig = plt.figure(figsize=(6, 6))
        self.ax = self.fig.add_subplot(projection="3d")
        self.ax.set_xlim(-1.6, 1.6)
        self.ax.set_ylim(-1.6, 1.6)
        self.ax.set_zlim(-1.6, 1.6)
        self.ax.set_box_aspect((1, 1, 1))
        self.ax.set_axis_off()
        self.ax.view_init(elev=25, azim=-50)  # shows Up, Front, Right in an isometric view
        self.polys = Poly3DCollection(self._polygons(cube), edgecolors="black", linewidths=2)
        self.ax.add_collection3d(self.polys)
        self.fig.show()

    def update(self, cube):
        if self.fig is None or not plt.fignum_exists(self.fig.number):
            self._setup(cube)  # reopen the window if needed
        self.polys.set_facecolor(self._colors(cube))
        self.fig.canvas.draw_idle()
        plt.pause(self.delay)