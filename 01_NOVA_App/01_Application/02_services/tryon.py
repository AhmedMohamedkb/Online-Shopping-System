"""AR virtual try-on: where the 3D watch and phone go on the user's hand, where headphones go on the head, and how they
are turned.

The gesture service finds the hand's 21 points twice: on the picture (x, y from 0 to 1) and in real space
(world points, in metres, from MediaPipe Hand Landmarker). From the real-space points the hand gets three axes:

  along    wrist -> middle knuckle (the way the fingers point; the forearm goes the other way)
  across   index knuckle -> little-finger knuckle
  out      at right angles to both: out of the back of the hand or the palm

The watch sits on the wrist with its strap round the forearm (model x = along) and its face on the back of the hand, as
a real one: with the palm to the camera only the strap is seen. The phone lies in the palm with its long side along the
fingers (model y = along), and its screen is turned to the camera. The page draws the model (nova3d.js) over the live camera picture; nothing is saved.

Headphones use 4 of the 478 face points: both sides of the face next to the ears, the top of the forehead and the chin.

Self-test: python tryon.py
"""
import numpy as np  # math on arrays

WRIST, INDEX_MCP, MIDDLE_MCP, PINKY_MCP = 0, 5, 9, 17  # numbers of the hand points we use
PALM = (0, 5, 9, 13, 17)  # points around the palm; their average is the palm's centre
SIZE = {"watch": 1.0, "phone": 1.0}  # side of the model's square, in hand lengths (wrist to middle knuckle)
# "phone" is anything held in the palm: its size here is one hand length, and the page makes it as big as it really is.
WATCH_BACK = 0.28  # the watch sits this much of a hand length behind the wrist, on the forearm
CALM, QUICK = 0.18, 0.75  # share of the new pose in each picture: little while still (no shaking), much while moving (no lag)


def _unit(v):  # makes a direction 1 long
    """The vector made 1 long (unchanged if it is almost 0)."""
    n = np.linalg.norm(v)  # its length
    return v / n if n > 1e-9 else v  # divide it by its length


def hand_axes(world):  # finds the directions of the hand
    """(along, across) unit vectors in the page's 3D space: x right, y up, z toward the viewer."""
    w = np.asarray(world, dtype=float) * [1, -1, -1]  # flip y and z, because in MediaPipe y points down and z away from the camera
    along = _unit(w[MIDDLE_MCP] - w[WRIST])  # direction from the wrist to the middle knuckle
    across = w[PINKY_MCP] - w[INDEX_MCP]  # direction from the index to the little-finger knuckle
    return along, _unit(across - along * (across @ along))  # make "across" exactly square to "along"


def rotation(x, y, flip):  # makes a rotation from two directions
    """The rotation (9 numbers, row by row) that turns the model's x and y axes into x and y, with the model's front
    (+z) toward the viewer: if it would face away, the axis named `flip` is reversed."""
    z = np.cross(x, y)  # the third axis, square to both
    if z[2] < 0:  # the front would face away from the viewer
        x, y = (-x, y) if flip == "x" else (x, -y)  # reverse one axis
        z = -z  # so the front faces the viewer
    return np.column_stack([x, y, z]).flatten()  # the 3x3 rotation as 9 numbers


def poses(points, world, width, height, side="Right"):  # finds the place of the watch and the phone
    """side: the hand as MediaPipe names it, which tells the back of the hand from the palm.
    Where the watch and the phone go: {key: {"x", "y", "size", "R"}}, x/y the centre on the picture (0..1), size
    the side of the model's square as a share of the picture's width."""
    p = np.asarray(points, dtype=float) * [width, height]  # points in pixels, so lengths are right on a wide picture
    length = np.linalg.norm(p[MIDDLE_MCP] - p[WRIST])  # the hand length on the picture
    along, across = hand_axes(world)  # the hand's directions in 3D
    wrist = p[WRIST] + (p[WRIST] - p[MIDDLE_MCP]) * WATCH_BACK  # a little up the forearm from the wrist point
    palm = p[list(PALM)].mean(0)  # centre of the palm
    out = np.cross(along, across) * (-1 if side == "Right" else 1)  # out of the back of the hand (the picture is mirrored)
    worn = np.column_stack([along, np.cross(out, along), out]).flatten()  # the watch's face stays on the back of the wrist
    at = {"watch": (wrist, worn), "phone": (palm, rotation(across, along, "x"))}  # position and rotation of each model
    return {key: {"x": c[0] / width, "y": c[1] / height, "size": SIZE[key] * length / width, "R": r}  # back to 0..1 values
            for key, (c, r) in at.items()}  # do it for both products


