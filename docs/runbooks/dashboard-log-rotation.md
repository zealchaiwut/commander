# Dashboard Log Rotation

launchd appends to the dashboard `stdout.log` / `stderr.log` forever. 
`scripts/rotate_dashboard_logs.py` (stdlib only) gzips any `*.log` over the
limit to `<name>.<UTC timestamp>.log.gz`, truncates the original in place
(inode unchanged), and deletes `*.log.gz` older than the retention period.

```bash
python3 scripts/rotate_dashboard_logs.py <log-dir> [--max-size BYTES] [--retention-days N]
```

Defaults: `--max-size` 10485760 (10 MB), `--retention-days` 14. Exit code is
0 on success, non-zero if the directory does not exist.

## Daily launchd Job

Save as `~/Library/LaunchAgents/com.commander.rotate-logs.plist` (adjust the
paths for your host), then load it yourself with `launchctl load`. This
runbook does not install or load anything. Example runs daily at 02:00 for
both the prd and uat dashboards:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.commander.rotate-logs</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/sh</string>
    <string>-c</string>
    <string>S=$HOME/dev/commander/prd/scripts/rotate_dashboard_logs.py; P=$HOME/dev/commander/prd/venv/bin/python; $P $S $HOME/dev/commander/.commander; $P $S $HOME/dev/commander/uat/.commander</string>
  </array>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key><integer>2</integer>
    <key>Minute</key><integer>0</integer>
  </dict>
</dict>
</plist>
```

The first directory is the prd dashboard's log dir, the second the uat
dashboard's; point them at wherever each plist writes its `StandardOutPath`.
