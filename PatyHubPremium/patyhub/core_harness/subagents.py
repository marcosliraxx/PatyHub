from concurrent.futures import ThreadPoolExecutor,as_completed

def parallel(jobs,worker,cancel,limit):
    with ThreadPoolExecutor(max_workers=min(limit,len(jobs)),thread_name_prefix="Hatch") as pool:
        futures={pool.submit(worker,job):job for job in jobs}
        try:
            for future in as_completed(futures):
                if cancel.is_set():
                    break
                yield futures[future]["name"],future.result()
        finally:
            for f in futures:
                f.cancel()
