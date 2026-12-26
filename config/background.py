import logging
from queue import Full , Queue
from threading import Lock , Thread

logger = logging.getLogger(__name__)


# runs functions after the response , for the slow things that nobody has to wait for
# the ones that didn't finish are lost when the server stops , so only use it for what can be lost
class BackgroundQueue:
    def __init__(self , name , workers , limit):
        self.name , self.workers = name , workers
        # so they can't pile up in the memory when they are stuck
        self.waiting = Queue(maxsize=limit)
        self.started = False
        self.lock = Lock()

    def add(self , function , *args):
        self.start()
        try:
            self.waiting.put_nowait((function , args))
        except Full:
            logger.error('skipped a job because too many are waiting in %s' , self.name)

    # the threads are only started when they are needed
    def start(self):
        with self.lock:
            if self.started:
                return
            self.started = True
            for _ in range(self.workers):
                # daemon threads don't stop the server from closing
                Thread(target=self.run , name=self.name , daemon=True).start()

    def run(self):
        while True:
            function , args = self.waiting.get()
            try:
                function(*args)
            except Exception:
                logger.exception('a job failed in %s' , self.name)
