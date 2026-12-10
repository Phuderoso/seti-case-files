import sys, os, logging
from turbo_seti.find_event.find_event_pipeline import find_event_pipeline
d=sys.argv[1]; thr=int(sys.argv[2]) if len(sys.argv)>2 else 3; czd=len(sys.argv)>3 and sys.argv[3]=='czd'
os.chdir(d)
find_event_pipeline('dats.lst', 'h5s.lst', check_zero_drift=czd, filter_threshold=thr, number_in_cadence=6, on_source_complex_cadence=False, saving=True, csv_name=f'events_thr{thr}{"_czd" if czd else ""}.csv', user_validation=False, sortby_tstart=True)
