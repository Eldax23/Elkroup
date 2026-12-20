from threading import Barrier , Thread

from django.db import connection


# runs the function in many threads at the same moment , and returns all the results
# only works inside a TransactionTestCase , because each thread has its own database connection
def run_together(function , times=8):
    barrier = Barrier(times)
    results = []

    def run():
        try:
            barrier.wait(timeout=10)
            results.append(function())
        except Exception as error:
            results.append(error)
        finally:
            connection.close()

    threads = [Thread(target=run) for _ in range(times)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results
