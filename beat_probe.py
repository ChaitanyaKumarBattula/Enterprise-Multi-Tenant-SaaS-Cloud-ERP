"""Isolated, bounded end-to-end Celery Beat smoke test (no permanent schedule)."""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from celery.beat import PersistentScheduler
from config.celery import app

class ProbeScheduler(PersistentScheduler):
    def __init__(self, *args, **kwargs):
        # This schedule exists only in the isolated Beat subprocess.
        kwargs['app'].conf.beat_schedule = {
            'foundation-smoke': {'task': 'apps.core.tasks.add', 'schedule': 2.0, 'args': (17, 25)},
        }
        super().__init__(*args, **kwargs)

    def apply_async(self, entry, producer=None, advance=True, **kwargs):
        result = super().apply_async(entry, producer=producer, advance=advance, **kwargs)
        if entry.name == 'foundation-smoke':
            # Atomic publication of the actual task ID returned by Beat.
            target = Path(os.environ['ERP_BEAT_PROBE_DIR']) / 'task_id'
            if not target.exists():
                tmp = target.with_suffix('.tmp')
                tmp.write_text(result.id, encoding='ascii')
                tmp.replace(target)
        return result


def main():
    import django
    django.setup()
    with tempfile.TemporaryDirectory(prefix='erp-beat-') as folder:
        root = Path(folder)
        env = dict(os.environ, ERP_BEAT_PROBE_DIR=folder)
        with (root / 'beat.log').open('w+') as log:
            proc = subprocess.Popen([
                sys.executable, '-m', 'celery', '-A', 'config', 'beat',
                '--scheduler', 'CODES.beat_probe:ProbeScheduler',
                '--schedule', str(root / 'schedule'), '--pidfile', str(root / 'beat.pid'),
                '--max-interval', '1', '--loglevel', 'INFO',
            ], env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                deadline = time.monotonic() + 35
                while not (root / 'task_id').exists():
                    if proc.poll() is not None or time.monotonic() >= deadline:
                        raise RuntimeError('Beat did not publish a scheduled task')
                    time.sleep(0.25)
                task_id = (root / 'task_id').read_text(encoding='ascii')
                # Stop the isolated scheduler before waiting for the worker result.
                proc.terminate()
                proc.wait(timeout=8)
                result = app.AsyncResult(task_id).get(timeout=20)
                if result != 42:
                    raise RuntimeError(f'Unexpected scheduled task result: {result!r}')
                print('Celery Beat scheduled task execution PASS (17 + 25 = 42)')
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                log.seek(0)
                print(log.read(), end='')


if __name__ == '__main__':
    main()
