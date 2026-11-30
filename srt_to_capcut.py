"""
SRT -> CapCut: time a CapCut timeline to a voice-over's subtitle file.

Works with the CapCut 5.x/6.x project layout (draft_info.json + Timelines/<id>/).
- Pick a project from CapCut's project list (root_meta_info.json) or browse to one
- Clip i on the video track starts with SRT line i and lasts until line i+1 starts
  * photos: the source length simply matches the new length
  * videos: the speed is adjusted between 0.4x and 2.0x (also written to materials.speeds)
- Adds a text track "SRT_subtitles" with one caption per line. Running it again
  replaces only that track and keeps any other text tracks
- Writes both the root draft_info.json and Timelines/<id>/draft_info.json,
  with a .pre_srt.bak backup of each file next to it
"""

import copy, glob, json, os, re, shutil, subprocess, platform, time, uuid
import tkinter as tk
from tkinter import filedialog, messagebox

MIN_SPEED = 0.4
MAX_SPEED = 2.0
TRACK_NAME = "SRT_subtitles"


def gen_id():
    return str(uuid.uuid4()).upper()

def timecode_to_us(tc: str) -> int:
    tc = tc.strip().replace(",", ".").replace(";", ".")
    h, m, rest = tc.split(":")
    s, ms = (rest.split(".") + ["0"])[:2]
    return ((int(h)*3600 + int(m)*60 + int(s))*1000 + int(ms)) * 1000

def parse_srt(path: str):
    with open(path, encoding="utf-8-sig") as f:
        raw = f.read().replace("\r\n", "\n")
    pattern = re.compile(
        r"\d+\s*\n(\d{2}:\d{2}:\d{2}[,;\.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,;\.]\d{3})\s*\n([\s\S]*?)(?=\n\s*\n\d+\s*\n|\Z)",
        re.MULTILINE)
    entries = []
    for m in pattern.finditer(raw.strip()):
        s, e, txt = m.groups()
        su, eu = timecode_to_us(s), timecode_to_us(e)
        entries.append({"start_us": su, "end_us": eu, "duration_us": eu-su,
                        "text": txt.strip().replace("\n", " ")})
    return entries

def default_capcut_dir():
    if platform.system() == "Windows":
        p = os.path.expandvars(r"%USERPROFILE%\AppData\Local\CapCut\User Data\Projects\com.lveditor.draft")
    else:
        p = os.path.expanduser("~/Movies/CapCut/User Data/Projects/com.lveditor.draft")
    return p if os.path.exists(p) else ""

def load_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)

def list_projects(capcut_dir):
    projects = []
    if not os.path.isdir(capcut_dir):
        return projects
    root_meta = os.path.join(capcut_dir, "root_meta_info.json")
    if os.path.exists(root_meta):
        try:
            for d in load_json(root_meta).get("all_draft_store", []):
                # the absolute path stored there is wrong if the folder was moved: rebuild it from the name
                name = d.get("draft_name", "?")
                folder = d.get("draft_fold_path", "")
                if not os.path.isdir(folder):
                    folder = os.path.join(capcut_dir, os.path.basename(folder))
                if os.path.isdir(folder):
                    projects.append((name, folder))
            if projects:
                projects.sort(key=lambda x: os.path.getmtime(x[1]), reverse=True)
                return projects
        except Exception:
            pass
    for item in os.listdir(capcut_dir):
        folder = os.path.join(capcut_dir, item)
        if not os.path.isdir(folder):
            continue
        if any(os.path.exists(os.path.join(folder, f))
               for f in ("draft_info.json", "draft_content.json")):
            projects.append((item, folder))
    projects.sort(key=lambda x: os.path.getmtime(x[1]), reverse=True)
    return projects

def find_draft_files(folder):
    """Every timeline file of a project: root + Timelines/*/ (newer CapCut) or draft_content.json (older)."""
    cands = [os.path.join(folder, "draft_info.json"),
             os.path.join(folder, "draft_content.json")]
    cands += sorted(glob.glob(os.path.join(folder, "Timelines", "*", "draft_info.json")))
    cands += sorted(glob.glob(os.path.join(folder, "Timelines", "*", "draft_content.json")))
    out = []
    for p in cands:
        if not os.path.exists(p):
            continue
        try:
            if "tracks" in load_json(p):
                out.append(p)
        except Exception:
            pass  # encrypted or not JSON: skip it
    return out


# -- Text builders -----------------------------------------------------------