LEFT_SIDE, RIGHT_SIDE, FOREHEAD, CHIN = 234, 454, 10, 152  # face points (left and right in the picture)
HEAD_SIZE, HEAD_UP = 2.46, 0.27  # side of the model's square, and how far its middle is above the ears, in face widths
HEAD_BACK = 0.2  # the ears are this far behind the side points of the face, in face widths


def head_pose(points, width, height):  # finds the place of the headphones
    """Where headphones go: {"headphones": {"x", "y", "size", "R"}}. points: the 478 face points (x, y, z from 0 to 1)."""
    p = np.array([points[i] for i in (LEFT_SIDE, RIGHT_SIDE, FOREHEAD, CHIN)], dtype=float) * [width, -height, -width]  # y up, z toward the viewer
    left, right, top, chin = p  # the four points of the face
    face = np.linalg.norm(right - left)  # the width of the face, also when it is turned
    x = _unit(right - left)  # from the left side to the right side
    up = top - chin  # from the chin to the forehead
    y = _unit(up - x * (up @ x))  # straight up, square to the side direction
    z = np.cross(x, y)  # out of the face
    at = (left + right) / 2 + y * HEAD_UP * face - z * HEAD_BACK * face  # the middle of the headphones
    # its place, its size and its rotation
    return {"headphones": {"x": at[0] / width, "y": -at[1] / height, "size": HEAD_SIZE * face / width, "R": np.column_stack([x, y, z]).flatten()}}


class Smoother:  # stops the product from shaking
    """Steadies the poses from one picture to the next; a rotation stays a clean rotation."""

    def __init__(self):  # starts without a pose
        self.last = None  # the poses of the previous picture

    def update(self, new):  # called for every picture
        """Blends the new poses with the last ones and returns them rounded (None when there is no hand)."""
        new = new and {key: dict(v) for key, v in new.items()}  # work on a copy so the caller's poses do not change
        if new is None or self.last is None:  # no hand, or the first picture: nothing to blend with
            self.last = new  # use it as it is
        else:
            for key, now in new.items():  # for the watch and the phone
                old = self.last[key]  # where it was in the last picture
                moved = np.hypot(now["x"] - old["x"], now["y"] - old["y"]) / max(old["size"], 1e-6)  # compared with its own size
                turned = np.linalg.norm(now["R"] - old["R"]) / 2  # how far it turned
                new_share = CALM + (QUICK - CALM) * min(1.0, 6 * moved)  # a fast hand follows the new place more
                new_turn = CALM + (QUICK - CALM) * min(1.0, 2 * turned)  # the same for the rotation
                for k in ("x", "y"):  # blend the position; the size changes slowly
                    now[k] = new_share * now[k] + (1 - new_share) * old[k]  # part new place, part old place
                now["size"] = 0.2 * now["size"] + 0.8 * old["size"]  # mostly the old size
                m = (new_turn * now["R"] + (1 - new_turn) * old["R"]).reshape(3, 3)  # blend the rotations
                u, _, vt = np.linalg.svd(m)  # the blend is not exactly a rotation; SVD finds the nearest one
                now["R"] = (u @ vt).flatten()  # the clean rotation
            self.last = new  # remember it for the next picture
        if new is None:  # there is no hand
            return None  # nothing to draw
        return {key: {"x": round(v["x"], 4), "y": round(v["y"], 4), "size": round(v["size"], 4),  # rounded, to keep the message small
                      "R": [round(float(a), 4) for a in v["R"]]} for key, v in new.items()}  # the rotation with 4 decimals


