"""Pure presentation facts, distinct from dialogue and outcome mechanics."""
TRAITS = (
    ('suspicion', ('Trusting', 'Wary', 'Suspicious')),
    ('forgiveness', ('Vengeful', 'Tolerant', 'Merciful')),
    ('aggression', ('Peaceful', 'Balanced', 'Aggressive')),
    ('sociability', ('Prickly', 'Ambivert', 'Mingler')),
    ('manipulability', ('Unyielding', 'Discerning', 'Gullible')),
    ('impulsiveness', ('Disciplined', 'Steady', 'Reckless')),
    ('courage', ('Spooked', 'Prudent', 'Fearless')),
)


def trait_adjectives(row, limit=3):
    values = [(abs(float(row.get(key,1))-1), i,
               labels[0 if float(row.get(key,1)) < .7 else
                      2 if float(row.get(key,1)) > 1.3 else 1],
               .7 <= float(row.get(key,1)) <= 1.3)
              for i,(key,labels) in enumerate(TRAITS)]
    ranked = sorted(values, key=lambda v:(-v[0],v[1]))
    extremes = [v for v in ranked if not v[3]]
    middle = [v for v in ranked if v[3]]
    selected = extremes[:max(0,limit-1)] + middle[:1] if middle else extremes[:limit]
    for v in ranked:
        if len(selected)>=limit: break
        if v not in selected: selected.append(v)
    return [v[2] for v in selected]


def live_relations(table, world, identity):
    return sorted(((target, world.relationship(identity,target))
                  for i,target in enumerate(table.controller.npc_ids)
                  if target!=identity and not table.engine.npc_busted[i]
                  and table.controller.social.participants[target].alive), key=lambda pair:pair[1])


def age_reaction_speed(age):
    """Arcade balance: peak 25-30; slower by up to 30% in old age.

    The profile's reaction stat is a *speed*, so lower = more player time.
    Missing age uses the neutral 25-year baseline.
    """
    if not isinstance(age,(int,float)) or isinstance(age,bool): age=25
    if age<25: return max(.90,1-(25-age)*.012)
    return max(.70,1-max(0,age-30)*.006)


def fate_color(fate):
    return (225,55,55) if fate.get('cause')=='gunned' else (245,245,245)
