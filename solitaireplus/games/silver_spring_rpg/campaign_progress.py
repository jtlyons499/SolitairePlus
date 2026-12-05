"""Read-only campaign journal and authoritative gauntlet progress."""
LEVEL_REQUIRED = 15
REQUIRED = ("RDC", "CVS", "DBB")
SUPPORT = (("Birdie", "birdie_drone_ready", ("Circuit Boards", "Duct Tape", "Propane Tank")),
           ("Philly", "philly_hacker_ready", ("Computer Parts", "Damaged Antenna")))

def progress(state, code, gauntlets):
    total = len(gauntlets.get(code, ()))
    g = state.get("gauntlet") or {}
    if code in (g.get("cleared") or ()):
        return total
    if code == "IMP" and any((state.get("flags") or {}).get(k) for k in ("game_won", "boss_defeated")):
        return total
    return max(0, min(total, int((g.get("progress") or {}).get(code, 0))))

def cleared(state, code, gauntlets):
    return bool(gauntlets.get(code)) and progress(state, code, gauntlets) == len(gauntlets[code])

def all_liberated(state, gauntlets):
    return all(cleared(state, c, gauntlets) for c in REQUIRED)

def material_count(player, name):
    return sum(max(0, int(i.get("qty", 1))) for i in player.get("inventory", []) if isinstance(i, dict) and i.get("type") == "junk" and i.get("name", "").lower() == name.lower())

def entry_reasons(player, state, gauntlets):
    flags = state.get("flags") or {}
    if cleared(state, "IMP", gauntlets): return []
    reasons = []
    if player.get("lvl", 1) < LEVEL_REQUIRED: reasons.append(f"Reach level {LEVEL_REQUIRED} (currently {player.get('lvl',1)}).")
    if not all_liberated(state, gauntlets): reasons.append("Complete all three liberation gauntlets.")
    if not flags.get("lot_key"): reasons.append("Obtain the Lot Key from Glob in The Shire.")
    if not flags.get("birdie_drone_ready"): reasons.append("Complete Birdie's Spy Satellite quest.")
    if not flags.get("philly_hacker_ready"): reasons.append("Complete Philly's Enigma Machine quest.")
    return reasons

def journal_lines(player, state, gauntlets, world):
    flags = state.get("flags") or {}
    lines = [f"Level: {player.get('lvl',1)}/{LEVEL_REQUIRED}", "Liberation progress:"]
    for code in REQUIRED:
        n = progress(state, code, gauntlets); total = len(gauntlets[code])
        lines.append(f"  {world[code]['name']}: {n}/{total}" + (" - Liberated" if n == total else ""))
    lines.append("Lot Key (Glob, The Shire): " + ("Obtained" if flags.get("lot_key") else "Not obtained"))
    for name, flag, materials in SUPPORT:
        lines.append(f"{name} (Abandoned Apartments): " + ("Support ready" if flags.get(flag) else "Collect materials"))
        if not flags.get(flag):
            for item in materials: lines.append(f"  {item}: {material_count(player,item)}/5")
            if all(material_count(player,item)>=5 for item in materials): lines.append(f"  Ready to deliver to {name}!")
    lines.append(f"Impound Lot: {progress(state,'IMP',gauntlets)}/{len(gauntlets['IMP'])} enemies defeated")
    lines.append("Campaign complete!" if cleared(state,"IMP",gauntlets) else "Impound Lot unlocked." if not entry_reasons(player,state,gauntlets) else "Impound Lot locked.")
    return lines

def material_sources(state, world):
    claimed = (state.get("flags") or {}).get("inspect_claimed") or ()
    names = {item for _,_,items in SUPPORT for item in items}
    for code,node in world.items():
        if code == "IMP": continue
        for poi in node.get("poi", []):
            if f"{code}:{poi['id']}" in claimed and not poi.get("repeatable"): continue
            for item in poi.get("on_success_items", []):
                if item.get("name") in names:
                    yield f"{item['name']} x{item.get('qty',1)}: {node['name']} - {poi['name']}" + (" (stat requirement)" if poi.get("req") else "")
