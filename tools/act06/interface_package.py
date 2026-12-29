"""Build and run only host executables, reading controller sources from the D checkout."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from package import HERE,save,sums,zip_dir

files=['ACTUATOR_INTERFACE.md','actuator_port.hpp','actuator_adapter.hpp','example.cpp',
       'test_actuator.cpp','test_controllers.cpp','run.sh','transactions.hpp','test_transactions.cpp',
       'TRANSACTION_SEMANTICS.md','RESULT_MAPPING.md','RESET_RECOVERY.md']
if __name__=='__main__':
    checkout=Path(sys.argv[1]).resolve()
    destination=Path(sys.argv[2]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for name in files:
            shutil.copyfile(HERE/'interface'/name,root/name)
        results=subprocess.check_output(['bash',str(root/'run.sh'),str(checkout)],timeout=90)
        print(results.decode())
        save(root/'RESULTS.txt',results)
        sums(root)
        zip_dir(root,destination/'PetFeeder-ACT06-Actuator-Interface.zip')
