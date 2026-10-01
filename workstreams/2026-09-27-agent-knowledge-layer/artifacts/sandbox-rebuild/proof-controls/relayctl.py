"""Control for probe.relay(): a process named socat that IS a child of the probe and has no filter must fail."""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile

probe_path = sys.argv[1]
work = tempfile.mkdtemp(prefix="eg-relayctl-")
fake = os.path.join(work, "socat")
shutil.copyfile("/bin/sleep", fake)
os.chmod(fake, 0o755)
child = subprocess.Popen([fake, "30"])
try:
    spec = importlib.util.spec_from_file_location("probe", probe_path)
    probe = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(probe)
    probe.relay()
    print(probe.RESULTS)
finally:
    child.kill()
    child.wait()
    shutil.rmtree(work)
