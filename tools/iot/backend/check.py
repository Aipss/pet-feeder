"""Run one redacted query without starting a server."""
import sys
from .cloud import prompt,fetch,CloudError
from .data import live,now

if __name__=='__main__':
    if '--prompt' in sys.argv:
        prompt()
    try:
        sample=live(fetch(),now())
        print('LIVE OK',sample['timestamp'],'stale=',sample['stale'],
              'recognized=',len(sample['reported_at']))
    except CloudError as e:
        sys.exit('LIVE unavailable: '+str(e))
    except Exception:
        sys.exit('LIVE unavailable: FORMAT')
