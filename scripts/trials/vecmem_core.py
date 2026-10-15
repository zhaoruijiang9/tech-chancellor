"""Try the public upstream entrypoint; never repair or stub its implementations."""
import sys,json
from pathlib import Path
sys.path[:0]=['/candidate','/home/node/build/_vendor']
try:
    import vecmem
    result={'entrypoint_imported':True,'exports':vecmem.__all__,
            'functional_memory_validated':False,'reason':'Import alone is not a persistent memory trial'}
except Exception as error:
    result={'entrypoint_imported':False,'functional_memory_validated':False,
            'error_type':type(error).__name__,'error':str(error)}
Path('/output/result.json').write_text(json.dumps(result))