def _legacy_text(e, mid):
    txt = e["text"]
    content_obj = {"styles": [{"fill": {"alpha": 1, "content": {"render_type": "solid",
                       "solid": {"alpha": 1.0, "color": [1.0, 1.0, 1.0]}}},
                   "font": {"id": "", "path": ""}, "size": 8.0, "range": [0, len(txt)]}],
                   "text": txt}
    mat = {"id": mid, "type": "subtitle", "content": json.dumps(content_obj, ensure_ascii=False),
           "base_content": "", "alignment": 1, "font_size": 8.0, "text_color": "#FFFFFF",
           "line_spacing": 0.02, "line_max_width": 0.82, "global_alpha": 1.0,
           "words": {"start_time": [], "end_time": [], "text": []}}
    seg = {"id": gen_id(), "material_id": mid, "source_timerange": None,
           "speed": 1.0, "volume": 1.0, "visible": True, "extra_material_refs": [],
           "clip": {"alpha": 1.0, "flip": {"horizontal": False, "vertical": False},
                    "rotation": 0.0, "scale": {"x": 1.0, "y": 1.0},
                    "transform": {"x": 0.0, "y": -0.8}},
           "common_keyframes": [], "keyframe_refs": [], "render_index": 14000}
    return mat, seg

def build_text(draft, e, tpl_mat, tpl_seg):
    """(material, segment) for one SRT line; copies the style of an existing caption if the project has one."""
    mid = gen_id()
    if tpl_mat is None or tpl_seg is None:
        mat, seg = _legacy_text(e, mid)
    else:
        mat, seg = copy.deepcopy(tpl_mat), copy.deepcopy(tpl_seg)
        mat["id"] = mid
        try:
            c = json.loads(mat["content"])
            style = c["styles"][0]
            style["range"] = [0, len(e["text"])]
            c["styles"] = [style]
            c["text"] = e["text"]
            mat["content"] = json.dumps(c, ensure_ascii=False)
        except Exception:
            mat["content"] = _legacy_text(e, mid)[0]["content"]
        mat["words"] = {"start_time": [], "end_time": [], "text": []}
        if "current_words" in mat:
            mat["current_words"] = {"start_time": [], "end_time": [], "text": []}
        seg["id"] = gen_id()
        seg["material_id"] = mid
        seg["extra_material_refs"] = []
        seg["keyframe_refs"] = []
        seg["common_keyframes"] = []
    seg["target_timerange"] = {"start": e["start_us"], "duration": e["duration_us"]}
    return mat, seg


# -- Core ---------------------------------------------------------------------

def patch_video_track(draft, entries, log):
    tracks = draft.get("tracks", [])
    video_track = next((t for t in tracks if t.get("type") == "video"), None)
    if not video_track:
        raise ValueError("No video track found.")
    segs = video_track.get("segments", [])
    if not segs:
        raise ValueError("The project has no clips or photos yet. Add them in CapCut first.")

    mats = draft.get("materials", {})
    vid_by_id = {m["id"]: m for m in mats.get("videos", [])}
    speed_by_id = {m["id"]: m for m in mats.get("speeds", [])}

    n = min(len(segs), len(entries))
    speeds = []
    for i in range(n):
        seg, e = segs[i], entries[i]
        start_us = e["start_us"]
        # run until the next SRT line starts so there are no gaps; the last line keeps its own length
        dur_us = (entries[i+1]["start_us"] - start_us) if i + 1 < len(entries) else e["duration_us"]
        if dur_us <= 0:
            log(f"  [{i+1:03d}] length <= 0, skipped")
            continue

        m = vid_by_id.get(seg.get("material_id"), {})
        label = "="
        if m.get("type") == "photo":
            seg["source_timerange"] = {"start": 0, "duration": dur_us}
            seg["speed"] = 1.0
        else:
            src = seg.get("source_timerange") or {"start": 0, "duration": dur_us}
            # the clip's real content length decides the new speed
            content_us = src["duration"]
            speed = max(MIN_SPEED, min(MAX_SPEED, content_us / dur_us))
            new_src = int(round(dur_us * speed))
            full = m.get("duration")
            if full and src.get("start", 0) + new_src > full:
                new_src = max(1, full - src.get("start", 0))
                speed = new_src / dur_us
            src["duration"] = new_src
            seg["source_timerange"] = src
            seg["speed"] = speed
            for ref in seg.get("extra_material_refs", []):
                if ref in speed_by_id:
                    speed_by_id[ref]["speed"] = speed
            speeds.append(speed)
            label = f"{speed:.2f}x"
        seg["target_timerange"] = {"start": start_us, "duration": dur_us}
        log(f"  [{i+1:03d}] {start_us/1e6:7.2f}s -> {(start_us+dur_us)/1e6:7.2f}s  [{label}]  {e['text'][:40]}")

    if len(segs) < len(entries):
        log(f"Warning: {len(entries)-len(segs)} clips short. The last {len(entries)-n} SRT lines get captions but no picture.")
    elif len(segs) > len(entries):
        log(f"Warning: {len(segs)-len(entries)} more clips than SRT lines. The extra clips keep their old position and may overlap.")
    if speeds:
        log(f"Video speed: min={min(speeds):.2f}x avg={sum(speeds)/len(speeds):.2f}x max={max(speeds):.2f}x")


