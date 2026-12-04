# Handoff: Recover Anything

Status on 3 December 2026. It began as the handoff from the cloud build session. The project rules and the code map are in `CLAUDE.md`, so they aren't repeated here.

## Where things stand

- **Repo:** github.com/RuikunWang506/recover-anything, branch `main`, public since 9 November 2026. Changes reach `main` through pull requests, which need all five CI jobs to pass.
- **Size:** about 16,900 lines of Python in `src/` and 298 tests.
- **CI:** green on all five jobs: the tests on Ubuntu with Python 3.9 and on Ubuntu, macOS and Windows with 3.13, plus a job that builds the package and runs the installed wheel. On the latest Ubuntu, a step also checks the NTFS reader on a real NTFS volume (`tests/test_ntfs_real.py`).
- **Self-test:** every file recovered byte for byte on all 7 simulated cards: FAT32 and exFAT; deleted, formatted, formatted then reused, and heavily fragmented.
- **Stress test:** 9 randomized cards with fixed seeds. It recovered 432 of 432 files byte for byte, including 104 of 104 fragmented photos and 32 of 32 videos (12 of them fragmented). No file was marked recovered unless it was exact.
- **Released:** 0.1.0 (12 November 2026), 0.2.0 and 0.2.1 (18 November 2026), 0.2.2 (19 November 2026), 0.2.3 (23 November 2026) and 0.2.4 (30 November 2026) on PyPI, each with a release page on GitHub. `pipx install recover-anything` gets the latest.
- **Not done yet:**
  - It has never been run on a physical card.

## Pick it up on your computer

```bash
git clone https://github.com/RuikunWang506/recover-anything
cd recover-anything
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
python -m pytest -q -rs
recover-anything selftest --quick
claude
```

On a Mac, the test suite briefly attaches two small disk images (they show up under `/Volumes` and are detached again). On Windows, the disk-image test needs an Administrator terminal and skips otherwise.

A good first message for Claude Code:

> Read CLAUDE.md and docs/HANDOFF.md. Run the tests and the quick self-test, and tell me the results before changing anything. Then let's work on next step 1 from the handoff.

## What the safety reviews found (all fixed, all covered by tests)

Two independent reviews tried to break the tool on purpose. Don't reintroduce any of these.

