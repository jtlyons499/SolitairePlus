"""9.1F.1: fixed-camera DMH world renderer benchmark; no game files changed."""
import argparse
import cProfile
import hashlib
import math
import os
from pathlib import Path
import platform
import pstats
import statistics
import sys
import time

# Allow direct invocation from tools/ while keeping report paths relative to cwd.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# level index, x, y, foot elevation, heading, pitch (radians)
CASES = {
    'ordinary': (5, 2.5, 13.5, 0., math.pi, 0.),
    'ramp': (5, 2.5, 3.5, 0., 0., -.15),
    'bridge_near': (5, 11.5, 4.5, 0., 0., .12),
    'bridge_under': (5, 12.5, 4.5, 0., 0., .20),
    'bridge_top': (5, 12.5, 4.5, 1.12, 0., -.20),
}


def percentile(values, fraction):
    return sorted(values)[max(0, math.ceil(len(values)*fraction)-1)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frames', type=int, default=180)
    parser.add_argument('--profile-frames', type=int, default=45)
    parser.add_argument('--case', choices=['all', *CASES], default='all')
    parser.add_argument('--out', default='dmh_renderer_benchmark.txt')
    args = parser.parse_args()
    if min(args.frames, args.profile_frames) < 1:
        parser.error('frame counts must be positive')
    if not Path('solitaireplus/games/dead_mans_hand/game.py').is_file():
        parser.error('run from the SolitairePlus project root')
    os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
    import pygame
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_mode((640, 480), pygame.HIDDEN)
    try:
        from solitaireplus.games.dead_mans_hand import game, levels
        obj = game.DeadMansHandGame()
        if hasattr(obj, 'performance'):
            obj.performance.enabled = False
        lines = [f'Python {platform.python_version()} | pygame {pygame.version.ver} | {platform.platform()}',
                 f'Render size: {obj.render_surface.get_size()} | frames={args.frames} | profile frames={args.profile_frames}',
                 'World render only; no simulation, display flip, frame cap, HUD or F3 timings.']
        for name, (level, x, y, z, angle, pitch) in CASES.items():
            if args.case not in ('all', name):
                continue
            obj._load_level(level, preserve_health=False)
            obj.weather = 'clear'
            obj.player_x, obj.player_y, obj.player_z = x, y, z
            obj.player_angle, obj.player_pitch = angle, pitch
            obj.ads_blend = obj.head_bob_offset = obj.elapsed = 0.
            support = levels.support_height(obj.level,x,y,obj.PLAYER_RADIUS,z)
            if abs(support-z)>1e-6 or not levels.bridge_body_clear(obj.level,x,y,z,obj.PLAYER_RADIUS):
                raise RuntimeError(f'{name}: invalid camera support {support} at {(x,y,z)}; check map geometry')
            for _ in range(30):
                obj._render_world()
            samples=[]
            for _ in range(args.frames):
                start=time.perf_counter()
                obj._render_world()
                samples.append((time.perf_counter()-start)*1000)
            digest=hashlib.sha256(pygame.image.tobytes(obj.render_surface,'RGB')).hexdigest()
            depth_digest=hashlib.sha256(repr((obj._z_buffer,obj._cover_spans)).encode()).hexdigest()
            heading=(f'\n=== {name} | camera={(x,y,z,angle,pitch)} ===\n'
                     f'World ms: mean={statistics.mean(samples):.3f} median={statistics.median(samples):.3f} '
                     f'p95={percentile(samples,.95):.3f} max={max(samples):.3f}\n'
                     f'RGB SHA256: {digest}\nDepth/spans SHA256: {depth_digest}\n'
                     f'Cover spans: {sum(map(len,obj._cover_spans))}')
            print(heading,flush=True)
            lines.append(heading)
            profiler=cProfile.Profile()
            profiler.enable()
            try:
                for _ in range(args.profile_frames): obj._render_world()
            finally:
                profiler.disable()
            import io
            stream=io.StringIO()
            stats=pstats.Stats(profiler,stream=stream).strip_dirs()
            stats.sort_stats('tottime').print_stats(25)
            stats.sort_stats('cumulative').print_stats(20)
            lines.append(stream.getvalue())
        out=Path(args.out)
        out.write_text('\n'.join(lines)+'\n',encoding='utf-8')
        print(f'\nReport: {out.resolve()}')
    finally:
        pygame.quit()

if __name__=='__main__':
    main()
