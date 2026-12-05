from solitaireplus.app.runtime_support import bootstrap
bootstrap()

import sys as _launch_sys
if "--silver-spring-rpg" in _launch_sys.argv:
    from solitaireplus.games.silver_spring_rpg.launcher import run_child
    raise SystemExit(run_child() or 0)

if "--multiplayer" in _launch_sys.argv:
    from solitaireplus.app.multiplayer_launcher import run_multiplayer
    run_multiplayer()
    raise SystemExit(0)

from solitaireplus.app import update_check
if update_check.recover_if_needed():
    raise SystemExit(0)
update_check.cleanup_leftovers()

from solitaireplus.app import window
window.enable_dpi_awareness()

from solitaireplus.app import loop

loop.run()
