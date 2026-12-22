"""A stand-in for ssh: runs `pros receive` of the home that belongs to the host, as sshd's forced command would.

FAKE_NET/<host>.json: {"env": {...}, "from": NAME, "mode": "" | "down" | "deaf" | "noise" | "hang"}; deaf = the message arrives, the answer is lost;
noise = the connection fails with a line that is not UTF-8."""
import json
import os
import subprocess
import sys
import time

args = sys.argv[1:]
host = args[args.index("--") + 1]
with open(os.path.join(os.environ["FAKE_NET"], host + ".json")) as f:
    d = json.load(f)
with open(os.path.join(os.environ["FAKE_NET"], "ssh.log"), "a") as f:
    f.write(json.dumps(args) + "\n")
if d["mode"] == "down":
    print("ssh: connect to host %s port 22: Connection refused" % host, file=sys.stderr)
    sys.exit(255)
if d["mode"] == "hang":
    time.sleep(30)
if d["mode"] == "noise":
    sys.stderr.buffer.write(b"connexion ferm\xe9e\n")
    sys.exit(255)
env = {k: v for k, v in os.environ.items() if not k.startswith(("PRO_", "FAKE_")) and k not in ("TMUX", "TMUX_PANE")}
env.update(d["env"])
r = subprocess.run([sys.executable, env["FAKE_PRO"], "receive", "--from", d["from"]], input=sys.stdin.read(), capture_output=True, text=True, env=env)
if d["mode"] == "deaf":
    sys.exit(255)
sys.stdout.write(r.stdout)
sys.stderr.write(r.stderr)
sys.exit(r.returncode)
