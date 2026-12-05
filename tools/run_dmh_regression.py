"""Run DMH and shared transport regression tests with the existing CI worker."""
import run_tests as ci


def main():
    original = ci.discover
    selected = {}
    for suite in ci.SUITES:
        files = original(suite)
        if suite == "game":
            selected[suite] = [p for p in files if "dead_mans_hand" in p.parts or p.stem.startswith("test_dmh_") or p.stem in {"test_multiplayer_launcher", "test_netservice"}]
        else:
            selected[suite] = [p for p in files if p.stem in {"test_duel_launch", "test_net_client", "test_relay", "test_relay_codes", "test_relay_websocket"}]
        if not selected[suite]:
            raise SystemExit(f"No regression modules found for {suite}")
    ci.discover = lambda suite: selected[suite]
    known = ci.load_known_failures()
    problems = []
    for suite, files in selected.items():
        names = {p.stem for p in files}
        print(f"Selected {len(files)} modules for {suite}", flush=True)
        filtered = {k:v for k,v in known[suite].items() if k.split(".")[0] in names}
        _, failures = ci.run_suite(suite, filtered, False)
        problems.extend(failures)
    if problems:
        print("DMH regression FAILED:\n" + "\n".join(problems))
        return 1
    print("DMH regression passed (existing quarantine rules apply).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
