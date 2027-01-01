"""Solitaire+ NPC Editor. Run this tool while the game is closed."""
from copy import deepcopy
from pathlib import Path
import random
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import npc_editor_model as model
from solitaireplus.career.fans import PUBLIC_APPEAL_TRAITS
from solitaireplus.career.ratings import CATEGORY_KEYS
from solitaireplus.npc.avatars import AVATAR_PARTS, OPTIONAL_PARTS, get_avatar_choices
from solitaireplus.npc.personality import TRAIT_NAMES, LEGACY_TRAITS, get_npc_traits

MONTHS = tuple(str(n) for n in range(1, 13))


class Editor:
    def __init__(self, root, store):
        self.root, self.store = root, store
        self.root.title("Solitaire+ | NPC Editor")
        self.root.geometry(f"{min(1100, root.winfo_screenwidth()-40)}x{min(730, root.winfo_screenheight()-100)}")
        self.root.minsize(850, 580)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.record = None
        self.active_id = None
        self.active_file = None
        self.baseline = None
        self.keys = []
        self.busy = False
        self.vars, self.traits, self.ratings, self.parts = {}, {}, {}, {}
        self.kind = tk.StringVar(value=model.CATEGORIES[0])
        self.add_kind = tk.StringVar(value=model.CATEGORIES[0])
        self.filter_kind = tk.StringVar(value="All")
        self.search = tk.StringVar()
        self.status = tk.StringVar(value="Choose an NPC or add a new one.")
        self.id_label = tk.StringVar(value="New NPC")
        self.portrait = tk.StringVar()
        self.photo = None
        self.avatar_meta = {}
        self.build()
        self.refresh()
        self.new(initial=True)

    def build(self):
        outer = ttk.Frame(self.root, padding=12)
        outer.pack(expand=True, fill="both")
        top = ttk.Frame(outer)
        top.pack(fill="x", pady=(0, 8))
        ttk.Label(top, text="NPC EDITOR", font=("Segoe UI", 19, "bold")).pack(side="left")
        ttk.Button(top, text="Save NPC", command=self.save).pack(side="right")
        ttk.Button(top, text="Randomize All", command=lambda: self.randomize("all")).pack(side="right", padx=8)
        panes = ttk.Panedwindow(outer, orient="horizontal")
        panes.pack(fill="both", expand=True)
        left, right = ttk.Frame(panes, padding=5), ttk.Frame(panes, padding=5)
        panes.add(left, weight=1)
        panes.add(right, weight=3)
        ttk.Label(left, text="Roster").pack(anchor="w")
        ttk.Combobox(left, textvariable=self.filter_kind, values=("All", *model.CATEGORIES),
                     state="readonly").pack(fill="x", pady=3)
        ttk.Entry(left, textvariable=self.search).pack(fill="x", pady=3)
        listing = ttk.Frame(left)
        listing.pack(expand=True, fill="both")
        scroll = ttk.Scrollbar(listing, orient="vertical")
        self.listbox = tk.Listbox(listing, exportselection=False, width=32, yscrollcommand=scroll.set)
        scroll.configure(command=self.listbox.yview)
        self.listbox.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.listbox.bind("<<ListboxSelect>>", self.select)
        self.filter_kind.trace_add("write", lambda *_: self.refresh())
        self.search.trace_add("write", lambda *_: self.refresh())
        ttk.Label(left, text="New NPC category").pack(anchor="w", pady=(12, 0))
        ttk.Combobox(left, textvariable=self.add_kind, values=model.CATEGORIES,
                     state="readonly").pack(fill="x", pady=3)
        ttk.Button(left, text="+ Add NPC", command=self.new).pack(fill="x", pady=3)
        ttk.Button(left, text="Delete selected NPC", command=self.delete).pack(fill="x")
        header = ttk.Frame(right)
        header.pack(fill="x")
        ttk.Label(header, textvariable=self.id_label, font=("Segoe UI", 11, "bold")).pack(side="left")
        self.kind_box = ttk.Combobox(header, textvariable=self.kind, values=model.CATEGORIES,
                                    state="readonly", width=14)
        self.kind_box.pack(side="right")
        self.kind_box.bind("<<ComboboxSelected>>", lambda _: self.preview())
        notebook = ttk.Notebook(right)
        notebook.pack(expand=True, fill="both", pady=(8, 0))
        details, behavior, art = [ttk.Frame(notebook, padding=12) for _ in range(3)]
        for panel, name in ((details, "Identity"), (behavior, "Personality & Ratings"), (art, "Portrait")):
            notebook.add(panel, text=name)
        details.columnconfigure(1, weight=1)
        fields = [
            ("name", "Name", None, False), ("country", "Country code", None, True),
            ("hometown", "Hometown", None, True), ("age", "Age", None, True),
            ("birthday_month", "Birthday month (1–12)", ("", *MONTHS), True),
            ("favorite_suit", "Favorite suit", model.SUITS, True),
            ("skill_tier", "Skill tier", model.TIERS, True),
            ("public_appeal", "Public appeal", ("", *PUBLIC_APPEAL_TRAITS), True)]
        for row, (key, label, choices, roll) in enumerate(fields):
            self.field(details, row, self.vars, key, label, choices, roll)
        ttk.Label(details, text="Biography").grid(row=8, column=0, sticky="nw", pady=5)
        self.bio = tk.Text(details, height=6, wrap="word", font=("Segoe UI", 10))
        self.bio.grid(row=8, column=1, columnspan=2, sticky="nsew", pady=5)
        details.rowconfigure(8, weight=1)
        ttk.Label(details, text="Prospect age and birthday apply at arrival when explicitly authored.",
                  wraplength=520).grid(row=9, column=0, columnspan=3, sticky="w", pady=6)
        behavior.columnconfigure(1, weight=1)
        self.field(behavior, 0, self.vars, "game_personality", "Playing style", tuple(LEGACY_TRAITS), True)
        for row, key in enumerate(TRAIT_NAMES, 1):
            self.field(behavior, row, self.traits, key, key.title() + " (1–10)", tuple(map(str, range(1,11))), True)
        ttk.Separator(behavior).grid(row=9, columnspan=3, sticky="ew", pady=6)
        ttk.Label(behavior, text="Initial ratings (blank = automatic)").grid(row=10, columnspan=3, sticky="w")
        for row, key in enumerate(CATEGORY_KEYS, 11):
            self.field(behavior, row, self.ratings, key, key.title(), None, False)
        ttk.Label(behavior, text="Applies when an NPC first enters a career; existing career ratings are preserved.",
                  wraplength=520).grid(row=14, columnspan=3, sticky="w", pady=6)
        art.columnconfigure(0, weight=1)
        art.columnconfigure(1, weight=1)
        self.image_label = ttk.Label(art, anchor="center", text="Portrait preview")
        self.image_label.grid(row=0, column=0, sticky="nsew", rowspan=12, padx=(0,12))
        for row, part in enumerate(AVATAR_PARTS):
            self.parts[part] = tk.StringVar()
            ttk.Label(art, text=part.title()).grid(row=row, column=1, sticky="w", pady=3)
            prefix = AVATAR_PARTS[part][1]
            options = [f"{prefix}_{n:02d}" for n in range(1,11)]
            if part in OPTIONAL_PARTS:
                options.insert(0, "")
            box = ttk.Combobox(art, textvariable=self.parts[part], values=options,
                               state="readonly", width=16)
            box.grid(row=row, column=2, sticky="ew", pady=3)
            box.bind("<<ComboboxSelected>>", self.use_layered)
        ttk.Button(art, text="Random layered portrait", command=lambda: self.randomize("avatar")).grid(row=9, column=1, columnspan=2, sticky="ew", pady=3)
        ttk.Button(art, text="Choose existing portrait file", command=self.choose_portrait).grid(row=10, column=1, columnspan=2, sticky="ew", pady=3)
        ttk.Button(art, text="Random existing portrait file", command=self.random_file).grid(row=11, column=1, columnspan=2, sticky="ew", pady=3)
        ttk.Label(art, textvariable=self.portrait, wraplength=540).grid(row=12, column=0, columnspan=3, sticky="w", pady=8)
        ttk.Button(art, text="Use layered portrait / Refresh", command=self.use_layered).grid(row=13, columnspan=3, sticky="ew")
        ttk.Label(outer, textvariable=self.status, wraplength=1000).pack(anchor="w", pady=(8,0))

    def field(self, panel, row, bank, key, label, choices, roll):
        var = bank[key] = tk.StringVar()
        ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", padx=(0,9), pady=3)
        widget = ttk.Entry(panel, textvariable=var) if choices is None else ttk.Combobox(
            panel, textvariable=var, values=choices, state="readonly")
        widget.grid(row=row, column=1, sticky="ew", pady=3)
        if roll:
            ttk.Button(panel, text="Random", command=lambda: self.randomize(key)).grid(row=row, column=2, padx=(6,0), pady=3)

    def refresh(self, select_id=None):
        self.busy = True
        try:
            self.keys = []
            self.listbox.delete(0, "end")
            query = self.search.get().strip().casefold()
            items = [(name, npc) for name, roster in self.store.rosters.items() for npc in roster]
            for fname, record in sorted(items, key=lambda item: item[1].get("name", "").casefold()):
                kind = model.category(record, fname)
                if self.filter_kind.get() not in ("All", kind):
                    continue
                if query and query not in (record.get("name","") + " " + record["id"] + " " + record.get("country","")).casefold():
                    continue
                self.keys.append((fname, record["id"]))
                self.listbox.insert("end", f"{record.get('name','')}  [{kind}]")
                if record["id"] == (select_id or self.active_id):
                    self.listbox.selection_set("end")
                    self.listbox.see("end")
        finally:
            self.busy = False

    def read_form(self):
        record = deepcopy(self.record)
        record.update({key: var.get().strip() for key, var in self.vars.items()})
        record["bio"] = self.bio.get("1.0", "end-1c")
        record["portrait"] = self.portrait.get()
        record["personality_traits"] = {**record.get("personality_traits", {}),
                                        **{key: var.get() for key,var in self.traits.items()}}
        record["initial_ratings"] = {key: var.get() for key,var in self.ratings.items()}
        record["avatar"] = {**self.avatar_meta, **{key: var.get() or None for key,var in self.parts.items()}}
        return record

    def snapshot(self):
        return self.kind.get(), self.read_form()

    def dirty(self):
        return self.record is not None and self.snapshot() != self.baseline

    def can_leave(self):
        if not self.dirty():
            return True
        return messagebox.askyesno("Unsaved NPC", "Discard the unsaved changes?", parent=self.root)

    def fill(self, record):
        for key,var in self.vars.items():
            value = record.get(key)
            var.set("" if value is None else str(value))
        traits = get_npc_traits(record)
        for key,var in self.traits.items():
            var.set(str(traits[key]))
        for key,var in self.ratings.items():
            var.set(str(record.get("initial_ratings", {}).get(key, "")))
        avatar = get_avatar_choices(record)
        self.avatar_meta = dict(record.get("avatar") or {})
        self.avatar_meta.update(version=avatar["version"], seed=avatar["seed"])
        for key,var in self.parts.items():
            var.set(avatar[key] or "")
        self.portrait.set(record.get("portrait") or "")
        self.bio.delete("1.0", "end")
        self.bio.insert("1.0", record.get("bio") or "")
        self.preview()

    def load(self, record, kind, fname=None):
        self.active_id = record.get("id") or None
        self.active_file = fname
        self.record = deepcopy(record)
        self.kind.set(kind)
        values = model.CATEGORIES if fname is None else (
            (model.CATEGORIES[0],) if fname == model.ROSTER_FILES[0] else model.CATEGORIES[1:])
        self.kind_box.configure(values=values)
        self.id_label.set(self.active_id or "New NPC (ID assigned on save)")
        self.fill(record)
        self.baseline = self.snapshot()

    def new(self, initial=False):
        if not initial and not self.can_leave():
            return
        kind = self.add_kind.get()
        record = model.new_record(kind)
        model.randomize(record, "all", kind, model.locations(self.store.all_records()))
        self.load(record, kind)
        self.refresh()
        self.status.set("New randomized draft. Enter a name and biography, then save.")

    def select(self, _event=None):
        if self.busy or not self.listbox.curselection():
            return
        fname, npc_id = self.keys[self.listbox.curselection()[0]]
        if npc_id == self.active_id:
            return
        if not self.can_leave():
            self.refresh()
            return
        record = next(r for r in self.store.rosters[fname] if r["id"] == npc_id)
        self.load(record, model.category(record, fname), fname)
        self.status.set("Editing roster template; already-active career stats may be saved separately.")

    def randomize(self, field):
        record = self.read_form()
        model.randomize(record, field, self.kind.get(), model.locations(self.store.all_records()))
        # Set only randomized fields so invalid partial input elsewhere is not silently changed.
        if field in ("all", "country"):
            for key in ("country", "hometown"):
                self.vars[key].set(record[key])
        if field == "all":
            for key in ("age", "birthday_month", "favorite_suit", "skill_tier", "public_appeal", "game_personality"):
                self.vars[key].set(str(record[key]))
        elif field in self.vars and field not in ("country", "game_personality"):
            self.vars[field].set(str(record[field]))
        if field in ("all", "game_personality"):
            self.vars["game_personality"].set(record["game_personality"])
            for key,var in self.traits.items():
                var.set(str(record["personality_traits"][key]))
        if field in self.traits:
            self.traits[field].set(str(record["personality_traits"][field]))
        if field in ("all", "avatar"):
            self.avatar_meta = record["avatar"]
            for key,var in self.parts.items():
                var.set(record["avatar"][key] or "")
            self.portrait.set("")
        self.preview()
        self.status.set("Randomized. Name and biography are unchanged.")

    def use_layered(self, _event=None):
        self.portrait.set("")
        self.preview()

    def choose_portrait(self):
        root = ROOT / "assets" / "npcs"
        path = filedialog.askopenfilename(parent=self.root, initialdir=root,
                                          filetypes=[("Images", "*.png *.jpg *.jpeg *.webp")])
        if not path:
            return
        path = Path(path).resolve()
        if not path.is_relative_to(root.resolve()) or "avatar" in path.relative_to(root).parts:
            messagebox.showerror("Portrait", "Choose an existing portrait inside assets/npcs (not an avatar layer).", parent=self.root)
            return
        self.portrait.set(path.relative_to(ROOT).as_posix())
        self.preview()

    def random_file(self):
        paths = sorted(p for p in (ROOT / "assets" / "npcs").glob("*")
                       if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
        if not paths:
            self.status.set("No existing portrait files found; use a layered portrait.")
            return
        self.portrait.set(random.choice(paths).relative_to(ROOT).as_posix())
        self.preview()

    def preview(self):
        if self.record is None:
            return
        try:
            import pygame
            from solitaireplus.npc.portraits import draw_layered_portrait
            data = self.read_form()
            portrait_path = ROOT / data["portrait"] if data["portrait"] else None
            image = pygame.image.load(str(portrait_path)) if portrait_path and portrait_path.is_file() else draw_layered_portrait(data, 270)
            if image is None:
                raise ValueError("No portrait artwork available")
            size = 270
            scale = min(size / image.get_width(), size / image.get_height())
            image = pygame.transform.smoothscale(image, (max(1, round(image.get_width()*scale)), max(1, round(image.get_height()*scale))))
            canvas = pygame.Surface((size,size))
            canvas.fill((42,49,55))
            canvas.blit(image, image.get_rect(center=(size//2,size//2)))
            ppm = f"P6\n{size} {size}\n255\n".encode() + pygame.image.tobytes(canvas, "RGB")
            self.photo = tk.PhotoImage(data=ppm, format="PPM")
            self.image_label.configure(image=self.photo, text="")
        except Exception as exc:
            self.image_label.configure(image="", text=f"Preview unavailable\n{str(exc)[:100]}")
            self.photo = None

    def save(self):
        try:
            result, backup = self.store.save(self.read_form(), self.kind.get(), self.active_id)
            fname = model.filename_for(self.kind.get())
            self.load(result, self.kind.get(), fname)
            self.refresh(select_id=result["id"])
            self.status.set(f"Saved {result['name']} to {fname}. Backup: {backup.name}")
        except (ValueError, OSError) as exc:
            messagebox.showerror("NPC not saved", str(exc), parent=self.root)

    def delete(self):
        if not self.active_id:
            return
        if not messagebox.askyesno("Delete NPC", "Delete this roster template? Existing saves may still reference this NPC. A backup will be created.", parent=self.root):
            return
        try:
            self.store.delete(self.active_file, self.active_id)
            self.baseline = self.snapshot()
            self.new()
            self.status.set("NPC deleted; backup created.")
        except (ValueError, OSError) as exc:
            messagebox.showerror("NPC not deleted", str(exc), parent=self.root)

    def close(self):
        if self.can_leave():
            self.root.destroy()


def main():
    root = tk.Tk()
    try:
        store = model.RosterStore(ROOT)
    except (OSError, ValueError) as exc:
        messagebox.showerror("Cannot load rosters", str(exc), parent=root)
        root.destroy()
        return
    Editor(root, store)
    root.mainloop()


if __name__ == "__main__":
    main()
