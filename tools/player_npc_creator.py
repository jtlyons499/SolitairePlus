"""Player-facing wrapper around the existing NPC editor."""
from tools.npc_editor import Editor, ROOT, tk, ttk, messagebox, LEGACY_TRAITS, TRAIT_NAMES, model
from copy import deepcopy
from solitaireplus.npc.custom_roster import CustomStore

HELP={
'caution':'Higher: limits financial exposure.', 'aggressiveness':'Higher: initiates betting pressure.',
'unpredictability':'Higher: varies decisions and bluffs.', 'escalation':'Higher: responds to pressure with raises.',
'selectivity':'Higher: waits for stronger opportunities.', 'tenacity':'Higher: prioritizes session survival.',
'pessimism':'Higher: abandons weak hands earlier.', 'bitterness':'Higher: retains grudges longer.',
'skill_tier':'Starting ability for base NPCs; prospects develop their own tier.',
'public_appeal':'Fan growth multiplier; blank assigns appeal automatically.',
'game_personality':'Preset fills all eight traits; you can customize them afterward.',
'age':'Age affects development and decline. For prospects this is arrival age.',
'favorite_suit':'Flavor and conversation, not a card advantage.',
'birthday_month':'Month in which the NPC ages each year.',
'strategy':'Starting Strategy rating; blank is automatic. 100–4000.',
'poker':'Starting Poker rating; blank is automatic. 100–4000.',
'casino':'Starting Casino rating; blank is automatic. 100–4000.'}

class PlayerEditor(Editor):
    def __init__(self,root,store):
        super().__init__(root,store)
        root.title('Solitaire+ | Custom NPC Creator')
        self.status.set('Browse official NPCs or create custom NPCs. Restart Solitaire+ after saving.')
    def build(self):
        self.source_filter = tk.StringVar(value="All rosters")
        self.official_ids = {r["id"] for r in self.store.official}
        self.official_rosters = model.RosterStore(ROOT).rosters
        super().build()
        listing = self.listbox.master
        left = listing.master
        ttk.Combobox(left, textvariable=self.source_filter,
                     values=("All rosters", "Official NPCs", "Custom NPCs"),
                     state="readonly").pack(fill="x", before=listing, pady=3)
        self.source_filter.trace_add("write", lambda *_: self.refresh())
        ttk.Button(left, text="Duplicate selected NPC", command=self.duplicate).pack(fill="x", pady=3)

    def refresh(self, select_id=None):
        self.busy = True
        try:
            self.keys = []
            self.listbox.delete(0, "end")
            query = self.search.get().strip().casefold()
            for label, rosters in (("Official NPCs", self.official_rosters), ("Custom NPCs", self.store.rosters)):
                if self.source_filter.get() not in ("All rosters", label):
                    continue
                for kind in model.CATEGORIES:
                    if self.filter_kind.get() not in ("All", kind):
                        continue
                    rows = [(f,r) for f, roster in rosters.items() for r in roster
                            if model.category(r,f)==kind and (not query or query in
                            (r.get("name", "")+" "+r["id"]+" "+r.get("country", "")).casefold())]
                    if not rows:
                        continue
                    self.keys.append(None)
                    self.listbox.insert("end", f"--- {label}: {kind} ---")
                    self.listbox.itemconfig("end", foreground="#777777")
                    for f,r in sorted(rows,key=lambda item:item[1].get("name", "").casefold()):
                        self.keys.append((f,r["id"],label))
                        self.listbox.insert("end", r.get("name", ""))
                        if r["id"] == (select_id or self.active_id):
                            self.listbox.selection_set("end")
                            self.listbox.see("end")
        finally:
            self.busy = False

    def select(self, event=None):
        if self.busy or not self.listbox.curselection():
            return
        key = self.keys[self.listbox.curselection()[0]]
        if key is None:
            self.refresh()
            return
        f,npc_id,label = key
        if npc_id == self.active_id:
            return
        if not self.can_leave():
            self.refresh()
            return
        rosters = self.official_rosters if label == "Official NPCs" else self.store.rosters
        record = next(r for r in rosters[f] if r["id"] == npc_id)
        self.load(record, model.category(record,f), f)
        self.status.set("Official NPC: read-only. Duplicate to customize." if npc_id in self.official_ids else "Editing custom NPC.")

    def load(self, record, kind, fname=None):
        # Restore original widget states before filling a new record.
        for widget, state in getattr(self, "locked_widgets", []):
            widget.configure(state=state)
        self.locked_widgets = []
        super().load(record,kind,fname)
        if self.active_id not in self.official_ids:
            return
        self.id_label.set("Official (read-only): " + self.active_id)
        right = self.kind_box.master.master
        def lock(parent):
            for widget in parent.winfo_children():
                if isinstance(widget,(ttk.Entry,ttk.Combobox,tk.Text,ttk.Button)):
                    if isinstance(widget,ttk.Button) and widget.cget("text") == "?":
                        continue
                    self.locked_widgets.append((widget,widget.cget("state")))
                    widget.configure(state="disabled")
                else:
                    lock(widget)
        lock(right)

    def duplicate(self):
        if not self.active_id or not self.can_leave():
            return
        kind = self.kind.get()
        # Copy editable fields only, not official-only flags or identity.
        original = self.read_form()
        draft = model.new_record(kind)
        for key in ("name","bio","country","hometown","age","birthday_month","favorite_suit",
                    "skill_tier","public_appeal","game_personality","personality_traits",
                    "initial_ratings","avatar","portrait"):
            if key in original:
                draft[key] = deepcopy(original[key])
        draft["id"] = ""
        draft["name"] = original["name"] + " (Copy)"
        self.load(draft,kind)
        self.refresh()
        self.status.set("Custom draft created. Edit and save to assign a new ID.")

    def randomize(self, field):
        if self.active_id in self.official_ids:
            self.status.set("Duplicate this official NPC before changing it.")
            return
        super().randomize(field)

    def field(self,panel,row,bank,key,label,choices,roll):
        super().field(panel,row,bank,key,'Personality preset' if key=='game_personality' else label,choices,roll)
        widgets=panel.grid_slaves(row=row,column=1)
        if key=='game_personality' and widgets:
            widgets[0].bind('<<ComboboxSelected>>',self.preset)
        if key in HELP:
            ttk.Button(panel,text='?',width=3,command=lambda:messagebox.showinfo(label,HELP[key],parent=self.root)).grid(row=row,column=3,padx=3)
    def preset(self,event=None):
        for key,value in zip(TRAIT_NAMES,LEGACY_TRAITS[self.vars['game_personality'].get()]): self.traits[key].set(str(value))
    def delete(self):
        messagebox.showinfo('Custom NPCs','Deletion is disabled to protect existing career references.',parent=self.root)
    def save(self):
        if self.active_id in self.official_ids:
            messagebox.showinfo("Official NPC", "Duplicate this NPC before saving changes.", parent=self.root)
            return
        if messagebox.askyesno('Save custom NPC','Save this NPC for all local profiles? Restart the game to load changes. Existing career ratings are retained.',parent=self.root):
            super().save()

def main():
    root=tk.Tk()
    try: PlayerEditor(root,CustomStore(ROOT))
    except (OSError,ValueError) as exc:
        messagebox.showerror('Custom NPC Creator',str(exc),parent=root); root.destroy(); return
    root.mainloop()

if __name__=='__main__': main()
