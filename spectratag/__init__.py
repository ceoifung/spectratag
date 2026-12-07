"""SpectraTag: keyed fiducial markers for robotics competitions.

The square frame and the homography are the ArUco idea. The codeword is
the QR idea: Reed–Solomon symbols plus a CRC. A secret seed then decides
where those symbols sit and what the color ticks must say. A stock
ArUco or QR library can see the square and still cannot recover the
task number.
"""

from spectratag.detect import Detection, decode_image
from spectratag.layout import PAYLOAD_MAX, PAYLOAD_MIN
from spectratag.render import generate_marker

__all__ = [
    "PAYLOAD_MAX",
    "PAYLOAD_MIN",
    "Detection",
    "decode_image",
    "generate_marker",
]

__version__ = "1.1.0"
