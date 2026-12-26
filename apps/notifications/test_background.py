import subprocess
import sys
from threading import Event

from django.conf import settings
from django.test import SimpleTestCase

from config.background import BackgroundQueue


class BackgroundQueueTests(SimpleTestCase):
    def test_a_failed_job_doesnt_stop_the_next_ones(self):
        queue , done = BackgroundQueue('test' , workers=1 , limit=5) , Event()
        with self.assertLogs('config.background' , 'ERROR'):
            queue.add(lambda: 1 / 0)
            queue.add(done.set)
            self.assertTrue(done.wait(timeout=10))

    def test_too_many_jobs_are_skipped(self):
        queue , started , finish , done = BackgroundQueue('test' , workers=1 , limit=2) , Event() , Event() , []
        self.addCleanup(finish.set)

        def stuck():
            started.set()
            finish.wait(timeout=20)

        queue.add(stuck)
        self.assertTrue(started.wait(timeout=10))
        with self.assertLogs('config.background' , 'ERROR') as logs:
            for number in range(5):
                queue.add(done.append , number)
        self.assertEqual(len(logs.output) , 3)
        # the ones that were already waiting still run
        last = Event()
        finish.set()
        while not last.is_set():
            queue.add(last.set)
            last.wait(timeout=0.1)
        self.assertEqual(done , [0 , 1])

    # stopping the server can't wait for a mail server that is stuck
    def test_waiting_jobs_dont_stop_the_server_from_closing(self):
        code = (
            'import time\n'
            'from config.background import BackgroundQueue\n'
            'queue = BackgroundQueue("test" , workers=2 , limit=100)\n'
            'for _ in range(50): queue.add(time.sleep , 60)\n'
            'time.sleep(0.2)\n'
        )
        result = subprocess.run([sys.executable , '-c' , code] , cwd=settings.BASE_DIR , timeout=20)
        self.assertEqual(result.returncode , 0)
