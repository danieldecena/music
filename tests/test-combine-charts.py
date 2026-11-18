#!/usr/bin/env python3
"""
Tests for Scripts/combine_charts.py: a guitar-only chart merged into the song's full-mix chart.
Hand-rolled assertions, stdlib only:

    /opt/homebrew/bin/python3 tests/test-combine-charts.py
"""

import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "Scripts"))

import combine_charts as cc

_passed = 0
_failed = 0


def check(cond: bool, what: str) -> None:
    global _passed, _failed
    if cond:
        _passed += 1
        print(f"ok: {what}")
    else:
        _failed += 1
        print(f"FAIL: {what}")


MIX = """# Chords -- 10 WALKING AWAY.m4a
# key F  87.99 BPM  4 bars  start 0.313 s
# chords from Logic Pro Chord ID
1\tD#maj7
2\tF
2.3\tD#maj7
3\tGm7
4\tD#maj7
"""

GUITAR = """# Chords -- 10 WALKING AWAY.m4a
# key F  88.04 BPM  4 bars  start 0.114 s
# chords from Logic Pro Chord ID
1\tD#
1.3\tF
2\t-
3\t-
4\tD#
"""

out = cc.combine(GUITAR, MIX).splitlines()

check(
    out[0] == "# Chords -- 10 WALKING AWAY.m4a", "title line comes from the mix chart"
)
check(
    out[1] == "# key F  87.99 BPM  4 bars  start 0.313 s",
    "tempo line comes from the mix chart",
)
check(out[2] == cc.GUITAR_NOTE, "source line says guitar first, mix where it rests")
check(
    out[2].startswith("# chords from Logic Pro Chord ID"),
    "source line still marks a Logic chart",
)
check(
    out[3:5] == ["1\tD#", "1.3\tF"],
    "a guitar bar keeps its chord and its beat-3 change",
)
check(
    out[5:7] == ["2\tF", "2.3\tD#"],
    "a rest bar takes the mix chord; D#maj7 becomes the guitar's D#",
)
check(out[7] == "3\tGm7", "a root the guitar never plays keeps the mix chord")
check(out[8] == "4\tD#", "the guitar chord wins over the mix chord")
check(len(out) == 9, "no extra lines")

# A rest bar whose beat-3 chord the guitar plays keeps that chord; the first half is the mix's.
g_mid = GUITAR.replace("2\t-\n", "2\t-\n2.3\tA#\n")
o2 = cc.combine(g_mid, MIX).splitlines()
check(o2[5:7] == ["2\tF", "2.3\tA#"], "a rest bar keeps the guitar's beat-3 chord over the mix's")
check(cc.guitar_bar_count(g_mid, MIX) == 3, "a bar with only a beat-3 guitar chord counts as from the guitar")
check(cc.guitar_bar_count(GUITAR, MIX) == 2, "guitar_bar_count counts the bars the guitar plays")

check(cc.root("D#maj7") == "D#", "root of D#maj7")
check(cc.root("Gm7/D") == "G", "root of a slash chord")
check(cc.root("-") == "", "no-chord has no root")

check(cc.tempo(MIX) == (87.99, 0.313), "tempo() reads bpm and start")
check(
    cc.tempo("# Chords -- x\n# key F  90 BPM  4 bars\n") == (90.0, 0.0),
    "tempo() reads a line with no start as start 0.0",
)

