"""A cluster of another kind's units is not a video's frame data.

Inside a video frame's data nothing is checked, so a rebuild could take a
cluster of a dashcam's packets or a song's frames there, and could skip one
as if it were a candidate, which keeps an MKV/WebM join from counting as the
first one the file could go on in. A cluster that holds a run of MPEG-TS
packets or MP3 frames to its end is now known as such
(`reassemble_stream.ClusterKinds`), and a video treats it like one in use,
unless the video's own sound is MPEG audio (stored frame after frame like an
MP3's). A file's last cluster is judged only by the part the file uses: what
follows its end is older data, often another file's frames."""
import hashlib
import struct

import pytest

from recover_anything import reassemble_stream as RS
from recover_anything import reassemble_video as RV
from recover_anything.simcard.fat32 import Fat32Card
from recover_anything.simcard.files import _el, make_flac, make_heic, make_mkv, make_mp3, make_ogg, make_ts
from recover_anything.simcard.media import make_photo, make_video

CS = 4096


def _clusters(data, cs=CS):
    return [data[i:i + cs] for i in range(0, len(data) - cs, cs)]


@pytest.mark.parametrize("kind, data", [
    (RS.TS_RUN, make_ts(1)), (RS.TS_RUN, make_ts(2, m2ts=True)), (RS.MP3_RUN, make_mp3(1)),
    (RS.MP3_RUN, make_mp3(2, kbps=320))])
def test_runs_of_packets_and_frames_are_known(kind, data):
    for cs in (CS, 32768):
        assert {RS.ClusterKinds.judge(c) for c in _clusters(data, cs)[2:]} == {kind}


def test_a_run_starts_at_its_first_unit():
    ts = make_ts(1)
    v, at = RS.ClusterKinds.judge_at(ts[100:100 + CS])  # (a packet starts 88 bytes in)
    assert (v, at) == (RS.TS_RUN, 88)
    mp3 = make_mp3(1)
    head = bytes(range(256)) * 2  # a file's last bytes, then an old song's frames
    k = mp3.index(b"\xff\xfb", 20000)
    v, at = RS.ClusterKinds.judge_at(head + mp3[k:k + CS - len(head)])
    assert (v, at) == (RS.MP3_RUN, len(head))


def test_other_files_are_not_taken_for_runs():
    runs = {RS.TS_RUN, RS.MP3_RUN}
    for data in (make_video(1), make_mkv(1), make_mkv(2, webm=True), make_heic(1), make_flac(1), make_ogg(1),
                 make_photo(1)):
        for cs in (CS, 32768):
            assert not {RS.ClusterKinds.judge(c) for c in _clusters(data, cs)} & runs


def _mkv_head(*codecs):
    tracks = b"".join(_el(0xAE, _el(0xD7, bytes([i + 1])) + _el(0x86, c)) for i, c in enumerate(codecs))
    return _el(0x1A45DFA3, _el(0x4282, b"webm")) + _el(0x18538067, _el(0x1654AE6B, tracks) + bytes(64))


def _moov(*entries):
    traks = b""
    for entry in entries:
        stsd = struct.pack(">II", 0, 1) + struct.pack(">I", 8 + len(entry)) + entry
        stbl = _box(b"stbl", _box(b"stsd", stsd))
        traks += _box(b"trak", _box(b"mdia", _box(b"minf", stbl)))
    return _box(b"moov", traks)


def _box(t, body):
    return struct.pack(">I", 8 + len(body)) + t + body


def _mp4a(object_type):
    dcd = bytes([4, 0x80, 0x80, 0x80, 13, object_type, 0x15]) + bytes(11)
    es = bytes([3, 0x80, 0x80, 0x80, 3 + len(dcd), 0, 1, 0]) + dcd
    return b"mp4a" + bytes(28) + _box(b"esds", bytes(4) + es)


def test_a_video_with_mpeg_sound_keeps_its_mp3_frames():
    def alien(head):
        return RS._Mkv(lambda o, n: head[o:o + n]).alien
    assert alien(_mkv_head(b"V_VP9", b"A_OPUS")) == ("ts", "mp3")
    assert alien(_mkv_head(b"V_VP9", b"A_MPEG/L3")) == ("ts",)
    assert alien(_mkv_head(b"V_MPEG4/ISO/AVC", b"A_MS/ACM")) == ("ts",)
    assert alien(_mkv_head(b"V_VP9", b"")) == ("ts",)
    avc = b"avc1" + bytes(78)
    assert RV._no_mpeg_audio(_moov(avc, _mp4a(0x40)), 0)          # AAC
    assert not RV._no_mpeg_audio(_moov(avc, _mp4a(0x6B)), 0)      # MPEG-1 audio (MP3)
    assert not RV._no_mpeg_audio(_moov(avc, _mp4a(0x69)), 0)      # MPEG-2 audio
    assert not RV._no_mpeg_audio(_moov(avc, b".mp3" + bytes(28)), 0)
    assert not RV._no_mpeg_audio(_moov(avc, b"zzzz" + bytes(28)), 0)  # (unknown: may be)
    assert RV._no_mpeg_audio(_moov(avc, b"sowt" + bytes(28)), 0)


