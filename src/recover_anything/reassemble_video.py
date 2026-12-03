"""Put fragmented MP4/MOV videos back together.

A video file carries its own map: the 'moov' index lists the exact byte offset
and size of every frame. Each frame of H.264/HEVC video starts with a 4-byte
length followed by a header byte with strict rules, so every listed frame start
is a checkpoint: random data passes it about once in several thousand tries.

  1. Walk the boxes at the start of the file to find the media data ('mdat')
     and therefore where the index ('moov') must begin.
  2. If the index sits at the end (what cameras and phones write), search the
     free clusters for a 'moov' box at exactly that offset within a cluster.
  3. Lay the frames out cluster by cluster, skipping clusters that belong to
     other verified files. Whenever a checkpoint fails, try the free clusters
     that could start the next piece and keep the one that satisfies this
     checkpoint and the next few.
  4. Only a file whose every frame start checks out is marked recovered.
"""
from __future__ import annotations

import struct

from .formats import others

MAX_MOOV = 64 << 20
CANDIDATES = 4000
LOOKAHEAD = 3


def _nal_ok(h: bytes, size: int, hevc: bool) -> bool:
    if len(h) < 5:
        return False
    ln = struct.unpack(">I", h[:4])[0]
    hdr = h[4]
    if ln == 0 or ln + 4 > size or hdr & 0x80:
        return False
    if hevc:
        return ((hdr >> 1) & 0x3F) <= 40
    return (hdr & 0x1F) not in (0, 24, 25, 26, 27, 28, 29, 30, 31)


def _samples(moov: bytes, base: int):
    """[(file offset, size, hevc)] for every H.264/HEVC sample in a moov box,
    or None if the index is damaged or implausibly large."""
    read = lambda o, n: moov[max(0, o - base):max(0, o - base + n)]  # noqa: E731
    out = []
    end = base + len(moov)
    for typ, b, e in others._boxes(read, base + 8, end):
        if typ != b"trak":
            continue
        stbl = others._find(read, b, e, [b"mdia", b"minf", b"stbl"])
        if not stbl:
            continue
        if others.track_codec(read, stbl) not in others.NAL_CODECS:
            continue  # audio and other tracks have no checkpoints
        try:
            tables = others.sample_tables(read, stbl)
        except others.TooManySamples:
            return None
        if tables is None:
            return None
        codec, offsets, sizes, stsc = tables
        if not offsets or not sizes:
            continue
        if len(out) + len(sizes) > others.MAX_SAMPLES:
            return None
        hevc = codec in (b"hvc1", b"hev1")
        # A frame smaller than a length prefix plus a header byte can't be
        # checked, so it is no use as a checkpoint.
        out.extend((pos, sz, hevc) for pos, sz in others.iter_samples(offsets, sizes, stsc) if sz >= 5)
    out.sort()
    return out


# Tracks whose data is never MPEG audio (MP3, MP2), which is stored frame
# after frame like an MP3 file's: video, PCM, ALAC, Opus, AC-3, AMR, time code.
NOT_MPEG_AUDIO = others.NAL_CODECS + others.MJPEG_CODECS + (
    b"mp4v", b"av01", b"vp08", b"vp09", b"apch", b"apcn", b"apcs", b"apco", b"ap4h", b"ap4x", b"dvh1", b"dvhe",
    b"sowt", b"twos", b"lpcm", b"ipcm", b"in24", b"in32", b"fl32", b"fl64", b"raw ", b"ulaw", b"alaw", b"alac",
    b"Opus", b"fLaC", b"ac-3", b"ec-3", b"samr", b"sawb", b"tmcd", b"mebx", b"text", b"tx3g", b"c608")
AAC = (0x40, 0x66, 0x67, 0x68)  # an 'mp4a' track's object types that are AAC, not MPEG-1/2 audio (0x69, 0x6B)


def _no_mpeg_audio(moov: bytes, base: int) -> bool:
    """Does the index show that no track can hold MPEG audio? Only then are
    clusters of MP3 frames known not to be this video's (unknown: they may be)."""
    read = lambda o, n: moov[max(0, o - base):max(0, o - base + n)]  # noqa: E731
    traks = 0
    for typ, b, e in others._boxes(read, base + 8, base + len(moov)):
        if typ != b"trak":
            continue
        traks += 1
        stbl = others._find(read, b, e, [b"mdia", b"minf", b"stbl"])
        stsd = stbl and next(((b2, e2) for t2, b2, e2 in others._boxes(read, *stbl) if t2 == b"stsd"), None)
        if not stsd:
            return False
        body = read(stsd[0], min(stsd[1] - stsd[0], 4096))
        codec = body[12:16]
        if codec == b"mp4a":
            if _object_type(body) not in AAC:
                return False
        elif codec not in NOT_MPEG_AUDIO:
            return False
    return traks > 0


