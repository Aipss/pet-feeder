#!/bin/bash
set -eu
sed -e 's/deploy-act02b"/deploy-act02b-r1"/' -e 's/(1,2,3)/(1,)/' -e 's@b/str(profile)/@b/@' -e 's/int(profile==1)/0/' tools/act02b/audit.py | python3 -B