def _self_test():  # tests this file without a camera
    """Checks the poses on a made-up hand."""
    # A flat hand, fingers up, its back to the camera (MediaPipe axes: y down, z away from the camera).
    world = np.zeros((21, 3))
    # place the points of the hand
    world[[WRIST, INDEX_MCP, MIDDLE_MCP, 13, PINKY_MCP]] = [[0, 0.08, 0], [-0.025, 0, 0], [0, 0, 0], [0.02, 0.002, 0], [0.04, 0.006, 0]]
    points = 0.5 + world[:, :2] * [2.5, 2.5 * 4 / 3]  # the same hand on the picture
    got = poses(points, world, 640, 480)  # where the products go
    phone, watch = (np.array(got[k]["R"]).reshape(3, 3) for k in ("phone", "watch"))  # the two rotations
    for r in (phone, watch):  # check both
        assert np.allclose(r @ r.T, np.eye(3), atol=1e-6) and np.isclose(np.linalg.det(r), 1)  # a real rotation
        assert r[2, 2] > 0.99  # the front faces the viewer
    assert np.allclose(phone[:, 1], [0, 1, 0], atol=0.1)  # the phone stands up along the fingers
    assert np.allclose(watch[:, 0], [0, 1, 0], atol=0.1)  # the strap goes round the upright forearm
    assert got["watch"]["y"] > points[WRIST][1] > got["phone"]["y"]  # the watch below the wrist, the phone in the palm
    # The same hand turned to point right: the phone lies on its side.
    turn = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])
    # the phone's top points to the right
    assert np.allclose(np.array(poses(points, world @ turn.T, 640, 480)["phone"]["R"]).reshape(3, 3)[:, 1], [1, 0, 0], atol=0.1)
    # The other side of the hand: the phone still turns to the viewer, the watch's face goes behind the wrist.
    back = poses(points, world * [-1, 1, 1], 640, 480)
    # the phone faces the viewer and the watch faces away
    assert back["phone"]["R"][8] > 0.99 and back["watch"]["R"][8] < -0.99
    assert poses(points, world, 640, 480, "Left")["watch"]["R"][8] < -0.99  # the same picture of a left hand is its other side
    s = Smoother()  # a new smoother
    first = s.update(poses(points, world, 640, 480))  # the first pose
    moved = poses(points + [0.1, 0], world, 640, 480)  # the hand moved right
    second = s.update(moved)  # the second pose
    assert first["phone"]["x"] < second["phone"]["x"] < moved["phone"]["x"]  # the smoothed phone is halfway there
    assert s.update(None) is None and s.update(poses(points, world, 640, 480))["phone"]["x"] == first["phone"]["x"]  # after losing the hand it starts fresh
    face = {LEFT_SIDE: (0.4, 0.5, 0), RIGHT_SIDE: (0.6, 0.5, 0), FOREHEAD: (0.5, 0.35, 0), CHIN: (0.5, 0.7, 0)}  # straight ahead
    got = head_pose(face, 640, 480)["headphones"]  # where the headphones go
    # a straight head: no rotation, a little above the middle
    assert np.allclose(got["R"], np.eye(3).flatten(), atol=1e-6) and np.isclose(got["x"], 0.5) and got["y"] < 0.5
    # the head turned to one side
    turned = np.array(head_pose({**face, RIGHT_SIDE: (0.55, 0.5, 0.15)}, 640, 480)["headphones"]["R"]).reshape(3, 3)
    assert turned[2, 0] < -0.5 and np.isclose(np.linalg.det(turned), 1)  # its right side went away from the camera
    print("try-on self-test passed")  # all checks passed


if __name__ == "__main__":  # only when this file is run directly
    _self_test()  # run the test