def _object_type(stsd: bytes):
    """The object type in an 'mp4a' entry's esds (0x40: AAC), or None."""
    i = stsd.find(b"esds")
    if i < 0:
        return None
    p = i + 8  # (past the version and flags)

    def descriptor(p, tag):
        if stsd[p:p + 1] != bytes([tag]):
            return None
        p += 1
        for _ in range(4):  # (its length: up to 4 bytes, 7 bits each)
            if p >= len(stsd):
                return None
            p += 1
            if not stsd[p - 1] & 0x80:
                return p
        return None
    p = descriptor(p, 3)  # ES_Descriptor
    if p is None or p + 3 > len(stsd):
        return None
    flags = stsd[p + 2]
    p += 3
    if flags & 0x80:
        p += 2  # (the stream it depends on)
    if flags & 0x40:
        p += 1 + (stsd[p] if p < len(stsd) else 0)  # (a URL)
    if flags & 0x20:
        p += 2  # (an OCR stream)
    p = descriptor(p, 4)  # DecoderConfigDescriptor
    return stsd[p] if p is not None and p < len(stsd) else None


class _Video:
    def __init__(self, src, geom, blocked: bytearray, start: int, kinds=None):
        from .reassemble_stream import ClusterKinds
        self.src, self.g, self.blocked, self.start = src, geom, blocked, start
        self.cs = geom.cluster_size
        self.last = geom.last_cluster
        from .reassemble import _or
        self.kinds = kinds or ClusterKinds(src, geom)
        self._set_alien(("ts",))  # (MP3 frames too, once the index shows no MPEG audio: _no_mpeg_audio)
        self._plaus: dict = {}  # (a last cluster, judged by the part the file uses)
        self.file_len = 0  # set once the index says how long the file is
        self.ambiguous = False
        self.heif = False

    def _set_alien(self, alien):
        """Runs of another kind's units can't be this video's data
        (ClusterKinds): inside a frame nothing is checked, so they would pass
        there. A run that starts past a cluster's first byte may follow a
        file's end, so where the length isn't known yet (`free0`), only a run
        from the first byte counts."""
        from .reassemble import _or
        self.alien = alien
        # (the clusters in use don't change during one rebuild)
        self.free = _or(self.blocked, self.kinds.unusable(False, alien))
        self.free0 = _or(self.blocked, self.kinds.unusable(False, alien, whole=False))

    def next_free(self, c, skip, index=None, used=None):
        """The next unclaimed cluster after c that could hold this video's
        bytes at file cluster `index` (only the part the file uses there is
        judged: a last cluster is mostly leftover data from older files)."""
        if used is None and index is not None and self.file_len:
            used = self.file_len - index * self.cs
        if used is None or used >= self.cs:
            m = self.free if used is not None else self.free0
            while True:  # (a whole cluster: the map already leaves out what can't be a video's)
                n = m.find(0, c + 1, self.last + 1)
                if n < 0 or n not in skip:
                    return None if n < 0 else n
                c = n
        while True:
            n = self.blocked.find(0, c + 1, self.last + 1)
            if n < 0:
                return None
            if n not in skip and self.plausible(n, used):
                return n
            c = n

    def plausible(self, c, used=None) -> bool:
        """Could this cluster be part of a video? Empty clusters can't, and
        neither can JPEG image data (every 0xFF in it is followed by 0x00 or a
        restart marker), which is what most leftover data on a camera card is."""
        used = self.cs if used is None or used >= self.cs else max(0, used)
        if used == self.cs:
            from .reassemble_stream import OTHER, RUNS
            k = self.kinds(c)
            return k == OTHER or (k in RUNS.values() and self.kinds.run_start(c, self.alien) is None)
        at = self.kinds.run_start(c, self.alien)
        if at is not None and at < used:
            return False  # the part the file uses holds another kind's units
        key = (c, used)
        v = self._plaus.get(key)
        if v is None:
            data = self.src.read(self.g.offset(c), used)
            if data.count(0) == len(data):
                v = used < self.cs  # a file's last few bytes may well be zeros
            elif used < 1024:
                v = True  # too little to judge
            else:
                ffs = data.count(b"\xff")
                ok_pairs = data.count(b"\xff\x00") + sum(data.count(bytes([0xFF, m])) for m in range(0xD0, 0xD8))
                v = not (ffs >= 6 and ok_pairs >= ffs - 1)
            self._plaus[key] = v
        return v

    def extend(self, path, upto, skip):
        while len(path) <= upto:
            c = self.next_free(path[-1], skip | set(path), index=len(path))
            if c is None:
                return False
            path.append(c)
        return True

    def vread(self, path, off, n):
        cs, out = self.cs, []
        while n > 0:
            i = off // cs
            if i >= len(path):
                break
            o = off % cs
            take = min(n, cs - o)
            out.append(self.src.read(self.g.offset(path[i]) + o, take))
            off += take
            n -= take
        return b"".join(out)

    def run(self, expected_size=None):
        cs = self.cs
        path = [self.start]
        off, mdat, moov_box, meta_box = 0, None, None, None
        for _ in range(64):
            if not self.extend(path, (off + 16) // cs, set()):
                return None
            h = self.vread(path, off, 16)
            if len(h) < 8 or h[4:8] not in others.TOP_LEVEL:
                break
            size = struct.unpack(">I", h[:4])[0]
            if size == 1:
                size = struct.unpack(">Q", h[8:16])[0]
            if size < 8:
                return None
            if h[4:8] == b"moov":
                moov_box = (off, size)
            if h[4:8] == b"meta":
                meta_box = (off, size)
            if h[4:8] == b"mdat":
                mdat = (off, size)
                break
            off += size
        if mdat is None:
            return None
        v_end = mdat[0] + mdat[1]
        fixed: dict[int, int] = {}
        if meta_box and not moov_box:
            # A HEIF picture (HEIC): its item table, at the start, says where every
            # tile is. Each tile is an HEVC unit with its length: a checkpoint.
            if meta_box[1] > MAX_MOOV or not self.extend(path, (meta_box[0] + meta_box[1]) // cs, set()):
                return None
            items = others.heif_items(lambda o, k: self.vread(path, o, k), meta_box[0] + meta_box[1])
            if not items:
                return None
            samples = sorted((o, n, True) for t, ext in items.values() if t in (b"hvc1", b"hev1") for o, n in ext)
            moov_box, tail_start, self.file_len = meta_box, v_end, v_end
            self.heif = True
            self._set_alien(("ts", "mp3"))  # (a picture has no sound)
        elif moov_box:
            if moov_box[1] > MAX_MOOV or not self.extend(path, (moov_box[0] + moov_box[1]) // cs, set()):
                return None
            moov = self.vread(path, *moov_box)
            samples = _samples(moov, moov_box[0])
            if _no_mpeg_audio(moov, moov_box[0]):
                self._set_alien(("ts", "mp3"))
            tail_start = v_end
            self.file_len = v_end
        else:
            found = self._find_moov(path, v_end)
            if not found:
                return None
            moov_path, moov, samples = found
            if _no_mpeg_audio(moov, v_end):
                self._set_alien(("ts", "mp3"))
            pv = v_end // cs
            for k, c in enumerate(moov_path):
                fixed[pv + k] = c
            moov_box = (v_end, len(moov))
            tail_start = v_end + len(moov)
            self.file_len = tail_start
        if not samples:
            return None
        checks = [s for s in samples if s[0] < v_end]
        path = self._lay_out(path, checks, fixed)
        if path is None:
            return None
        total = tail_start
        full = self._materialize(path, fixed, (total - 1) // cs)
        if full is None:
            return None
        # trailing boxes after the index ('free', 'udta', ...), if any
        for _ in range(8):
            self.file_len = 0  # whatever follows is judged as a whole cluster
            probe = self._materialize(full, fixed, (total + 7) // cs)
            if probe is None:
                break
            h = self.vread(probe, total, 8)
            if len(h) < 8 or h[4:8] not in others.TOP_LEVEL or h[4:8] in (b"mdat", b"ftyp"):
                break
            size = struct.unpack(">I", h[:4])[0]
            if size < 8 or size > MAX_MOOV:
                break
            self.file_len = total + size
            nxt = self._materialize(probe, fixed, (total + size - 1) // cs)
            if nxt is None:
                break
            total += size
            full = nxt
        n = (total + cs - 1) // cs
        full = full[:n]
        conf = self._confirmed(len(full), checks, fixed, v_end)
        if any(b != a + 1 and not (i - 1 in conf and i in conf)
               for i, (a, b) in enumerate(zip(full, full[1:]), 1)):
            # A cluster that holds no frame start is placed only by its count:
            # whatever free cluster comes next fits there. Next to a jump, that
            # can be another deleted file's, standing in for one of this video's
            # that a newer file took (the jump skips that file). So a jump only
            # counts where a frame start is checked on both sides of it.
            self.ambiguous = True
        if self.ambiguous:
            full = self._fewest_jumps(full, checks, fixed, v_end)
        rd = lambda o, k: self.vread(full, o, k)  # noqa: E731
        st, why, _ = others.validate_heif(rd, total) if self.heif else others.validate_isobmff(rd, total)
        if st != "ok":
            return None
        return full, total, self.ambiguous

    def _fewest_jumps(self, full, checks, fixed, v_end):
        """Clusters that hold no frame start can't be checked, so any free
        cluster fits there. A file is stored as runs of consecutive clusters,
        so fill each unchecked stretch the way that needs the fewest jumps:
        as it is, or part running on from the checked cluster before it and
        the rest running up to the checked cluster after it. The file stays
        'check that it plays'; this only makes it far more likely to play."""
        conf = self._confirmed(len(full), checks, fixed, v_end)
        out = list(full)
        used = set(out)

        def free(c, mine):
            return (0 < c < len(self.blocked) and not self.blocked[c] and (c not in used or c in mine)
                    and self.plausible(c))

        def jumps(seq):
            return sum(1 for x, y in zip(seq, seq[1:]) if y != x + 1)

        i = 1
        while i < len(out):
            if i in conf:
                i += 1
                continue
            a = i
            while i < len(out) and i not in conf:
                i += 1
            k = i - a
            mine = set(out[a:i])
            # the first t clusters run on from the left, the rest run up to the right
            options = [out[a:i]]
            for t in range(k + 1):
                left = list(range(out[a - 1] + 1, out[a - 1] + 1 + t))
                if t < k and i >= len(out):
                    continue
                right = list(range(out[i] - (k - t), out[i])) if t < k else []
                if len(set(left + right)) == k:
                    options.append(left + right)
            ctx_after = out[i:i + 1]
            best = min((opt for opt in options if all(free(c, mine) for c in opt)),
                       key=lambda opt: jumps(out[a - 1:a] + opt + ctx_after))
            if best != out[a:i]:
                used -= mine
                used |= set(best)
                out[a:i] = best
        return out

    def _confirmed(self, n, checks, fixed, v_end) -> set:
        """The file's clusters that something checks: its start, the index,
        and every one holding a frame start."""
        cs = self.cs
        conf = {0} | set(fixed) | set(range(v_end // cs, n))
        for o, _sz, _h in checks:
            conf.update(range(o // cs, (o + 4) // cs + 1))
        return conf

    def _materialize(self, path, fixed, upto):
        full = list(path)
        while len(full) <= upto:
            i = len(full)
            if i in fixed:
                full.append(fixed[i])
                continue
            c = self.next_free(full[-1], set(full) | set(fixed.values()), index=i)
            if c is None:
                return None
            full.append(c)
        return full

    def _find_moov(self, path, v_end):
        cs = self.cs
        inoff = v_end % cs
        tried = set()
        cands = []
        probe = list(path)
        if self.extend(probe, v_end // cs, set()):
            cands.append(probe[v_end // cs])
        c, n = self.start, 0
        while n < 200000:
            c = self.next_free(c, set())
            if c is None:
                break
            n += 1
            h = self.src.read(self.g.offset(c) + inoff, 8)
            if h[4:8] == b"moov":
                cands.append(c)
        for c in cands:
            if c in tried:
                continue
            tried.add(c)
            h = self.src.read(self.g.offset(c) + inoff, 8)
            if h[4:8] != b"moov":
                continue
            size = struct.unpack(">I", h[:4])[0]
            if not 8 < size <= MAX_MOOV:
                continue
            mp = [c]
            need = (inoff + size - 1) // cs
            ok = True
            while len(mp) <= need:
                nxt = self.next_free(mp[-1], set(mp) | {self.start}, used=inoff + size - len(mp) * cs)
                if nxt is None:
                    ok = False
                    break
                mp.append(nxt)
            if not ok:
                continue
            data = b"".join(self.src.read(self.g.offset(x), cs) for x in mp)[inoff:inoff + size]
            samples = _samples(data, v_end)
            if samples and all(o + s <= v_end for o, s, _ in samples) and samples[0][0] < cs * 4 + v_end:
                return mp, data, samples
        return None

    def _check(self, path, fixed, sample):
        o, size, hevc = sample
        cs = self.cs
        need = (o + 5) // cs
        full = path
        if len(path) <= need:
            full = list(path)
            while len(full) <= need:
                i = len(full)
                if i in fixed:
                    full.append(fixed[i])
                else:
                    c = self.next_free(full[-1], set(full) | set(fixed.values()), index=i)
                    if c is None:
                        return False
                    full.append(c)
        return _nal_ok(self.vread(full, o, 5), size, hevc)

    def _lay_out(self, path, checks, fixed):
        cs = self.cs
        fixed_set = set(fixed.values())
        last_ok = 0
        i = 0
        repairs: dict[int, int] = {}
        budget = 20 * len(checks) + 100
        while i < len(checks):
            budget -= 1
            if budget < 0:
                return None  # not converging: give up rather than spin
            o = checks[i][0]
            pos = o // cs
            if pos in fixed:
                path = self._materialize(path, fixed, pos)
                if path is None:
                    return None
                path = path[:min(len(path), min(fixed))]
            if self._check(path, fixed, checks[i]):
                last_ok = max(last_ok, pos)
                i += 1
                continue
            repairs[i] = repairs.get(i, 0) + 1
            if repairs[i] > 3:
                return None  # the same checkpoint keeps failing: the evidence isn't there
            fixed_path = self._repair(path, fixed, fixed_set, checks, i, last_ok)
            if fixed_path is None:
                return None
            if fixed_path == path:
                return None
            path = fixed_path
        return path

    def _repair(self, path, fixed, fixed_set, checks, i, last_ok):
        """The checkpoint checks[i] failed: the next piece starts somewhere in
        positions (last_ok, pos]. Search break positions latest-first and
        earliest-first; if the two explanations disagree, the clusters between
        checkpoints can't be confirmed and the video is flagged."""
        cs = self.cs
        pos = (checks[i][0] + 4) // cs
        lo = max(1, last_ok + 1) if last_ok else 1
        late = self._search(path, fixed, fixed_set, checks, i, range(pos, lo - 1, -1))
        early = self._search(path, fixed, fixed_set, checks, i, range(lo, pos + 1))
        if late is None:
            return early
        if early is not None:
            a = self._materialize(late, fixed, pos)
            b = self._materialize(early, fixed, pos)
            if a is None or b is None or a[:pos + 1] != b[:pos + 1]:
                self.ambiguous = True
        return late

    def _search(self, path, fixed, fixed_set, checks, i, order):
        cs = self.cs
        for j in order:
            if j in fixed or j == 0:
                continue
            base = path[:j]
            if len(base) < j:
                base = list(path)
                if not self.extend(base, j - 1, fixed_set):
                    continue
                base = base[:j]
            skip = set(base) | fixed_set
            c, tried = base[-1], 0
            while tried < CANDIDATES:
                c = self.next_free(c, skip, index=j)
                if c is None:
                    break
                tried += 1
                trial = base + [c]
                good = True
                for k in range(i, min(len(checks), i + 1 + LOOKAHEAD)):
                    if checks[k][0] // cs in fixed and checks[k][0] // cs > j:
                        break
                    if not self._check(trial, fixed, checks[k]):
                        good = False
                        break
                if good:
                    return trial
        return None


def reassemble_videos(src, geom, blocked: bytearray, records, own, progress=None, soft=None, kinds=None) -> int:
    """Rebuild each video, first trying the clusters of files saved but not
    proven only after every unclaimed one (`soft`), then without that
    preference if the first try can't finish. Returns how many are now ok."""
    from .reassemble import _or, own_clusters
    from .reassemble_stream import ClusterKinds
    kinds = kinds or ClusterKinds(src, geom)
    done = 0
    for r in records:
        start = geom.cluster_at(r.start)
        blocked[start] = 0
        out = None
        with own_clusters(geom, soft, r):
            maps = [_or(blocked, soft), blocked] if soft is not None else [blocked]
            for m in maps:
                m[start] = 0
                try:
                    got = _Video(src, geom, m, start, kinds).run(r.expected_size)
                except Exception:
                    got = None
                if got and not got[2]:
                    out = got
                    break
                out = out or got  # an ambiguous rebuild: keep the first, try for a certain one
        blocked[start] = 1
        if not out:
            continue
        clusters, length, ambiguous = out
        from .reassemble import _Assembler, _extents
        r.extents = _extents(geom, clusters, length)
        if ambiguous:
            r.status = "unverified"
            r.note = "rebuilt, but some pieces could not be confirmed; check that it %s" % (
                "opens" if r.ext in (".heic", ".heif") else "plays")
            r.meta["unsure_layout"] = True  # not evidence of where other files are
        else:
            r.status = "ok"
            r.note = "every picture tile checked" if r.ext in (".heic", ".heif") else "every frame position checked"
            r.meta.pop("unsure_layout", None)
        pieces = _Assembler._pieces(clusters)
        if pieces > 1:
            r.meta["reassembled_from"] = pieces
            if r.origin == "carved":
                r.origin = "reassembled"
        if r.status == "ok":
            own(r)
            done += 1
    return done
