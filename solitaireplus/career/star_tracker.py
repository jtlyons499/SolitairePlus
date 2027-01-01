APPEAL = {name:i for i,name in enumerate(("camera_shy","reserved","steady","charming","magnetic"))}

def ranked_rows(entries, player_trait, sort="fans", query=""):
    rows=[]
    for entry in entries:
        row=dict(entry)
        if row.get("is_player"): row["public_appeal"]=player_trait
        row["public_appeal"]=row.get("public_appeal") or "steady"
        row["fans"]=int(row.get("fans") or 0)
        row["rating"]=int(round(row.get("rating") or 0))
        rows.append(row)
    def ordered(key):
        return sorted(rows,key=lambda r:(-(APPEAL.get(r["public_appeal"],2) if key=="appeal" else r[key]),-r["fans"],str(r["name"]).casefold(),str(r.get("id"))))
    popularity=next((i for i,r in enumerate(ordered("fans"),1) if r.get("is_player")),0)
    result=[]
    for i,r in enumerate(ordered(sort if sort in ("fans","appeal","rating") else "fans"),1):
        if query.casefold().strip() in str(r["name"]).casefold(): result.append(dict(r,rank=i))
    return result,popularity
