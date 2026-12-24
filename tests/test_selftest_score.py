"""The stress test's "marked recovered but wrong" count.

A photo deleted in an earlier round of shooting can survive whole when no later
file reused its clusters. Recovering it is right, so it must not count as wrong.
Found when the simulated cards switched to real photos: on stress card seed 6,
IMG_0059.JPG (deleted in round 2) came back byte for byte and was miscounted.
"""
from types import SimpleNamespace

from recover_anything.selftest import unexpected


def test_photo_deleted_earlier_and_recovered_whole_is_not_wrong():
    sc = SimpleNamespace(truth={"a": "IMG_0001.JPG"}, earlier={"b"})
    got = {
        "a": "Photos/2026-07/IMG_0001.JPG",        # promised back, came back
        "b": "Photos/2026-08/Photo 1.jpg",         # deleted earlier, survived whole: right
        "c": "Photos/2026-08/Photo 2.jpg",         # matches nothing ever shot: wrong
        "d": "Partly recovered/Photo 3.jpg",       # labeled as unproven: never counted
        "e": "Other files/thing.bin",
    }
    assert unexpected(got, sc) == ["Photos/2026-08/Photo 2.jpg"]


def test_without_earlier_files_everything_outside_truth_counts():
    sc = SimpleNamespace(truth={"a": "IMG_0001.JPG"}, earlier=set())
    got = {"a": "Photos/IMG_0001.JPG", "b": "Photos/Photo 1.jpg"}
    assert unexpected(got, sc) == ["Photos/Photo 1.jpg"]
