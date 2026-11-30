"""Tests on a small synthetic CapCut project (no CapCut needed). Run: python -m pytest tests"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import srt_to_capcut as s  # noqa: E402

SRT = """1
00:00:00,000 --> 00:00:02,500
First line of the voice-over

2
00:00:03,000 --> 00:00:06,000
Second line,
over two lines

3
00:00:06,200 --> 00:00:08,000
Last line
"""


def make_project(tmp_path, extra_text=False):
    draft = {
        "duration": 0,
        "materials": {
            "videos": [
                {"id": "P1", "type": "photo"},
                {"id": "V1", "type": "video", "duration": 10_000_000},
                {"id": "P2", "type": "photo"},
            ],
            "speeds": [{"id": "S1", "speed": 1.0}],
            "texts": [],
        },
        "tracks": [{
            "type": "video", "id": "T1", "segments": [
                {"id": "a", "material_id": "P1", "target_timerange": {"start": 0, "duration": 5_000_000}},
                {"id": "b", "material_id": "V1", "extra_material_refs": ["S1"],
                 "source_timerange": {"start": 0, "duration": 4_000_000},
                 "target_timerange": {"start": 5_000_000, "duration": 4_000_000}},
                {"id": "c", "material_id": "P2", "target_timerange": {"start": 9_000_000, "duration": 5_000_000}},
            ]}],
    }
    if extra_text:
        draft["materials"]["texts"].append({"id": "X", "type": "text", "content": json.dumps({"text": "title", "styles": [{}]})})
        draft["tracks"].append({"type": "text", "name": "Title", "segments": [{"id": "x", "material_id": "X",
                                "target_timerange": {"start": 0, "duration": 1_000_000}}]})
    proj = tmp_path / "project"
    (proj / "Timelines" / "abc").mkdir(parents=True)
    for p in (proj / "draft_info.json", proj / "Timelines" / "abc" / "draft_info.json"):
        p.write_text(json.dumps(draft))
    srt = tmp_path / "voice.srt"
    srt.write_text(SRT)
    return proj, srt


def test_parse_srt(tmp_path):
    _, srt = make_project(tmp_path)
    e = s.parse_srt(str(srt))
    assert [x["start_us"] for x in e] == [0, 3_000_000, 6_200_000]
    assert e[1]["text"] == "Second line, over two lines"


def test_apply(tmp_path):
    proj, srt = make_project(tmp_path, extra_text=True)
    s.apply_srt(str(proj), s.parse_srt(str(srt)), lambda *_: None)
    for path in (proj / "draft_info.json", proj / "Timelines" / "abc" / "draft_info.json"):
        d = json.loads(path.read_text())
        segs = d["tracks"][0]["segments"]
        # each clip runs until the next line starts; the last keeps its own length
        assert [x["target_timerange"] for x in segs] == [
            {"start": 0, "duration": 3_000_000},
            {"start": 3_000_000, "duration": 3_200_000},
            {"start": 6_200_000, "duration": 1_800_000},
        ]
        # 4 s of video in 3.2 s -> 1.25x, also in materials.speeds
        assert abs(segs[1]["speed"] - 1.25) < 1e-9
        assert abs(d["materials"]["speeds"][0]["speed"] - 1.25) < 1e-9
        names = [t.get("name") for t in d["tracks"] if t["type"] == "text"]
        assert names == ["Title", "SRT_subtitles"]  # other text tracks are kept
        assert d["duration"] == 8_000_000
        assert Path(str(path) + ".pre_srt.bak").exists()


def test_rerun_replaces_only_subtitle_track(tmp_path):
    proj, srt = make_project(tmp_path, extra_text=True)
    entries = s.parse_srt(str(srt))
    s.apply_srt(str(proj), entries, lambda *_: None)
    s.apply_srt(str(proj), entries, lambda *_: None)
    d = json.loads((proj / "draft_info.json").read_text())
    assert [t.get("name") for t in d["tracks"] if t["type"] == "text"] == ["Title", "SRT_subtitles"]
    assert len(d["materials"]["texts"]) == 1 + len(entries)


def test_speed_is_clamped(tmp_path):
    proj, srt = make_project(tmp_path)
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nA\n\n2\n00:00:01,000 --> 00:00:01,500\nB\n\n3\n00:00:01,500 --> 00:00:02,000\nC\n")
    s.apply_srt(str(proj), s.parse_srt(str(srt)), lambda *_: None)
    seg = json.loads((proj / "draft_info.json").read_text())["tracks"][0]["segments"][1]
    assert seg["speed"] == s.MAX_SPEED  # 4 s into 0.5 s would be 8x
