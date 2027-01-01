"""Player-created NPCs, stored separately from shipped data."""
import json, os, tempfile, uuid, warnings
from pathlib import Path
from datetime import datetime
from tools import npc_editor_model as model


def directory():
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()/".local/share") / "SimpleSolitaire" / "custom_npcs"


def read_custom(filename):
    path = directory()/filename
    if not path.exists(): return []
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows,list): raise ValueError("Invalid custom roster")
    ids=set()
    for row in rows:
        if not isinstance(row,dict) or not str(row.get("id", "")).startswith("custom_") or row["id"] in ids:
            raise ValueError("Invalid or duplicate custom NPC ID")
        ids.add(row["id"])
        model.validate(row, model.category(row,filename), ids, row)
    return rows


def merge(official, filename):
    try:
        rows=read_custom(filename)
        used={r["id"] for r in official}
        return official + [r for r in rows if r["id"] not in used]
    except (OSError, ValueError, TypeError, KeyError) as exc:
        warnings.warn(f"Custom NPC roster ignored: {exc}")
        return official


class CustomStore:
    def __init__(self, root):
        self.root=Path(root)
        self.official=model.RosterStore(root).all_records()
        self.rosters={f:read_custom(f) for f in model.ROSTER_FILES}
        self.originals={f:self.raw(f) for f in model.ROSTER_FILES}
    def raw(self,f):
        path=directory()/f
        return path.read_bytes() if path.exists() else None
    def all_records(self):
        return self.official + [r for rows in self.rosters.values() for r in rows]
    def save(self, record, kind, existing_id=None):
        f=model.filename_for(kind)
        rows=self.rosters[f]
        existing=next((r for r in rows if r['id']==existing_id),None)
        if existing_id and existing is None: raise ValueError("Cannot move an existing NPC between rosters")
        if any(self.raw(k)!=v for k,v in self.originals.items()): raise ValueError("Roster changed; reopen the creator")
        record=dict(record)
        if kind!=model.CATEGORIES[0]: record['skill_tier']='low'
        result=model.validate(record,kind,{r['id'] for r in self.all_records()},existing)
        if not existing: result['id']='custom_'+uuid.uuid4().hex
        for key,limit in [('name',60),('bio',3000),('country',12),('hometown',100)]:
            if len(result[key])>limit: raise ValueError(f"{key} exceeds {limit} characters")
        if result['age']>120: raise ValueError("Age must be at most 120")
        if any(v>4000 for v in result.get('initial_ratings',{}).values()): raise ValueError("Starting ratings must not exceed 4000")
        if result.get('portrait'):
            path=(self.root/result['portrait']).resolve()
            if not path.is_relative_to((self.root/'assets'/'npcs').resolve()) or not path.is_file(): raise ValueError("Select an installed NPC portrait")
        updated=[result if r['id']==existing_id else r for r in rows]
        if not existing: updated.append(result)
        d=directory(); d.mkdir(parents=True,exist_ok=True)
        backup=d/'backups'/(datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'_'+f)
        backup.parent.mkdir(exist_ok=True); backup.write_bytes(self.originals[f] or b'[]')
        raw=(json.dumps(updated,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
        with tempfile.NamedTemporaryFile(dir=d,delete=False) as handle:
            temp=Path(handle.name); handle.write(raw)
        try: temp.replace(d/f)
        finally: temp.unlink(missing_ok=True)
        self.rosters[f]=updated; self.originals[f]=raw
        return result,backup
