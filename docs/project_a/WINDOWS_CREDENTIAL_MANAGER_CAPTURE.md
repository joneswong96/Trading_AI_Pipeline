# Windows Credential Manager capture token boundary

The local capture token is a current-user Windows Generic Credential with target
`ProjectA/CaptureToken`. Its value is never stored in `.env`, repository files,
or persistent user/machine environment variables.

`project_a_capture_service.secure_launcher` reads the credential only into
memory, supplies it only to the capture child environment, and starts the fixed
`python -m project_a_capture_service serve` entrypoint without a secret-bearing
command line. `status`, `create`, `launch`, authenticated health, and the
separately explicit `delete` command emit only non-secret status words.

Credential deletion is not a normal rollback step and requires separate Jones
approval unless immediate deletion is required to contain confirmed exposure.