# The CLI keeps the old chart once and refuses charts of different lengths.
with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    song = t / "10 WALKING AWAY chords.txt"
    guitar = t / "10 WALKING AWAY guitar chords.txt"
    song.write_text(MIX)
    guitar.write_text(GUITAR)
    script = str(REPO / "Scripts/combine_charts.py")
    r = subprocess.run(
        [sys.executable, script, str(guitar), str(song)], capture_output=True, text=True
    )
    check(
        r.returncode == 0, f"CLI writes the merged chart (stderr {r.stderr.strip()!r})"
    )
    check(
        (t / "10 WALKING AWAY chords (mix).txt").read_text() == MIX,
        "CLI keeps the old chart as (mix)",
    )
    check(song.read_text() == cc.combine(GUITAR, MIX), "CLI writes combine()'s result")
    r = subprocess.run(
        [sys.executable, script, str(guitar), str(song)], capture_output=True, text=True
    )
    check(
        (t / "10 WALKING AWAY chords (mix).txt").read_text() == MIX,
        "a second run does not overwrite (mix)",
    )
    guitar.write_text(GUITAR.replace("4 bars", "5 bars") + "5\tF\n")
    r = subprocess.run(
        [sys.executable, script, str(guitar), str(song)], capture_output=True, text=True
    )
    check(r.returncode == 1, "CLI refuses charts with different bar counts")
    check("bars" in r.stdout + r.stderr, "and says it is the bar count")

    # Re-run after a first merge: the input is (mix), never the merged chart.
    guitar.write_text(GUITAR)
    mixfile = t / "10 WALKING AWAY chords (mix).txt"
    song.write_text(MIX)
    mixfile.unlink()
    subprocess.run([sys.executable, script, str(guitar), str(song)], capture_output=True, text=True)
    guitar2 = GUITAR.replace("1\tD#\n1.3\tF\n2\t-\n3\t-\n4\tD#\n", "1\t-\n2\t-\n3\t-\n4\tF\n")
    guitar.write_text(guitar2)
    r = subprocess.run([sys.executable, script, str(guitar), str(song)], capture_output=True, text=True)
    check(r.returncode == 0, f"a re-run with a changed guitar chart succeeds ({r.stdout.strip()!r})")
    check(song.read_text() == cc.combine(guitar2, MIX), "a re-run merges against (mix), not the merged chart")
    check(mixfile.read_text() == MIX, "and leaves (mix) as it was")

    # A new full-mix chart dropped over a merged one refreshes (mix).
    guitar.write_text(GUITAR)
    mix2 = MIX.replace("Gm7", "Cm7")
    song.write_text(mix2)
    r = subprocess.run([sys.executable, script, str(guitar), str(song)], capture_output=True, text=True)
    check(r.returncode == 0, "a fresh full-mix chart over a merged one is merged")
    check(mixfile.read_text() == mix2, "and replaces (mix) with the new full-mix chart")
    check(song.read_text() == cc.combine(GUITAR, mix2), "and merges against the new chart")

    # A merged chart with no (mix) backup is refused.
    mixfile.unlink()
    before = song.read_text()
    r = subprocess.run([sys.executable, script, str(guitar), str(song)], capture_output=True, text=True)
    check(r.returncode == 1 and song.read_text() == before, "a merged chart with no (mix) is refused, unchanged")
    check("missing" in r.stdout + r.stderr, "and says (mix) is missing")

    # Charts on different time grids are refused: bars are paired by number.
    song.write_text(mix2)
    mixfile.write_text(mix2)
    far = GUITAR.replace("start 0.114 s", "start 0.900 s")
    guitar.write_text(far)
    r = subprocess.run([sys.executable, script, str(guitar), str(song)], capture_output=True, text=True)
    out_text = r.stdout + r.stderr
    check(r.returncode == 1, "CLI refuses a guitar chart whose start is over half a beat off")
    check(song.read_text() == mix2, "and leaves the song chart unchanged")
    check("0.900" in out_text and "0.313" in out_text, "and names both starts")
    fast = GUITAR.replace("88.04 BPM", "90.63 BPM")
    guitar.write_text(fast)
    r = subprocess.run([sys.executable, script, str(guitar), str(song)], capture_output=True, text=True)
    check(r.returncode == 1 and song.read_text() == mix2, "CLI refuses a tempo whose last bar lands over half a beat off, song chart unchanged")
    check("90.63" in r.stdout + r.stderr and "87.99" in r.stdout + r.stderr, "and names both tempos")
    guitar.write_text(GUITAR)
    r = subprocess.run([sys.executable, script, str(guitar), str(song)], capture_output=True, text=True)
    check(r.returncode == 0, "the fixtures' small tempo and start differences still merge")

    # A small tempo difference still drifts over a whole song: the last bar is what is compared.
    def long_chart(bpm, start, chord="D#"):
        rows = "".join(f"{b}\t{chord}\n" for b in range(1, 90))
        return f"# Chords -- long.m4a\n# key F  {bpm} BPM  89 bars  start {start} s\n# chords from Logic Pro Chord ID\n{rows}"

    lsong = t / "long chords.txt"
    lguitar = t / "long guitar chords.txt"
    lmix = t / "long chords (mix).txt"
    lmix_text = long_chart("87.99", "0.313", "D#maj7")
    lsong.write_text(lmix_text)
    lguitar.write_text(long_chart("89.74", "0.313"))
    r = subprocess.run([sys.executable, script, str(lguitar), str(lsong)], capture_output=True, text=True)
    o = r.stdout + r.stderr
    check(r.returncode == 1 and lsong.read_text() == lmix_text, "an 89-bar pair at 87.99 vs 89.74 BPM, same start, is refused unchanged")
    check(not lmix.exists(), "and writes no (mix) backup")
    g_end = 0.313 + 88 * 240 / 89.74
    m_end = 0.313 + 88 * 240 / 87.99
    check(f"{g_end:.3f}" in o and f"{m_end:.3f}" in o, f"and names both last-bar times ({o.strip()!r})")
    lguitar.write_text(long_chart("88.04", "0.114"))
    r = subprocess.run([sys.executable, script, str(lguitar), str(lsong)], capture_output=True, text=True)
    check(r.returncode == 0, f"an 89-bar pair at the real WALKING AWAY tempos (88.04/0.114 vs 87.99/0.313) merges ({r.stdout.strip()!r})")
    check("89 of 89 bars from the guitar" in r.stdout, "and the success line says how many bars came from the guitar")

    # A guitar chart with no chord in any bar is refused, nothing written.
    nolsong = t / "quiet chords.txt"
    nolguitar = t / "quiet guitar chords.txt"
    nolsong.write_text(MIX)
    nolguitar.write_text(GUITAR.replace("1\tD#\n1.3\tF\n", "1\t-\n").replace("4\tD#", "4\t-"))
    r = subprocess.run([sys.executable, script, str(nolguitar), str(nolsong)], capture_output=True, text=True)
    check(r.returncode == 1 and nolsong.read_text() == MIX, "a guitar chart with no chords is refused, song chart unchanged")
    check("no guitar chords" in r.stdout + r.stderr, "and says Logic found no guitar chords")
    check(not (t / "quiet chords (mix).txt").exists(), "and writes no (mix) backup")

    # A song chart not named "* chords.txt" is refused before anything is written.
    odd = t / "10 WALKING AWAY chart.txt"
    odd.write_text(MIX)
    r = subprocess.run([sys.executable, script, str(guitar), str(odd)], capture_output=True, text=True)
    check(r.returncode == 1, "a song chart not named '* chords.txt' is refused")
    check(odd.read_text() == MIX, "and is left unchanged")
    check("chords.txt" in r.stdout + r.stderr, "and the reason names the expected file name")

print(f"\n{_passed} passed, {_failed} failed")
sys.exit(1 if _failed else 0)