def patch_text_track(draft, entries, replace_all):
    tracks = draft["tracks"]
    mats = draft.setdefault("materials", {})
    texts = mats.setdefault("texts", [])

    # take the caption style from an existing text (before removing anything)
    tpl_mat = tpl_seg = None
    for t in tracks:
        if t.get("type") == "text" and t.get("segments"):
            sg = t["segments"][0]
            m = next((x for x in texts if x["id"] == sg.get("material_id")), None)
            if m:
                tpl_mat, tpl_seg = m, sg
                break
    tpl_track = next((t for t in tracks if t.get("type") == "text"), None)

    drop = [t for t in tracks if t.get("type") == "text" and
            (replace_all or t.get("name") == TRACK_NAME)]
    drop_mats = {s.get("material_id") for t in drop for s in t.get("segments", [])}
    tracks[:] = [t for t in tracks if t not in drop]
    texts[:] = [m for m in texts if m["id"] not in drop_mats]

    pairs = [build_text(draft, e, tpl_mat, tpl_seg) for e in entries]
    top = max([s.get("render_index", 0) for t in tracks for s in t.get("segments", [])] + [0]) + 1
    top_track = max([s.get("track_render_index", 0) for t in tracks for s in t.get("segments", [])] + [0]) + 1
    for mat, seg in pairs:
        seg["render_index"] = top
        seg["track_render_index"] = top_track
    texts.extend(m for m, _ in pairs)
    tracks.append({"attribute": (tpl_track or {}).get("attribute", 0),
                   "flag": (tpl_track or {}).get("flag", 0),
                   "id": gen_id(), "is_default_name": False, "name": TRACK_NAME,
                   "segments": [s for _, s in pairs], "type": "text"})
    return len(drop)


def total_duration(draft):
    return max([s["target_timerange"]["start"] + s["target_timerange"]["duration"]
                for t in draft["tracks"] for s in t.get("segments", [])
                if s.get("target_timerange")] + [0])


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def apply_srt(project_folder, entries, log, replace_all_text=False):
    files = find_draft_files(project_folder)
    if not files:
        raise FileNotFoundError("No readable draft_info.json / draft_content.json found "
                                "(the project may be encrypted).")
    if not entries:
        raise ValueError("The SRT file has no lines.")
    log(f"{len(files)} timeline file(s): " + ", ".join(os.path.relpath(p, project_folder) for p in files))

    total_us = 0
    for idx, path in enumerate(files):
        rel = os.path.relpath(path, project_folder)
        bak = path + ".pre_srt.bak"
        if not os.path.exists(bak):
            shutil.copy2(path, bak)
            log(f"Backup: {rel} -> .pre_srt.bak")
        draft = load_json(path)
        # detailed log for the first file only
        quiet = (lambda *_: None) if idx else log
        video = next((t for t in draft["tracks"] if t.get("type") == "video"), None)
        quiet(f"{len(video['segments']) if video else 0} clips  |  {len(entries)} SRT lines")
        patch_video_track(draft, entries, quiet)
        removed = patch_text_track(draft, entries, replace_all_text)
        if idx == 0 and removed:
            log(f"Replaced {removed} old text track(s)")
        total_us = max(total_us, total_duration(draft))
        draft["duration"] = total_us
        write_json(path, draft)
        log(f"Saved {rel}")

    # root_meta_info.json: CapCut's project list (modified time and length)
    root_meta = os.path.join(os.path.dirname(project_folder), "root_meta_info.json")
    if os.path.exists(root_meta):
        try:
            info = load_json(root_meta)
            for d in info.get("all_draft_store", []):
                if os.path.basename(d.get("draft_fold_path", "")) == os.path.basename(project_folder):
                    d["tm_draft_modified"] = int(time.time() * 1_000_000)
                    d["tm_duration"] = total_us
            write_json(root_meta, info)
            log("Updated root_meta_info.json")
        except Exception as ex:
            log(f"Warning: could not update root_meta_info.json: {ex}")
    log(f"Total length: {total_us/1e6:.1f}s")
    return project_folder


