# PostgreSQL backup and restore

Backups contain private business data and password hashes. Store them outside
the repository in encrypted, access-controlled storage; restrict access to
authorized operators, protect any copies, and test restoration regularly.
Choose a retention and backup frequency appropriate to the recovery point
objective; at least daily backups and a tested off-site copy are a starting
point, not a substitute for a production recovery policy.

The following local Compose example creates a PostgreSQL custom-format backup.
Run it from the project directory in PowerShell, with Docker running. Set the
destination to a **new** file in a private directory outside the repository.
The Compose database account needs permission to read all application tables;
the restore account needs permission to create the objects. The temporary
container file also contains sensitive data.

```powershell
$backup = 'C:\private-backups\fleet-backup.dump'
if (Test-Path -LiteralPath $backup) { throw 'Backup destination already exists' }
docker compose exec -T db sh -c 'umask 077; test ! -e /tmp/fleet-backup.dump && pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --no-owner --no-acl -f /tmp/fleet-backup.dump'
if ($LASTEXITCODE -ne 0) { throw 'Backup failed; inspect the temporary file before retrying' }
docker compose cp db:/tmp/fleet-backup.dump $backup
if ($LASTEXITCODE -ne 0) { throw 'Copy failed; keep the temporary backup until investigated' }
docker compose exec -T db rm /tmp/fleet-backup.dump
if ($LASTEXITCODE -ne 0) { throw 'Could not remove the temporary container backup' }
```

Set and verify restrictive ACLs on the destination directory **before**
creating the backup. A dump is a consistent database snapshot, but separate
count or fingerprint checks against a live database can differ if writes
occur between checks. Use a maintenance window or coordinated snapshot when
exact comparisons are required.

## Test restoration in a separate disposable database

Never restore over the development or production database merely to test a
backup. The example below uses an explicitly named, network-isolated temporary
PostgreSQL container with an in-memory data directory. `trust` authentication
is acceptable only for this disposable container with `--network none`; do not
use it for a reachable or persistent database. Check that the name is unused.

```powershell
$restore = 'fleet-disposable-restore'
if (docker ps -a --filter "name=^/$restore$" --format '{{.Names}}') {
  throw 'Restore container name already exists'
}
docker run -d --name $restore --network none --tmpfs /var/lib/postgresql/data:rw -e POSTGRES_HOST_AUTH_METHOD=trust postgres:16-alpine
if ($LASTEXITCODE -ne 0) { throw 'Could not create restore container' }
$ready = $false
for ($i = 0; $i -lt 60; $i++) {
  docker exec $restore pg_isready -U postgres
  if ($LASTEXITCODE -eq 0) { $ready = $true; break }
  Start-Sleep -Seconds 1
}
if (-not $ready) { throw 'Restore database did not become ready' }
docker cp $backup "${restore}:/tmp/fleet-backup.dump"
if ($LASTEXITCODE -ne 0) { throw 'Backup copy failed' }
docker exec $restore pg_restore -U postgres -d postgres --exit-on-error --no-owner --no-acl /tmp/fleet-backup.dump
if ($LASTEXITCODE -ne 0) { throw 'Restore failed; inspect securely' }
docker exec $restore psql -U postgres -d postgres -c 'SELECT version_num FROM alembic_version'
docker exec $restore psql -U postgres -d postgres -c "SELECT count(*) FROM pg_constraint WHERE contype = 'f' AND NOT convalidated"
```

Verify schema, revision, table counts, relevant deterministic fingerprints,
foreign-key validation, and application connectivity against the source
snapshot without publishing records or hashes. The foreign-key query should
return zero unvalidated constraints. Only after verification, remove the
explicitly named disposable container with `docker rm -f fleet-disposable-restore`.
Never remove the development volume.

A database dump does not preserve external secrets, application images,
container configuration, or data written after its snapshot. Recovery requires
compatible PostgreSQL and application versions, secure configuration, and a
planned migration/rollback procedure. Practice a full recovery independently
before relying on it in production.
