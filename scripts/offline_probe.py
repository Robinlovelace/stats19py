import resource
import sys
import time

import stats19

case = sys.argv[1]
t = time.time()
df = None
if case == "cas2019":
    df = stats19.get_casualties(2019, silent=True)
elif case == "veh2019":
    df = stats19.get_vehicles(2019, silent=True)
elif case == "col5":
    df = stats19.get_collisions(5, silent=True)
n = None if df is None else len(df)
rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
print(f"{case}: rows={n} secs={time.time() - t:.1f} maxrss_MB={rss_mb}")
