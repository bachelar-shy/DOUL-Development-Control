# DOUL Development Control
Private source repository for DOUL's Symphony-style supervisor and Herdr integration.
Reference: https://github.com/openai/symphony/blob/main/SPEC.md
This is a tailored implementation, not the official Elixir reference binary.
Python standard library; Herdr CLI and authenticated GitHub CLI on trusted host.
Copy config.example.json to config.json and set approved private repo, owner identity and exact isolated terminals. Keep config.json, local database, credentials and logs out of git. Run python3 -m unittest -v test_manager.
Current features: persistent SQLite task queue, explicit local task approval, dependency scheduling, quotas and lead succession, state monitoring, bounded retries, exact GitHub CI lookup, owner-only read-only dashboard. No arbitrary CI shell, Docker socket access or automatic production deployment.
Run manager.py serve through a host-specific service; use local CLI to add tasks, pause, resume, and inspect status. See manager.py --help.

A host may schedule backup.py daily to create consistency-checked SQLite state snapshots (14 most recent retained). These backups remain private on the same host; use a separate protected backup target for disaster recovery. Never restore over the live database without stopping the supervisor and reviewing active claims.

Resource admission: no fixed concurrency limit. The scheduler estimates additional task slots from Mac CPU load and memory-pressure free percentage, reserves 20% CPU and 25% memory by default, and budgets one CPU-load unit and 1 GiB per new task. It still checks quota, task dependencies, terminal identity and overlapping workspaces; low/unavailable telemetry pauses new starts, not active work. Values are conservative initial estimates, not measured per-agent memory. See resource_policy in config.example.json. Status JSON exposes resource_budget.