| Problem | Fix | Test |
|---|---|---|
| Saving onto the card through an overlay, FUSE folder, encrypted folder or loop-mounted disk image | The guard follows every storage layer and refuses what it can't resolve | `test_safety.py::test_guard_follows_overlays_and_images_stored_on_the_card`, `test_guard_classifies_stacked_and_network_filesystems` |
| A source image file that is also mounted read-write | Refused when the output sits on a mount backed by that file | `test_guard_protects_an_image_that_is_mounted` |
| Windows: `\\.\E:\`, `\\?\Volume{…}\`, `\\localhost\E$\`, junctions and symlinks to the card | The final path is resolved first; prefixes and shares the PC serves itself are mapped back to their drive; `.vhd` outputs are refused | `test_guard_platforms.py` (stubbed), `test_guard_real.py` (real `.vhd` in CI) |
| macOS: FUSE and FSKit mounts of the card, and disk images stored on it | The volume comes from statfs, and disk images are followed to their file; it refuses if diskutil doesn't answer | `test_guard_platforms.py`, `test_guard_real.py` (real FAT32 `.dmg` in CI) |
| Two lightly used cards of the same size got the same fingerprint, so card B could reuse card A's image and return A's photos | The fingerprint includes the partition table, each volume's boot area, its allocation tables and its file listing | `test_lightly_used_cards_of_the_same_size_get_different_fingerprints` |
| A damaged or fragmented RAW "contained" the intact photos after it, and they vanished | A file can only claim bytes it verified, or offsets its own structure points to | `test_embedded.py` |
| Under sudo, the whole output folder was re-owned, following symlinks | Only paths the run created, with `follow_symlinks=False` | `test_ownership_is_handed_back_only_for_what_the_tool_created` |
| A 0.8 MB ZIP took 1.5 GB of memory; a 20-byte video index could ask for millions of frames | Inflate in 1 MB steps; compact sample tables; linear-time sample walk | `test_zip_check.py`, `test_formats.py` |
| 42 seconds of uncompressed audio disabled rebuilding the whole video | The frame cap applies only to the H.264/HEVC tracks that are checked | `test_fragmented_video_with_long_pcm_audio_is_rebuilt` |
| Intertwined fragmented photos, and a video whose index ends in a cluster of old photo data | First-piece claims with alternating passes; judge only the bytes a file uses in its last cluster | `test_stress_cards.py` (stress seeds 10 and 11) |

The first review's fixes (the fail-closed guard, crash-proof parsers and honest labels) are in commit `e662cc6`. In the second review, the parsers survived 320,000 random format mutations and 5,000 randomized card scans without a crash or a hang.

## Added on 5 November 2026 (local session, not yet committed)

- **New file types:** MP3/MP2, FLAC, Ogg (Opus, Vorbis), MPEG-TS and AVCHD `.MTS`, MKV/WebM, SQLite, gzip, BMP (`formats/more.py`). Each one is measured to its exact length and checked: Ogg, FLAC and gzip by their checksums, SQLite with `PRAGMA integrity_check` on a temporary copy, H.264/H.265 in MKV frame by frame, MP3 and MPEG-TS frame by frame.
- **Folders by what a file is:** HEIC/AVIF/CR3 go to Photos (they were in Videos), WAV/M4A/MP3/FLAC/Ogg to a new Audio folder. `--only` now also filters files the folders name, and accepts `audio`.
- **Rebuilding fragmented recordings and archives** (`reassemble_stream.py`): MP3, MPEG-TS, Ogg, FLAC, gzip.
- **Randomized mixed-device cards** (`scenarios.mixed_device`): photos, videos, music, voice memos, dashcam and camcorder clips, screen recordings, databases, logs and scans, 3 rounds of save/delete, formatted. On 20 FAT32 cards and 8 exFAT cards, nothing was marked recovered that wasn't byte for byte a real file (numbers in the commit message).
- **Honesty rules found by those cards** (see CLAUDE.md rule 3): no-checksum types need a never-deleted file; stream ends and starts must be proven; a newer file of the same container (HEIC in an old MP4's space) or the same kind (a longer clip in an old clip's space) no longer passes as the old file.
- Still open from this work:
  - Fragmented gzip: garbage often decodes as "copy earlier text", so only the final checksum catches it and can't say which cluster was wrong. It never produces a wrong file, but rebuilding is hit or miss.
  - Fragmented MKV/WebM and SQLite aren't rebuilt yet. SQLite pages describe themselves, so a page-by-page rebuild is feasible.
  - BMP, HEIC and WebM from deleted files are saved but labeled "not proven". HEIC's HEVC tiles and WebM's VP9 frames have no internal checks.
  - Not yet: NTFS/ext4/APFS names, 7z/RAR, OLE2 (old .doc/.xls), PSD, MPEG-PS (.MPG/.VOB).

## Added on 6 November 2026 (second round, local session)

- **Rebuilders use more evidence** (`reassemble.py`): clusters the filesystem marks in use or that hold folders (`dir_clusters`, `allocated_map()`) are nobody's deleted data; every rebuilder runs in rounds, so each file that checks out takes its clusters out of the others' way; clusters of files saved but not proven are tried last (`soft_map`). An MP4 stretch that no frame start can confirm is filled with the fewest jumps and stays "check that it plays".
- **Files of one kind are told apart.** `scenarios.single_kind` (a dashcam, camcorder, music stick, voice recorder) showed rebuilds stitching in other recordings' pieces: on 4 cards each, 13 wrong `.MTS`, 30 wrong `.TS`, 9 wrong MP3. Now transport streams are checked against their own clocks (`more.TsClock`), a rebuilt MP3 or `.TS` is only called recovered when a clock confirmed every join, and AMR/MPEG-PS are only `ok` if never deleted. Same cards now: 0 wrong.
- **More file types** (`formats/extra.py`): old Office (.doc/.xls/.ppt), Outlook .msg, Thumbs.db, MPEG program streams (.MPG/.VOB/.MOD), RAR 4 and 5, 7z, Photoshop, AMR.
- `tools/eval_cards.py` runs the randomized cards (`mixed` and `one KIND`) and prints what came back and what's wrong.
- **The scan skips blank space** (`carve._busy`, `carve._at_sectors`). The MPEG program-stream signature begins with zero bytes, and adding it to the signature regex made the regex try a match at nearly every byte of a card's free space: the self-test went from about 20 s to about 240 s a card. Headers that begin with zero bytes are now checked only at sector starts, and blocks of one repeated byte (zeros, or 0xFF, which some cards return for erased space) are never handed to the regex. A 0xFF-filled card was already slow before this round (4 s per 64 MB): now 64 MB of either takes 0.02 s. `tests/test_scan_speed.py` checks the time and that every header next to blank space is still found.
- **MP4/MOV/M4A without checkable frames** (AAC-only voice memos, unknown codecs) used to count every sample as checked. Now only H.264/HEVC and Motion-JPEG frames count; a deleted file with none is saved as "check that it plays" (`tests/test_video_honesty.py`).
- **AMR memos end where their sound ends.** A zero byte is a valid AMR frame header, so the blank rest of the last cluster was counted as silent frames and no carved memo came back byte for byte.
- Still open from this round:
  - A rebuilt MP3 can't prove its pieces (no clock, frames look alike), so it is saved as "check that it plays". Checking the bit reservoir (`main_data_begin` against the previous frame's data) could tie frames together.
  - Fragmented SQLite and MKV/WebM aren't rebuilt. SQLite pages describe themselves (b-tree page types, child page numbers), so a page-by-page rebuild is feasible.
  - The README's numbers still come only from the camera-photo self-test. The mixed and single-kind cards have no published numbers yet.

## Added on 6 November 2026 (third round)

- **Photos are checked against the thumbnail the camera stored in them** (`jpeg.Thumb`, `jpeg.luma_pixels`). The baseline decoder falls back into step after damage: with 100 bytes wiped, a test photo still decodes to exactly the right number of blocks at 93 of 157 places. On the photos-only cards (`eval_cards.py one jpg 3`) a run of another photo's clusters decoded cleanly inside a rebuilt photo, and its bottom rows came out 20 to 65 levels darker than its thumbnail. Now the thumbnail is decoded in full, and every block of the picture is compared with the range of thumbnail values around its spot (a thumbnail is rarely aligned to the pixel). Over a run of 32 MCUs in decoding order, a mean distance over 20 levels, or a mean step over 25 levels where the thumbnail is flat (a step in the blocks' DC values), means another picture's data. On 443 correctly recovered photos (four encoders, letterboxed thumbnails, hard edges) neither went above 6.4 and 12.6; the wrong rebuild gave 49 and 63. A rebuilt photo that fails goes back to the search where it stops matching; a deleted photo in one piece that fails is saved whole as "check it". Files the filesystem still lists aren't checked this way (an edited photo may keep a stale thumbnail).
- **Trial decodes no longer leave other photos' blocks behind.** A candidate search wrote into the block table that seam scores and the thumbnail check read, and a search that found nothing left those values there (`tests/test_thumbnail_check.py`).
- **PDF, AVI, GIF, WAV and RAW are checked by their contents** (`formats/checks.py`). New one-kind cards (`eval_cards.py one pdf|docx|wav|avi|raw|gif`, a USB stick of documents, a voice recorder, a trail camera, a DSLR) found 55 wrong PDFs, 14 wrong WAVs, 19 wrong RAWs and 1 wrong GIF on two cards each, all called recovered on a structure walk. Two were plain bugs in `measure_pdf`: it read 1 MB at a time past its limit (the next PDF's header) and took the last end marker it saw; and it took a deleted PDF's leftover tail after the file for part of it, whose table pointed past the end and listed nothing to check. Now a PDF ends at its last end marker whose startxref points back into the file, every object must sit where the table says, and every compressed stream must decompress with a matching checksum (an embedded JPEG is decoded). AVI chunks must chain, every Motion-JPEG frame is decoded (up to 64 MB a file; beyond that, its start and end markers), and the index must match. GIF frames must decode to exactly the right number of pixels. WAV audio, WebP and a RAW's sensor data can't be checked: only a file that was never deleted is called recovered. On four cards of each: PDF 78/112, DOCX 79/112, AVI 77/112, GIF 90/112 recovered, WAV 83 and RAW 77 saved exact but labeled, 0 wrong. `eval_cards.py` counts a found file that is part of a written one (a video's frame, a RAW's preview) apart from wrong ones. A PDF is measured past headers that turn up inside it (compressed data that looks like one by chance, a picture it holds), but never past the next PDF (`carve._measure_pdf`): three PDFs in one piece were lost that way. A container whose contents can't all be proven (a deleted RAW) still claims what its own structure points to (`pipeline._can_claim`), so its preview isn't listed twice.
- Still open: on `eval_cards.py one jpg 4`, one photo's own cluster (1364) is claimed as part of another broken photo's first piece, because the other photo's data decodes straight on into it. The search, unable to use 1364, finds three clusters of two other photos that finish the picture with exactly the right number of blocks; they cover only the plain bottom band every photo on that card shares, so nothing (decoder, seams, thumbnail) can tell them apart. Since 9 November it is saved as "check that it opens" rather than called recovered: two of those pieces lie at the bottom edge, which the thumbnail doesn't reach, so nothing but the decoder checked them, and each piece placed after a jump must now cover some of what the thumbnail shows (`Thumb.reach`). A photo held back for such a piece keeps the clusters before it (they matched its thumbnail) out of the other photos' way, and claims the edge piece's clusters as a first piece is claimed (kept from others on every other pass): left free, they led other photos' searches astray (2 photos lost on stress card 11). It stays on the list, so a later pass can still prove it: on cards 1-4 holding only photos, 110/112 are now recovered (was 109, one of them wrong), 0 wrong. On the mixed cards one photo in each set is saved byte for byte but labeled (JPEG 90/94 on FAT32, 32/35 on exFAT); the self-test and the stress test are unchanged. Pieces in plain areas the thumbnail does show are still trusted on its brightness alone: requiring detail there turned down 7 right photos on the mixed cards and 2 in the stress test. Assigning clusters to all broken photos jointly, rather than one photo at a time, would still recover it.

## Added on 7 November 2026

- **Split Word/Excel files (anything stored as ZIP) and PDFs are rebuilt** (`reassemble_stream._Zip`, `_Pdf`). Before, a split ZIP was dropped without a trace: `measure_zip` searched the rest of the card for an end record that matched, found none and gave up (a full read of the card for each one). Now it follows the members' local headers and keeps what checked out as the first piece (`_zip_walk`), looking up to 16 MB further for the end record first (an Android app keeps its signing block there). A PDF with no end marker in reach is kept as its first piece too. The ZIP walker inflates each member's data and checks its CRC, and the directory must list exactly the members walked; the PDF walker goes object by object, decompresses every Flate stream and checks every cross-reference table, and the rebuilt PDF is checked once more as a whole (`final`). Data stored without compression (Word's pictures, a font zlib couldn't shrink, kept in raw 64 KB blocks) is only checked at its end, so a walker says how far that is (`horizon`) and the search reaches that far. On four cards each: PDF 103/112 recovered (25 of 34 split ones), Word 111/112 (32 of 33), 0 wrong.
- **Split trail-camera videos (Motion-JPEG AVI) and GIFs are rebuilt** (`_Avi`, `_Gif`). The AVI walker follows the chunk chain, decodes every frame as a whole and checks the index at the end; the GIF walker decodes each picture's LZW data as it goes and wants exactly its number of pixels. Sound chunks and GIF comments can't be checked (`weak`): a rebuild with a join inside one is saved as "check that it plays", and a check that fails right after one sends the search back to where it began. On four cards each: AVI 107/112 recovered (30 of 35 split), GIF 110/112 (20 of 22), 0 wrong.
- **Faster rebuilds.** A JPEG decoder used to build its Huffman lookup tables (65,536 entries each) from scratch: they are now built once per distinct table (`jpeg._huff`), since a camera uses the same few for everything. The stream rebuild keeps the walker's state at every cluster (`_Rebuild.snaps`), so a trial piece starts just before its slot instead of re-checking everything since the last fix. An AVI card went from 85-266 s to 26-61 s.

## Added on 9 November 2026

- **iPhone photos (HEIC) are checked tile by tile and rebuilt.** The simulated HEIC used to be a header and noise, so nothing in it could be checked and a deleted one was never more than "check that it opens". Now `simcard.files.make_heic` writes what a phone writes: a grid of HEVC tiles (each a length-prefixed unit), a thumbnail and EXIF, listed in the item location table, at exactly the old file lengths (so every simulated card keeps its layout). `others.validate_heif` reads the table (`heif_items`) and wants every tile to start with a valid HEVC (or AV1, for AVIF) unit whose lengths fill it exactly: the check video frames get. On 8 HEIC-only cards no deleted HEIC was wrongly called recovered (156 of 224 recovered), and on the mixed cards 38 of 54 (was 0). `reassemble_video` rebuilds a split HEIC from the same table; between two tile starts any cluster fits, so when two layouts explain a photo it is only saved ("check that it opens"). On cards 1-4: 96/112 recovered (20 of 36 split), 0 wrong. With HEICs settled, one MP4 on mixed card 19 (`MVI_0048`) is now saved exact but as "check that it plays" rather than recovered: two layouts explain a stretch of it.

- **MP3: the bit reservoir.** Each Layer III frame says where its data begins: up to 511 bytes back, in room the frames before left (`more.mp3_side`, `more.Reservoir`). A frame can't point further back than that room. Measured with `tools/mp3_stats.py` on 234 real MP3s shipped inside apps on this Mac (Slack, DingTalk, iMovie...: 77,267 frames, read-only), not one frame broke that, so a carved MP3 now stops at a frame of another recording that does, and a rebuild rejects that piece. A frame that points exactly at the room is "tied" to the ones before, but the same files show a tie is weak proof: only 60% of real frames tie (40% leave a gap), 88 of the 234 files don't use the reservoir at all, real encoders sit at a few values (0, 255, 384, 511), and even at a value the song seldom uses, a frame of another recording ties there about one time in 370 (1 in 55 at the 99th percentile, 18% where the value is another encoder's ceiling). So a rebuilt MP3 is `ok` only when every join is the first cluster the file could go on in (`_first_choice`: nothing skipped but clusters in use, claimed or empty) and ties at a value the song points at in at most 1 frame in 32. That holds for a song deleted by accident and split around files still on the card; after a format, the clusters between pieces are free and could be other songs', so those rebuilds stay "check that it plays". The simulated MP3s now use the reservoir the ways real encoders do (`make_mp3`: packed like LAME, capped lower with gaps, or not at all; side information only, so every card keeps its layout).
- **MP3 ends.** A rebuilt song stopped at its ID3v1 tag (128 bytes) and was called recovered without it: the walker now ends a song at its tag or APE tag, and takes the tag's last cluster even when it is all zeros (`_Rebuild._reach`); a carved song ends where its Xing/Info header says. `tools/eval_cards.py` counted those short songs as "pieces of other files found on their own" (a recovered file inside a written one): a file that matches the start of a written one now counts as wrong.
- **One file's trouble no longer stops the other rebuilds.** An MP3 walker run outside a rebuild had no cluster size, and the error ended every stream rebuild after it ("Rebuilding fragmented files stopped early"). Walkers now have a default, and each file's result is applied inside its own try/except (`reassemble_stream._settle`).
- **A RAW cut short was called recovered.** When a RAW's sensor data ran past the bytes at hand (an old folder entry's smaller size over a newer photo in the same clusters, or the end of the card), `measure_tiff` and the RAW check dropped that block, and the decoded previews alone called the file recovered. Anything an IFD points to past the end (another IFD, a tag's data, picture data) now makes the file cut short (partial), keeping the length that could be seen. Values of up to 4 bytes are read from the entry itself, as TIFF stores them (`others._tiff_values`): a big-endian file's 16-bit strip offsets were read as offsets and its picture data vanished. On 7,647 real TIFFs from this Mac's system and app folders, every whole file still measures complete and gets the same verdict, and every copy cut to two thirds is now caught (2,947 were called complete). The stricter count in `eval_cards` showed 3 such RAWs on the RAW-only cards; now 0.
- **WebM video is checked frame by frame** (`more.VIDEO_FRAME_CHECKS`). VP8, VP9 and AV1 frames used to count as unchecked, so a deleted WebM was never more than "check that it plays" (0 of 48 on the mixed cards). Now each frame is checked as an H.264 frame's units are: VP9's uncompressed header to the bit (marker, profile, a key frame's sync code, zero padding), the compressed header's and every tile's marker bit, and the tile sizes, which must fill the frame exactly (in a superframe, the index's sizes too); VP8's tag, a key frame's start code, and the sizes of the token partitions its header announces (read with VP8's boolean decoder); AV1's units, whose sizes must fill the frame. Run read-only on 606 real WebM/MKV files from apps on this Mac (Photoshop's tooltip videos and others): 156,830 VP9, 46,368 VP8 and 1,440 AV1 frames, not one rejected. Random bytes in place of a frame never passed (0 of 20,000); a frame whose bytes from a 4 KB boundary on are another file's is caught 91% of the time for VP9 and AV1, but only 2% for VP8, whose data is one block without sizes inside (the same blind spot an H.264 slice has). Compressed or encrypted frames (ContentEncodings) count as unchecked. Simulated WebMs now hold real VP9 (as many tile columns as the width allows, superframes) or VP8 (1 or 4 partitions) frames, written over the same noise so every card keeps its layout. New single-kind cards: `webm` and `mkv` (78/112 and 75/112 recovered, 0 wrong). Mixed cards: WebM 25/48 on FAT32 cards 1-20 and 9/18 on exFAT cards 1-8 (was 0 and 0), 0 wrong.
- **Split MKV and WebM videos are rebuilt** (`reassemble_stream._Mkv`), element by element: each element header must follow the one before exactly, every block must belong to a track and its frame pass its codec's check, cluster times must go forward. A frame's data past what its check reads proves nothing about the clusters it fills, so a join only counts when a checked header falls in the cluster right after it (`tied`) and, as for MP3, where no other cluster could have come next (`first_choice`). A Matroska file gives its own length, so stopping short of it is a break, not its end (`ends_known`): the stream engine's "it stops inside a cluster, so that's its end" called 10 videos cut short recovered on the first try. A WebM written live (no length given) ends where its elements stop inside a cluster. When a check fails after a frame's data, the search now tries the slots where the path jumped first, within each round: another file's deleted clusters were standing in for a video's own last ones inside a frame. Every other stream kind's cards came out the same. The walker went through all 606 real WebM/MKV files to their ends. WebM-only cards: 87/112 recovered (9 of 34 split ones proven, 9 more saved byte for byte); MKV-only: 77/112 (2 of 37, 19 more). Mixed cards: split files 101/176 recovered on FAT32 (was 95) and 39/69 on exFAT (was 36), with HEIC and MP4 gaining too (each rebuilt video takes its clusters out of their way); 0 wrong.
- On cards 1-4 holding only MP3s: 47/112 recovered as before, 33 saved byte for byte but labeled (was 27), 0 of 32 split ones proven (all after a format), 0 wrong. Mixed FAT32 cards 1-20: MP3 76/97 recovered (was 72), split files 94/176 (was 90), 0 wrong.

## Added on 11-18 November 2026 (pull requests 6-15, released as 0.2.0)

- **Files still in a trash folder on the card come back** (`trash.py`). Deleting from a card in Finder, a Linux file manager or (for USB drives) Windows moves files into `.Trashes`, `.Trash-<uid>/files` or `$RECYCLE.BIN` on the card, whole. They were skipped as "still visible" and the entries they left behind reported as overwritten. They're copied by default now, with names from `.trashinfo` and `$I` records, and `triage` counts them.
- **Android's gallery trash.** Android 11 and later keep a deleted photo for 30 days as `.trashed-<expiry>-NAME` in the same folder; handled like the trash folders, original name restored.
- **A Mac's hidden files aren't losses** (`clutter.py`). Each deleted `._` companion (4 KB of Finder metadata, named like the photo) was reported as a photo that couldn't be recovered. System files (`._*`, `.DS_Store`, Spotlight, `System Volume Information`) are never saved, reported or counted.
- **A card no computer can open** ("this card needs to be formatted": boot sector or partition table wiped). Recovery said "Nothing recoverable was found" and called the photos "still visible"; triage said the card looked erased. Every listed file is copied now (`Volume.os_cannot_open`), and triage warns not to format or repair it.
- **NTFS names and folders** (`fs/ntfs.py`), from the MFT: a deleted file's record keeps its name, folder and the exact list of its pieces, so even a fragmented deleted file comes back whole. Checked on real NTFS volumes made by `mkntfs`/`ntfs-3g` as well as the simulator. NTFS hands a new file the lowest free record, so names are lost quickly once the drive is used again.
- **The macOS disk-image test no longer jams the Mac:** the image stored on the test card is HFS+, not a second FAT volume (two FSKit volumes, one on the other, froze at the unmount).
- **Test cards for these scenarios are 96 MB:** Windows CI writes card images out in full and ran out of disk with 512 MB ones.
- **Four independent reviews before release** (pull request 15): correctness, coverage, measurement and code health. The plan they produced is kept outside the repo. Everything the correctness review found is fixed, each with a test that fails on the old code:
  - NTFS reader: bytes past a file's valid data length aren't saved, and the layout doesn't count as known; a record torn by a power cut is listed as damaged and its pieces aren't used; leftover extension records are merged only when in-use state and sequence number agree; an unreadable `$Bitmap` is a warning, not the end of the listing; runlists that overlap, reach into the MFT or outgrow the volume are rejected; the reuse scan and parent-link checks are capped; a reused folder record no longer passes for the old folder.
  - Deleted, carved and rebuilt photos are always decoded in full and compared with their preview, on big cards too; sampling and `--fast` apply only to photos still on the card. Without a preview, or when progressive, they're saved and labeled "open it to make sure". A photo that decoded in place still fences other photos' rebuild searches.
  - System files' clusters stay taken (a Mac's `.fseventsd` logs were carved as documents); a damaged primary GPT header with an intact backup no longer counts as "can't open"; only one entry counts as a file's moved copy in a trash; a folder merely called `Recycled` isn't a trash.

## Added on 18 November 2026 (Phase 1 of the review plan, pull request 17, released as 0.2.1: advice that sent people the wrong way)

- **Triage no longer calls a formatted card erased.** A camera fills a card from its start, so 64 formatted photos on a 4 GB card missed all 256 random samples ("Chances: LOW … looks fully erased"), and the skill then skipped the scan. Triage now reads the first 64 MB of the data area in full and probes further out at doubling distances; data there gives the new `sparse` verdict ("GOOD … I found 64 file(s) starting there"). A blank card still says `empty`, and now tells you to run `recover` anyway.
- **The report doesn't oversell** (`report.standing`). The headline counts only files whose check passed, then "N more saved that you should open to make sure"; badges come from the status first, so an unproven rebuild is amber "open it to check", not green "rebuilt from 3 pieces"; the terminal lists those files with the reason; `recovery.json` has a `summary` and each file's `standing` and `check`; `--json` adds both.
- **Phones and cameras plugged in by USB** (PTP/MTP) are reported by `devices` with card-reader advice (`devices.usb_cameras`: IORegistry, sysfs, Windows WPD minus USB sticks' volumes). Parsers are tested on recorded shapes; no real phone or camera has been plugged in yet.
- **Odds that misled:** APFS volumes are read for their own encryption flag (`fs/apfs.py`; the test fixtures are real containers from `diskutil`: plain, encrypted, mixed), so only encrypted ones are called encrypted and skipped. Deleted files whose first clusters are blank give the `erased` verdict (TRIM on a USB SSD used to get "Good news"). Android "phone storage" cards (GPT `android_expand`) and filesystem-less disks of noise (VeraCrypt) are called encrypted; a disk of photos isn't, because photos start at cluster boundaries and their data has JPEG's byte stuffing (2 of 413 real JPEG blocks pass as noise; 90% is needed). An SSD over USB lowers "good" to "fair" with a warning when there's no deleted file to check.
- **Long runs don't look frozen.** Without a terminal, each stage prints once and then a line every 30 seconds with done/total and the time left; `--json` prints the same as JSON lines on stderr. Rebuilding ticks on every attempt (it moved only on a success, so it sat at 75% for most of a run), and the check stage gives an estimate up front for big cards ("up to about 10 minutes for 3.6 GB of photos" on 4 cores).

## Added on 19 November 2026 (Phase 2 begun, pull request 19, released as 0.2.2: files marked recovered but wrong, and speed)

- **Eight ways a file was marked recovered with the wrong bytes, all in 0.2.1, all fixed** (each with a test that fails on 0.2.1). Earlier checks used only seeds 1-4 per kind; `tools/eval_cards.py one KIND` on seeds 1-60 found these. On the 32 card sets checked for this change, 0.2.1 marks 7 files wrong; now 0.
  - **Dashcam recordings (TS):** a leftover packet of the deleted clip whose clusters a new one reuses lines up with it, and the walk stopping at the next leftover's clock jump counted as the end (`_unit_follows`); a 0x47 byte of another file where a packet would start, with a stream number (PID) the recording's tables never listed, passed because a new PID has no counter (`more.ts_pid_ok`).
  - **MP3, cut short:** a frame whose header fit in its cluster but whose side information ran into the next one (another file's) failed the reservoir check on those bytes, and the stop counted as "ends inside a cluster" (`_Walker.reach`). The same, from the other side: a frame of the same kind right where the walk stopped, turned away only by the reservoir (as files read straight from the card already required).
  - **MP3, missing its tag:** sound that ends exactly at a cluster boundary, where its Info header says, may have lost the 128-byte ID3v1 tag that followed (`more.mp3_tag_may_follow`).
  - **MP3, another song inside:** a song with no tag and no Info frame starting at a cluster boundary lines up frame for frame with one whose frame ended exactly there, and its frames passed every check up to the very length the first song's header gave. A frame at a cluster boundary that points 0 bytes back is now treated as a possible join (`more.mp3_unmarked_start`); this costs 6 of 97 songs on mixed cards 1-20 (saved, labelled "check that it plays"). A Xing or Info frame after the first is another song's start (`more.mp3_info_frame`).
  - **FLAC:** after the last frame nothing confirms where its checksum closes, and over a few kB of another file's frames it closes somewhere by chance (1 byte in 65,536). Its subframes now give its exact length (`more.flac_frame_len`, checked on every frame of real files from Apple's encoder); a frame past the stream's total length is another file's.
  - **AVI:** index entries pointing at no chunk passed; the start of another video, read where this one's index went on elsewhere, did too (`checks.avi_index_bad`).
- **2.1 measured properly: carving the next recording after a broken one** gives MP3 cards +48 and TS cards +64 recovered (seeds 1-8 and 41-46), FLAC +2 and AVI +1 from the end fixes. An earlier "no gain" came from comparing a tree with itself: `tools/eval_cards.py` puts its own `src` first, whatever `PYTHONPATH` says, so compare against another tree with that tree's own copy of the tool.
- **2.2: the video and stream rebuilders find the next usable cluster with one search** (`reassemble_stream.ClusterKinds`: what each cluster holds, judged once per scan; joined with the clusters in use when a rebuild starts). They stepped through free clusters one at a time, again for every video and trial: mixed card 1 (512 MB) went from 118 s to 12 s, card 3 from 25 s to 3 s, with identical results on 11 cards.

## Added on 23 November 2026 (Phase 2 continued, pull request 21, released as 0.2.3: a stand-in cluster inside a video's frame, and MKV pieces)

- **A split video could be marked recovered with another file's cluster inside it** (MP4/MOV, HEIC, and MKV/WebM; in every release up to 0.2.2). Inside a frame's data nothing is checked, so a rebuild places a cluster there only by counting: whatever free cluster comes next fits. When a newer file still on the card took one of a deleted video's clusters inside a frame, the rebuild jumps over that file, and another deleted file's cluster right before or after the jump fills the place. Every frame start still lines up, so MP4 and HEIC said "every frame position checked"; MKV/WebM was caught only when the stand-in came after the jump (its `tied` checked the cluster after a join, not the one before). Found by reasoning, then built on cards in `tests/test_stand_in_cluster.py` (8 cases; 6 fail on 0.2.2). Never seen on the randomized cards, which is why it went unnoticed.
  - **The rule now:** a jump counts only when something checked lies in the clusters on both sides of it: a frame or tile start for MP4/MOV/HEIC (`reassemble_video._confirmed`), a checked header for MKV/WebM (`_Mkv.tied`). Otherwise the file is saved as "check that it plays" ("opens" for a photo), its unchecked stretches filled the fewest-jumps way.
  - **The cost** (only labels change; the same files are saved byte for byte, 0 wrong everywhere): mixed cards 1-20, MP4 proven 33 → 19 of 44 and HEIC 48 → 38 of 54, fragmented files proven 99 → 74 of 176; MP4-only cards 1-8, fragmented proven 37 → 0 of 82, HEIC-only 37 → 0 of 68; MKV-only cards 1-60, proven 1,231 → 1,203 (with 2.3's gains), WebM 1,254 → 1,225. The stress cards (8-32 KB clusters) prove 8 of their 12 fragmented videos (was 12); the other 4 are saved byte for byte. The simulated cards are the worst case: 4 KB clusters and 12 KB frames leave about two thirds of clusters with no frame start. Real cards (32-128 KB clusters, bigger frames) should lose far fewer, unmeasured.
  - **Winning proofs back by dates doesn't work:** see "Tried and dropped".
- **2.3: an MKV/WebM split inside its first cluster is rebuilt.** Its first cluster is often megabytes, so all that measured whole was its header, under 4 KB, which the carver dropped; the rebuilder never saw the video. The header is kept now (`head_only`) and dropped again in `pipeline.scan` if nothing more was found (a 71-byte one had been saved as "unverified"). MKV-only cards 1-60: saved byte for byte 1,494 → 1,556; WebM 1,465 → 1,522.
- **2.5: a stream rebuilt but not proven is tried again in later rounds**, once other files have taken their clusters out of the way (TS cards 1-8: +1 proven; a few more MP3s saved byte for byte). A retried carved recording must still mark its start: its origin is "reassembled" by then, and `_settle` now checks that too.
- **2.7: see "Added on 3 December 2026".**

## Added on 23 November 2026, later (Phase 2: 2.6, pull request 23, released as 0.2.4: the rebuild with the fewest jumps)

- **2.6: when several pieces pass, a WebM or MKV rebuild keeps the one with the fewest jumps.** Inside a frame's data nothing is checked, so many candidates pass a search: the jump can go at any slot of the frame, and the first that passes is often one that jumps into another deleted file's cluster and back out (WebM card 1, `screen041.webm`: 2873 → 3717 → 4170 where the video goes 2877 → 4170). For walkers with `rank` (only `_Mkv`), `_Rebuild._search` now goes on for `RANK_EXTRA` (64) trials after the first that passes and keeps the one with the fewest jumps, stopping at once on one with a single jump.
  - **Measured** (only which bytes are saved changes; what's proven, and 0 wrong, stay the same): WebM-only cards 1-60, saved byte for byte 298 → 306; seeds 1-30, rebuilds holding another file's piece 14 → 10. MKV-only cards 1-60: unchanged (352). Mixed cards 1-20: WebM 14 → 15; same time.
  - **Tried:** 256 extra trials got 2 more WebMs (308) but cost about 10% more time on WebM cards. Preferring the later slot among equal jumps lost as many as it won: the cluster right after a run is often another deleted file's, and taking it shifts the jump by one (card 8, `screen043.webm`).
  - **What's left:** the rest are the stand-in case itself: one cluster inside a frame, with the same number of jumps either way (card 1, `screen029.webm`: 2460 for 2878). Nothing in the file tells them apart, and the files' dates can't either (see "Tried and dropped").

## Added on 25 November 2026 (CI, pull request 25, released as 0.2.4: Windows ran out of disk space)

- **The Windows job ran out of disk space on four pull requests in a row** ("No space left on device" in the quick self-test, after every test had passed). A `Source` holds a plain file number, so one a test never closed stayed open until the run ended, and 64 of the tests' 71 scans never closed theirs. Windows can't delete an open file, so pytest's cleanup skipped those cards without a word, and test cards take their full size there (320 MB for `SMALL`). `tests/conftest.py` now closes every card image a test opened before its folder is deleted, and the module fixture in `test_rebuild_evidence.py` closes its own. Checked on macOS by listing the files still open after each test: 7 cards from two test files before, none now (only a module's shared card, while its tests run). `Source.close` is now safe to call twice: a second `os.close` could close another file given the same number (`tests/test_source_close.py`). The Windows job prints its free disk space after the tests ("disk space left after the tests (details)"). On the merge's run it showed no test files left behind and 29.3 GB free on C: (where the temporary folder is), and the job passed again.

## Added on 3 December 2026 (Phase 2: 2.7, a cluster of another kind's units is not a video's)

- **2.7: a video's rebuild no longer takes, or skips as a candidate, a cluster of dashcam packets or song frames.** Inside a frame's data nothing is checked, so a cluster holding a run of MPEG-TS packets or MP3 frames passed there, and an MKV/WebM join that skipped one couldn't count as the first place the video could go on (`_first_choice`). `ClusterKinds` now also tells apart a run of at least 8 transport-stream packets (188 bytes apart, or 192 with a time stamp) or at least 3 MP3 frames, each where the one before ends, going on to the cluster's end (`TS_RUN`, `MP3_RUN`, where it starts in `at`). MP4/MOV/HEIC (`_Video`) and MKV/WebM (`_Rebuild` with the walker's `alien`) treat such a cluster like one in use.
  - **Not when the video's own sound may be MPEG audio**, stored frame after frame like an MP3's: an MKV track `A_MPEG/...`, `A_MS/ACM` or `A_QUICKTIME`, or Tracks not in the first cluster (`_Mkv._alien`); an MP4 track that isn't on a list of known other formats, or an `mp4a` whose esds isn't AAC (`reassemble_video._no_mpeg_audio`). Then only transport-stream runs are skipped.
  - **The last-cluster guard.** A file's last cluster usually holds older data after its end, often another file's frames (the review's `track053.flac` case). So the last cluster is judged only by the part the file uses: where the length is known (MKV's segment size, MP4's index), a run counts there only if it starts at or past the file's end (`_Rebuild._tail_used`, `_Video.plausible`); where it isn't, only a run from the cluster's first byte counts anywhere, since such a cluster can't hold a file's end. `tests/test_kinds_apart.py` builds both (a WebM and an MP4 whose last cluster was written over a deleted song): both fail with the guard off.
  - **Measured** (0 wrong everywhere): mixed cards 1-60, WebM proven 95 → 96, split videos saved byte for byte +6 (HEIC +3, MP4 +2, MKV +1), fragmented files proven 212 → 213 of 513; exFAT mixed cards 1-8, one more MP4 saved exact. One WebM (card 12, `clip052.webm`) is now rebuilt from the wrong pieces instead of the right ones, and one (card 20) the other way round: skipping the song's 91 clusters changed which one-jump join the search met first, inside frame data where many pass (both "check that it plays"). Same speed: 12 mixed cards took 72-76 s either way, run alone twice.
  - **False flags:** none in the clusters of any simulated video, picture, FLAC or Ogg file, at 4 KB and 32 KB; random data makes a run about once in 10^10 clusters. A false flag in a video's own data would make a wrong cluster look like the first choice, so the MPEG-audio exception errs towards not flagging.

## Tried and dropped

- **Proving a deleted WAV by the continuity of its sound** (9 November 2026). Idea: real sound changes smoothly from sample to sample, so at each cluster boundary inside a WAV's data, a cluster of another recording would show as a jump (the second difference at the junction, against the usual ones nearby). Measured on 1,190 real recordings shipped with apps on this Mac (46,240 boundaries): a real boundary shows clear, smooth sound 64-75% of the time (the rest is silence or noise, where a jump can't show), and a cluster of another recording slips past one boundary 0.76% of the time in mono files and 0.07% in stereo. A run of clusters at the end of a file has only one boundary to give it away, so every boundary would have to be clear, and a recording of a minute (about 470 boundaries at 4 KB) almost never is: any pause fails it. Requiring the same loudness and texture on both sides cut the chance passes only as much as the real ones (mono: 0.19% at 48% of real boundaries). A linear predictor (order 8) instead of the second difference passed barely more files at 50 times the cost. WAV stays "ok only if never deleted".
- **Proving a deleted BMP by its rows** (same day). Idea: each row of a picture is like the one above, so each cluster of a BMP's pixels can be compared with the pixels one row up. Measured on 353 real pictures (the Mac's BMPs, and photos, screenshots and plots from its apps saved as BMP; 85,327 clusters, 7,047 clusters of another picture spliced in): the mean difference against the row above, over the one to the left, let 3-7% of foreign clusters through; the lowest per-channel correlation with the row above (at least 0.5, or a flat match) passed 87% of real clusters but still 1.7% of foreign ones (0.5% at 0.7, where only 27% of pictures pass whole). The leaks are pictures with large flat areas (screenshots, plots, scans on white), where a mostly white cluster of another picture fits almost anywhere. BMP stays "ok only if never deleted".

- **Proving an MP3 by its encoder's padding counter** (19 November 2026). Idea: a constant-bit-rate encoder pads a frame by one byte on a fixed schedule (a counter that gains the frame's fractional byte each frame), so the frames before a cluster boundary pin the counter down, and another song starting there restarts it and breaks the pattern. Needed for `more.mp3_unmarked_start`: a frame at a cluster boundary that points 0 bytes back may be another song with no tag starting there. Measured on MP3 cards 1-60: it caught every splice in a synthetic test, but at 128 kbit/s and 44.1 kHz the schedule repeats every 49 frames, and 49 frames are exactly 20,480 bytes (5 clusters). So in a song with no tag, every frame that meets a cluster boundary has the counter back at its starting value, exactly where a new song's starts: a carved song on card 27 passed with another song's data from cluster 30 on. Ruling out the song's own starting value fixed that but won back only 11 of the 124 songs the plain rule leaves unproven (918 vs 907 of 1,680), all tagged ones; the plain rule stays.
- **Proving a rebuilt MKV/WebM by its declared length** (plan item 2.4, 23 November 2026). Idea: when every join is the first cluster the file could go on in and the walk ends exactly at the length the segment declares, a checked header next to each join isn't needed. Unsound: a cluster standing in inside a frame's data (see "Added on 23 November") leaves every element where it was, so the length still comes out exact. `tests/test_stand_in_cluster.py` keeps the case where today's rule catches it and 2.4 wouldn't (`jump_before=True`).

- **Proving a video's jump by the dates of the files it skips** (23 November 2026; reasoned and checked, not built). Idea: a stand-in cluster (see "Added on 23 November") needs a file written after the video to have taken one of its clusters, while a real split only skips files that were there before the video. So a jump that skips only older files would be real. Unsound, because a file written later can carry an older date:
  - Copying keeps the modified date, the only one `fs/fat.py` reads. On macOS 26, a file dated 2019 copied onto a FAT32 image today with `cp -p` or `ditto` kept "modified 2019" (its created date was today; plain `cp` set both to today). Finder may keep the created date too (not checked: it needs an automation permission).
  - A camera whose clock battery ran down dates new files years back (often 2000-01-01), and cards shared by several devices are the mixed-card case. Time zones put a phone and a camera hours apart, too.
  - Any of these makes the newer file look older, and the stand-in would be marked recovered: the hole 0.2.3 closed. The simulated cards couldn't have measured it anyway: every file there has the same date (`simcard/fat32.py` writes 1 January 2026 unless a scenario gives one).

## Known limitations and open problems

1. **Only simulated hardware so far.** Everything has run on card images, loop devices and CI disk images. Raw device reads on a real Mac and a real Windows PC are untested. So are permission prompts, failing cards and USB readers.
2. **Speed.** Decoding is pure Python, at roughly 1.5 MB/s per core across all cores. Deleted and rebuilt photos are always decoded in full; above 8 GB of photos still on the card, those are checked by structure plus a random sample (`validate.py`: `DEEP_LIMIT`, `SAMPLE`). A big card can take hours.
3. **Photo rebuilding is the hard part, and the moat.**
   - How it works (`reassemble.py`): it walks forward, skipping clusters owned by verified files. At a decode error it searches candidates, scored by DC brightness jumps across the seam (`seam_score`).
   - Why it's hard: when two photos come from the same camera with the same tables and no restart markers, another photo's data decodes without error. Only the seam score can tell them apart, and it is weak.
   - The ideas that would help most:
     - Score edges in pixels, estimated from low-frequency AC coefficients, instead of DC only.
     - Rank candidates by allocation order.
     - Assign fragments jointly across all broken photos.
   - Use `tools/debug_card.py` to see why a photo missed.
4. **Weakly checked files still block clusters while photos are rebuilt.** This covers RAW, PDF, HEIC, GIF and RIFF, and keeps the search fast. A fragmented RAW can therefore hide another photo's piece, and that photo is saved as partial.
5. **Video rebuilding** covers MP4/MOV/M4V/3GP with an H.264 or HEVC index. `_materialize` and `_check` rebuild sets on every step, which may be slow for multi-GB videos on small clusters (untested at that size). AVCHD (`.MTS`) is found and rebuilt by `reassemble_stream.py`.
6. **Containers that don't point to their contents.** Some previews may appear as extra photos: Nikon MakerNote previews, CR3 previews, JPEGs inside H.264 MP4s. These are duplicates, not losses.
7. **Carving edge cases:**
   - ZIP64 archives get a structure check only.
   - AVI files over 1 GB (OpenDML) come out in pieces.
8. **Save-guard trade-offs.** These outputs are refused, and you can override with `--trust-output-location` when you're sure:
   - Windows `.vhd`/`.vhdx` and Storage Spaces. `GetStorageDependencyInformation` could follow them instead.
   - macOS outputs when `diskutil` doesn't answer.
   - FUSE folders that don't name where they store files.
   - ZFS without `zpool` available.
9. **No names on APFS or ext4.** Their files are carved without names. NTFS names and folders come back from the MFT (`fs/ntfs.py`), checked on a simulated volume and on real ones made by `mkntfs` and written by `ntfs-3g` (`tests/test_ntfs_real.py`, run by CI on Ubuntu), including a deleted photo in out-of-order pieces and files in a deleted folder. Not yet on a volume formatted by Windows.
10. **The reviewers' reproducer scripts lived in the cloud session and aren't in the repo.** Their cases are covered by the tests in the table above.

## Next steps

### 0. Closed: macOS disk-image test left disks attached (found 5 November, fixed 12 November 2026)

- **What happened:** on macOS 26, `test_mac_card_image_and_an_image_stored_on_it` left both test disks (`RACARD` and `RAINNER`) attached, and after that every disk-image operation on the Mac hung (`hdiutil`, `diskutil`, even app installs) until the leftover processes were stopped.
- **Why:** since macOS 15.4, FAT and exFAT volumes are served by FSKit, outside the kernel. The test stored a FAT image on the FAT card, so one FSKit volume sat on another, and the inner one's driver (`com.apple.fskit.msdos`) froze at the unmount. CI's macOS job hit the same hang now and then.
- **Fix:** the image stored on the card is now HFS+, which the kernel serves itself. The card stays FAT32, as real cards are. The save guard's checks are the same: the card volume and the image stored on it are both refused. A stubbed test keeps the inner image from going back to a FAT filesystem.
- **Checked on macOS 26.6:** five runs in a row detached both disks (the old test jammed on every run), and the full suite runs without skipping the test.
- If it ever happens again: `hdiutil info` hangs, and `ps -Ao pid,stat,lstart,command | grep -E 'diskimages-helper|fskit.msdos'` shows the leftovers. Stop only those started by the test, then `hdiutil detach -force` the test's disk. `_detach()` still fails loudly on a Mac you use when a disk stays attached.

### 1. Test on a real card (before any launch)

1. Take a spare SD card and a camera. Shoot about 50 photos and a few videos.
2. Delete about 15 of them and shoot 20 more, so new files fill the holes and fragment.
3. Format the card in the camera.
4. On a Mac, run:
   ```bash
   recover-anything devices
   sudo recover-anything triage /dev/rdiskN
   sudo recover-anything recover /dev/rdiskN -o ~/Desktop/Recovered
   ```
5. Repeat on Windows from an Administrator terminal with `\\.\PhysicalDriveN`.

What to check:
- The card is found and named correctly.
- Permission messages make sense.
- Speed is acceptable.
- Saving onto the card is refused: try `-o /Volumes/NO\ NAME/x`.
- The report reads well.
- Counts look right compared with what you shot.

Turn anything that goes wrong into an issue, and add a simulated scenario that reproduces it.

### Real photos in the simulated cards (1 December 2026)

The simulated cards now cut their photos from 12 real CC0 photos (`simcard/photos/`, credits in `CREDITS.md`) instead of drawing cartoon landscapes. Results with them: the self-test table is unchanged apart from 21 (was 20) split photos on the fragmented cards; the stress test gives 432/432 files, 97/97 split photos and 32/32 videos, with 0 wrong.

- The stress scorer now knows every photo ever shot on a card (`Scenario.earlier`). A photo deleted in an earlier round can survive whole, and recovering it is right: on seed 6 it once counted as "wrong" (`tests/test_selftest_score.py`).
- With an earlier photo mapping (`seed % 12`), stress card seed 12 left one split photo (IMG_0062.JPG, 2 pieces at clusters 81-104 and 522-526) under Partly recovered: the rebuild found the first piece but didn't confirm the second. The current mapping doesn't produce that card, but the case is worth reproducing: real photos are a harder test than the cartoons were.
- `tools/make_demo_gif.py` and `tools/make_readme_images.py` remake `docs/demo.gif`, `docs/before-after.jpg` and `docs/report.jpg` from real runs.

### 2. Launch prep (needs your accounts)

- [ ] Delete this file, or move it out of the repo, if you'd rather it not be public. (The repo is public now, and so is this file.)
- [x] Make the repo public (9 November 2026).
- [x] Add a description, a homepage link (the PyPI page) and topics (13 November 2026).
  - Topics: `data-recovery`, `photo-recovery`, `file-recovery`, `undelete`, `sd-card`, `file-carving`, `forensics`, `digital-forensics`, `fat32`, `exfat`, `python`, `cli`, `claude-code`, `agent-skill`.
- [ ] Add a social preview: on GitHub, under the repo's Settings, General, Social preview. `docs/before-after.jpg` works. It can only be uploaded on the website.
- [x] Publish to PyPI: version 0.1.0 went up on 12 November 2026.
  - [x] The name `recover-anything` is free (checked 11 November 2026).
  - [x] Release workflow: `.github/workflows/release.yml` builds and uploads on a `v*` tag. It checks the tag matches the version in `pyproject.toml` and that the built wheel installs and runs. It stores no password or token: PyPI trusts the workflow itself.
  - [x] Tell PyPI to trust it: on pypi.org, under Your account, Publishing, a publisher with owner `RuikunWang506`, repository `recover-anything`, workflow `release.yml`, environment `pypi`.
  - [x] Tag a commit whose tests passed and push the tag: `v0.1.0` is on the merge of pull request 4.
  - [x] Switch the README quick start, and the skill's install line, to `pipx install recover-anything` (done just before the first tag, so the PyPI page shows it).
  - [x] Release page on GitHub for `v0.1.0`, with notes (13 November 2026).
  - For the next release: raise `version` in `pyproject.toml`, merge that, then tag the merged commit `vX.Y.Z` and push the tag. PyPI never takes the same version twice. Then add a release page with `gh release create vX.Y.Z --verify-tag`.
- [x] Add a short demo GIF of a recovery at the top of the README: `docs/demo.gif`, a real run on a simulated card, made with `tools/make_demo_gif.py` (1 December 2026). Swap in a recording of a real card after step 1.
- [x] Issue templates: "Real card report", which asks for `triage` output (it holds no file names or contents), and "Bug" (`.github/ISSUE_TEMPLATE/`).
- [ ] Launch posts: Show HN, r/photography, r/datarecovery and r/ClaudeAI, plus awesome lists for Claude Code skills and forensics. Drafts exist outside the repo; none is posted. Post after the real-card test (step 1).

### 3. Roadmap

- Win back proofs for split videos and HEIC photos (lost to the stand-in rule, 23 November). Not by dates (see Tried and dropped): it needs evidence that no clock or copy can fake.
- Proving MP3 joins after a format, where the clusters between pieces could be other songs': a VBR song's Xing table of contents says roughly where each percent of it lies. (The padding pattern is weaker than it looks: see Tried and dropped.)
- Faster checking, for example an optional native JPEG decoder used only when installed, keeping zero required dependencies.
- Better photo rebuilding (see limitation 3).
- RAW reassembly, and reassembly for videos whose index is gone.
- Phone backups and chat apps; an MCP server; a small desktop app.

## Debugging recipes

**Why did a stress card miss a file?**

```bash
python tools/debug_card.py 11                          # seed 11, as in selftest --stress
python tools/debug_card.py 11 --explain IMG_0050.JPG    # explain a file even if it was recovered
```

It prints each missed file's real cluster pieces, which file last wrote the clusters around each break, and what was found at its first cluster.

**Trace the photo rebuilder's decisions.** Wrap `_Assembler.run`, `_Assembler._fix` and `_Assembler._search` in `recover_anything/reassemble.py`, then run `scan()`:

```python
from recover_anything import reassemble as R
orig = R._Assembler._search
def search(self, dec, path, buf, states, j, rejected, mine):
    got = orig(self, dec, path, buf, states, j, rejected, mine)
    print("slot", j, "after cluster", path[j - 1], "->", got)
    return got
R._Assembler._search = search
```

**Root-only guard tests (Linux):** `sudo .venv/bin/python -m pytest -q tests/test_safety.py`.

**CI:** `gh run list` and `gh run view <id> --log-failed`.

## How we got here

1. **The idea.** It was picked from the idea list as the most promising open-source project. An early experiment showed carving recovers deleted and formatted cards fine, but only 1 of 30 fragmented photos. That fragmentation problem became the focus.
2. **v0.1 (built in the cloud session):**
   - FAT/exFAT parsing with deleted entries and folders that survive a format.
   - Every-sector carving for 8 format families.
   - The pure-Python JPEG decoder, photo and video rebuilding, and the simulated cards and self-test.
   - `hunt`, the report and the agent skill.
3. **Review 1.** The save guard was rebuilt on device identity and made fail-closed, and the parsers were hardened against fuzzing (`e662cc6`).
4. **Review 2 and the stress misses.** These were fixed in `881f50f` through `73dcd4f` (see the table above). This handoff came after them.