def capcut_running():
    try:
        if platform.system() == "Darwin":
            return subprocess.run(["pgrep", "-x", "CapCut"], capture_output=True).returncode == 0
        if platform.system() == "Windows":
            out = subprocess.run(["tasklist"], capture_output=True, text=True).stdout
            return "CapCut.exe" in out
    except Exception:
        pass
    return False

def open_folder(path):
    try:
        if platform.system() == "Windows": os.startfile(path)
        elif platform.system() == "Darwin": subprocess.Popen(["open", path])
        else: subprocess.Popen(["xdg-open", path])
    except Exception:
        pass


# -- GUI ----------------------------------------------------------------------

BG="#1e1e2e"; CARD="#2a2a3e"; ACCENT="#7c6af7"; FG="#e0e0ff"; MUTED="#9090aa"; GREEN="#66ff99"; RED="#ff7070"

class App:
    def __init__(self, root):
        self.root = root
        root.title("SRT -> CapCut")
        root.geometry("700x600")
        root.resizable(False, False)
        root.configure(bg=BG)
        self.srt_path = tk.StringVar()
        self.proj_folder = tk.StringVar()
        self.replace_all = tk.BooleanVar(value=False)
        self._dir = default_capcut_dir()
        self._projects = []
        self._build()
        self._reload()

    def _build(self):
        hdr = tk.Frame(self.root, bg=ACCENT, pady=12)
        hdr.pack(fill="x")
        tk.Label(hdr, text="SRT -> CapCut", font=("Arial",14,"bold"), bg=ACCENT, fg="white").pack()
        tk.Label(hdr, text="Pick a project -> time its clips to the SRT and add the subtitles",
                 font=("Arial",9), bg=ACCENT, fg="#ddd").pack()

        body = tk.Frame(self.root, bg=BG, padx=20, pady=10)
        body.pack(fill="both", expand=True)

        f1 = tk.LabelFrame(body, text="  SRT file  ", bg=BG, fg=MUTED, font=("Arial",9), bd=1, relief="groove")
        f1.pack(fill="x", pady=(0,8))
        r = tk.Frame(f1, bg=BG); r.pack(fill="x", padx=8, pady=6)
        tk.Entry(r, textvariable=self.srt_path, width=52, bg=CARD, fg=FG, insertbackground=FG,
                 relief="flat", font=("Arial",10)).pack(side="left", padx=(0,6))
        tk.Button(r, text="Choose...", command=self._pick_srt, highlightbackground=BG,
                  padx=10, font=("Arial",9)).pack(side="left")
        self.srt_lbl = tk.Label(f1, text="", bg=BG, fg=GREEN, font=("Arial",8), anchor="w")
        self.srt_lbl.pack(fill="x", padx=10, pady=(0,4))

        f2 = tk.LabelFrame(body, text="  CapCut project  ", bg=BG, fg=MUTED, font=("Arial",9), bd=1, relief="groove")
        f2.pack(fill="x", pady=(0,8))

        r2 = tk.Frame(f2, bg=BG); r2.pack(fill="x", padx=8, pady=(6,2))
        tk.Label(r2, text="Project:", bg=BG, fg=FG, font=("Arial",10,"bold")).pack(side="left", padx=(0,8))
        self.pvar = tk.StringVar(value="-- choose --")
        self.pmenu = tk.OptionMenu(r2, self.pvar, "-- choose --")
        self.pmenu.config(width=28)
        self.pmenu.pack(side="left", padx=(0,6))
        tk.Button(r2, text="Refresh", command=self._reload, highlightbackground=BG).pack(side="left")

        r3 = tk.Frame(f2, bg=BG); r3.pack(fill="x", padx=8, pady=(2,6))
        tk.Label(r3, text="Or browse:", bg=BG, fg=MUTED, font=("Arial",9)).pack(side="left", padx=(0,6))
        tk.Entry(r3, textvariable=self.proj_folder, width=42, bg=CARD, fg=FG,
                 insertbackground=FG, relief="flat", font=("Arial",9)).pack(side="left", padx=(0,6))
        tk.Button(r3, text="Browse...", command=self._pick_folder, highlightbackground=BG,
                  padx=8, font=("Arial",9)).pack(side="left")

        self.proj_lbl = tk.Label(f2, text="", bg=BG, fg=GREEN, font=("Arial",8), anchor="w")
        self.proj_lbl.pack(fill="x", padx=10, pady=(0,4))

        tk.Checkbutton(body, text="Remove ALL existing text tracks (default: keep them, replace only \"SRT_subtitles\")",
                       variable=self.replace_all, bg=BG, fg=FG, selectcolor=CARD,
                       activebackground=BG, activeforeground=FG, font=("Arial",9),
                       anchor="w").pack(fill="x", pady=(0,6))

        fl = tk.LabelFrame(body, text="  Log  ", bg=BG, fg=MUTED, font=("Arial",9), bd=1, relief="groove")
        fl.pack(fill="both", expand=True, pady=(0,8))
        self.log_box = tk.Text(fl, height=9, bg="#12121e", fg="#cceeff",
                               font=("Menlo",9), relief="flat", state="disabled")
        self.log_box.pack(fill="both", padx=4, pady=4)

        tk.Button(self.root, text="Apply SRT to project",
                  font=("Arial",12,"bold"), highlightbackground=BG, pady=8,
                  command=self._run).pack(pady=10, ipadx=30)

    def _pick_srt(self):
        p = filedialog.askopenfilename(title="Choose an SRT file",
            filetypes=[("SRT","*.srt"),("All","*.*")])
        if not p: return
        self.srt_path.set(p)
        try:
            e = parse_srt(p)
            self.srt_lbl.config(text=f"{len(e)} lines  |  ends at {e[-1]['end_us']/1e6:.1f}s", fg=GREEN)
        except Exception as ex:
            self.srt_lbl.config(text=f"Problem: {ex}", fg=RED)

    def _reload(self):
        self._projects = list_projects(self._dir)
        menu = self.pmenu["menu"]
        menu.delete(0, "end")
        menu.add_command(label="-- choose --", command=lambda: self.pvar.set("-- choose --"))
        if not self._projects:
            self._log("No projects found. Browse to one instead.")
            return
        for name, folder in self._projects:
            menu.add_command(label=name, command=lambda n=name, f=folder: self._sel(n, f))
        self._log(f"Found {len(self._projects)} project(s)")

    def _sel(self, name, folder):
        self.pvar.set(name)
        self.proj_folder.set(folder)
        self._check(folder)

    def _pick_folder(self):
        p = filedialog.askdirectory(title="Choose a CapCut project folder",
                                    initialdir=self._dir or os.path.expanduser("~"))
        if not p: return
        self.proj_folder.set(p)
        self.pvar.set("(browsed)")
        self._check(p)

    def _check(self, folder):
        files = find_draft_files(folder)
        if not files:
            self.proj_lbl.config(text="No readable draft_info.json found", fg=RED)
            return
        try:
            d = load_json(files[0])
            vt = next((t for t in d.get("tracks", []) if t.get("type") == "video"), None)
            n = len(vt.get("segments", [])) if vt else 0
            self.proj_lbl.config(text=f"{n} clips on the timeline  |  {len(files)} timeline file(s)", fg=GREEN)
        except Exception as ex:
            self.proj_lbl.config(text=f"Problem: {ex}", fg=RED)

    def _log(self, msg):
        self.log_box.config(state="normal")
        self.log_box.insert("end", msg + "\n")
        self.log_box.see("end")
        self.log_box.config(state="disabled")
        self.root.update()

    def _run(self):
        srt = self.srt_path.get().strip()
        folder = self.proj_folder.get().strip()
        if not srt or not os.path.exists(srt):
            messagebox.showerror("Error", "Choose an SRT file first."); return
        if not folder or not os.path.isdir(folder):
            messagebox.showerror("Error", "Choose a CapCut project first."); return
        if capcut_running() and not messagebox.askyesno(
                "CapCut is open",
                "CapCut is running and may overwrite these changes when it closes the project.\n\n"
                "Quit CapCut first (Cmd+Q). Continue anyway?"):
            return

        self._log("-"*44)
        try:
            entries = parse_srt(srt)
        except Exception as ex:
            messagebox.showerror("SRT error", str(ex)); return

        try:
            apply_srt(folder, entries, self._log, self.replace_all.get())
        except Exception as ex:
            messagebox.showerror("Error", str(ex))
            self._log(f"Failed: {ex}"); return

        self._log("-"*44)
        if messagebox.askyesno("Done",
            "Done.\n\n"
            "Open the project in CapCut: the clips are timed to the SRT and the subtitles are added.\n"
            "(The original is saved as .pre_srt.bak next to each draft_info.json.)\n\n"
            "Open the project folder?"):
            open_folder(folder)


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
