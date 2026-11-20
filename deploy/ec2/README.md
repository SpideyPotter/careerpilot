# Move the existing setup to EC2

Target: Ubuntu 24.04 with Python 3.12, SSH access, and outbound internet.
This uses the existing launcher, SQLite data, model configuration and two Python
virtual environments. No database conversion or public app port is required.

Stop the local CareerPilot launcher before packaging/copying data so SQLite and
uploaded files are consistent. The transfer archive contains private application
data; keep it private. The `.env` is transferred separately over SSH.

From the local machine, replace the first two values:

```bash
EC2=ubuntu@YOUR_EC2_PUBLIC_IP
KEY="$HOME/path/to/key.pem"
ssh -i "$KEY" "$EC2" 'mkdir -p ~/careerpilot && chmod 700 ~/careerpilot'
scp -i "$KEY" /home/spidey/careerpilot-ec2.tar.gz "$EC2:~/careerpilot/"
scp -i "$KEY" /home/spidey/careerpilot/.env "$EC2:~/careerpilot/.env"
ssh -i "$KEY" "$EC2" 'cd ~/careerpilot && chmod 600 .env && tar -xzf careerpilot-ec2.tar.gz && bash deploy/ec2/setup.sh'
ssh -i "$KEY" -N -L 8000:127.0.0.1:8000 "$EC2"
```

Open http://localhost:8000 while the final SSH command stays running.
Allow SSH port 22 from your IP in the EC2 security group. Keep 8000, 9001 and
database ports closed. See AWS's [security group rules](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/security-group-rules-reference.html).

The transferred `.env` preserves inference and provider settings. Update any
machine-specific paths or localhost service URLs before starting. SQLite defaults
to `data/careerpilot.db`; if CP_DATABASE_URL overrides it, ensure that database is
reachable from EC2. Browser binaries and virtual environments are rebuilt on EC2.
Use only one active server for this single-user setup. Once the transferred state
is verified, keep the old server stopped to avoid duplicate background collection.

Check startup and logs:

```bash
systemctl --user status careerpilot
journalctl --user -u careerpilot -n 100 --no-pager
curl --fail http://127.0.0.1:8000/api/ready
```

Updates: stop with `systemctl --user stop careerpilot`, copy changed source, rerun
setup if dependencies changed, then `systemctl --user restart careerpilot`.
Back up `.env` and `data/` with the service stopped. Do not share the archive or
commit it. Keep the original local data until EC2 profile, jobs, documents and a
model run have been checked. No EC2 execution has been verified by this preparation.
