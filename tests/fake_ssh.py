"""A stand-in for ssh: runs `pros receive` of the home that belongs to the host, as sshd's forced command would.

FAKE_NET/<host>.json: {"env": {...}, "from": NAME, "mode": "" | "down" | "deaf"}; deaf = the message arrives, the answer is lost."""
import json
import os
import subprocess
import sys

args = sys.argv[1:]
host = args[args.index("--") + 1]
with open(os.path.join(os.environ["FAKE_NET"], host + ".json")) as f:
    d = json.load(f)
with open(os.path.join(os.environ["FAKE_NET"], "ssh.log"), "a") as f:
    f.write(json.dumps(args) + "\n")
if d["mode"] == "down":
    print("ssh: connect to host %s port 22: Connection refused" % host, file=sys.stderr)
    sys.exit(255)
env = {k: v for k, v in os.environ.items() if not k.startswith(("PRO_", "FAKE_")) and k not in ("TMUX", "TMUX_PANE")}
env.update(d["env"])
r = subprocess.run([sys.executable, env["FAKE_PRO"], "receive", "--from", d["from"]], input=sys.stdin.read(), capture_output=True, text=True, env=env)
if d["mode"] == "deaf":
    sys.exit(255)
sys.stdout.write(r.stdout)
sys.stderr.write(r.stderr)
sys.exit(r.returncode)