def _card(path, video, tail=10):
    """The video, deleted, in two pieces around a file still on the card; its
    second piece was written over a deleted song, so its last cluster holds
    the song's frames after the video's end."""
    with Fat32Card(path, size=300 * 1024**2, cluster_size=CS) as card:
        def put(data):  # written and then deleted: no folder entry left
            cl = card._alloc((len(data) + CS - 1) // CS)
            for i, c in enumerate(cl):
                card._pwrite(card.cluster_offset(c), data[i * CS:(i + 1) * CS])
            return cl

        def free(cl):
            for c in cl:
                card.fat[c] = 0
            card._flush_fat(cl)

        cut = (len(video) // CS - tail) * CS
        first = put(video[:cut])
        card.write_file("newer.bin", bytes(range(256)) * 16)
        mp3 = make_mp3(3, seconds=30)
        song = put(mp3)
        free(song)
        second = put(video[cut:])
        free(first + second)
    i, used = song.index(second[-1]), len(video) % CS
    return video[-used:] + mp3[i * CS + used:(i + 1) * CS], used  # (the last cluster, as it is on the card)


@pytest.mark.parametrize("kind", ["webm", "mp4"])
def test_a_last_cluster_with_old_frames_after_the_end_is_kept(tmp_path, kind):
    from recover_anything.pipeline import scan
    # (1,245 and 999 bytes in the last cluster: an old song's frames follow)
    video = make_mkv(1, webm=True) if kind == "webm" else make_video(1, moov_first=True)
    img = str(tmp_path / "c.img")
    last, used = _card(img, video)
    v, at = RS.ClusterKinds.judge_at(last)
    assert v == RS.MP3_RUN and at >= used  # (judged as a whole, it is a song's)
    res = scan(img, workers=1)
    saved = {hashlib.sha256(r.read(res._src)).hexdigest(): r for r in res.found if r.extents}
    assert saved[hashlib.sha256(video).hexdigest()].meta.get("reassembled_from") == 2


def _mkv_checks(v):
    w = RS._Mkv(lambda o, n: v[o:o + n])
    w.grain, w.audit = CS, []
    w.advance(len(v))
    return w.audit


@pytest.mark.parametrize("between", ["mp3", "ts"])
def test_a_video_split_around_a_song_is_proven(tmp_path, between):
    """Regression: a WebM split around clusters of a deleted song (or dashcam
    clip) that nothing recovered was only "check that it plays": the join
    skipped free clusters, so it couldn't count as the first place the video
    could go on (frames of another video pass the same checks)."""
    from recover_anything.pipeline import scan
    video = make_mkv(1, webm=True)
    held = {c // CS for c in _mkv_checks(video)}
    k = next(k for k in range(len(video) // CS // 2, len(video) // CS) if k - 1 in held and k in held)
    other = make_mp3(3, seconds=40) if between == "mp3" else make_ts(3)
    other = other[len(other) // 2:][:40 * CS]  # (the middle of one whose start was written over: not recovered)
    img = str(tmp_path / "c.img")
    with Fat32Card(img, size=300 * 1024**2, cluster_size=CS) as card:
        def put(data):
            cl = card._alloc((len(data) + CS - 1) // CS)
            for i, c in enumerate(cl):
                card._pwrite(card.cluster_offset(c), data[i * CS:(i + 1) * CS])
            return cl
        first, gap, second = put(video[:k * CS]), put(other), put(video[k * CS:])
        assert first[-1] + 1 == gap[0] and gap[-1] + 1 == second[0]
        for c in first + gap + second:
            card.fat[c] = 0
        card._flush_fat(first + gap + second)
    res = scan(img, workers=1)
    saved = {hashlib.sha256(r.read(res._src)).hexdigest(): r for r in res.found if r.extents}
    r = saved[hashlib.sha256(video).hexdigest()]
    assert r.meta.get("reassembled_from") == 2 and r.status == "ok"
