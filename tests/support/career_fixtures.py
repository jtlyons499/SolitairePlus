"""Explicit career dependencies for legacy extracted-function regression fixtures."""
import ast
from tests.support import locate


def namespace(env, nodes=()):
    nodes = list(nodes)
    locate.namespace(env, nodes)
    used = {n.value.id for root in nodes for n in ast.walk(root)
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
    names = {n.id for root in nodes for n in ast.walk(root) if isinstance(n, ast.Name)}
    if used & {"correspondence", "prestige", "inbox"}:
        from solitaireplus.career import correspondence, prestige, inbox
        # Fresh fixture state, not the live application's singleton.
        for key, value in dict(career_year=2026, career_month=1, career_day=1,
                               career_cash=500, career_fans=0, career_rating=1000,
                               player_level=1, player_name="Tester", career_prestige=0,
                               career_prestige_eligible=False, career_inbox=[],
                               free_play_snapshot=None).items():
            env.setdefault(key, value)
        for alias, module in (("correspondence", correspondence), ("prestige", prestige), ("inbox", inbox)):
            if alias in used and isinstance(env.get(alias), locate.EnvModule):
                env[alias] = module
        if "correspondence" in used and "career_mail_state" not in env:
            env["career_mail_state"] = correspondence.normalize(None, env["state"])
    if "MAIL_RECT" in names and "PRESTIGE_RECT" in names:
        import pygame
        env.setdefault("career_inbox_open", False)
        env.setdefault("career_prestige_prompt", False)
        # Read the actual button geometry, without loading the asset-heavy hub.
        path = locate.ROOT / "solitaireplus/career/hub_screen.py"
        assignments = [n for n in ast.parse(path.read_text(encoding="utf-8")).body
                       if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and
                           t.id in ("MAIL_RECT", "PRESTIGE_RECT") for t in n.targets)]
        geometry = {"pygame": pygame}
        exec(compile(ast.Module(body=assignments, type_ignores=[]), str(path), "exec"), geometry)
        for key in ("MAIL_RECT", "PRESTIGE_RECT"):
            env.setdefault(key, geometry[key])
    if "leveling" in used:
        from solitaireplus.app.settings import LEVEL_XP_THRESHOLDS, LEVEL_UNLOCKS
        env.setdefault("LEVEL_XP_THRESHOLDS", LEVEL_XP_THRESHOLDS)
        env.setdefault("LEVEL_UNLOCKS", LEVEL_UNLOCKS)
        for name in ("get_level_from_xp", "get_next_level_xp", "sync_unlocks_for_current_level"):
            if name not in env:
                locate.exec_functions([name], env, path="solitaireplus/profile/leveling.py")
    if "get_npc_leaderboard_snapshot" in {n.attr for root in nodes for n in ast.walk(root) if isinstance(n, ast.Attribute)}:
        env.setdefault("CAREER_LEADERBOARD_PLAYERS", env.get("BASE_NPCS", []))
        env.setdefault("career_leaderboard_state", {})
        if "get_npc_leaderboard_snapshot" not in env:
            locate.exec_functions(["get_npc_leaderboard_snapshot"], env,
                                  path="solitaireplus/career/leaderboard_engine.py")
    if "clamp_player_fans" in names and "clamp_player_fans" not in env:
        from solitaireplus.career.fans import clamp_player_fans
        env["clamp_player_fans"] = clamp_player_fans
    return env


def exec_functions(names, env, filename="located functions", path=None):
    if isinstance(names, str):
        names = [names]
    nodes = locate.function_nodes(*names, path=path)
    namespace(env, nodes)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), filename, "exec"), env)
    return env
