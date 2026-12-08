# Private CI on the owner's Docker Desktop runner

This repository is private during foundation work. GitHub-hosted private Actions
minutes were exhausted; the workflow is routed to a repository-scoped Linux x64
runner with the existing custom label `diogo-linux-container`. It automatically
selects a standard GitHub-hosted runner after publication. Use only trusted
collaborators while the local runner is attached. This is not a security sandbox.

## Register once

Use Docker Desktop in Linux container mode. The official image version matches
the existing ai-agent-skills runner setup. Use a separate named volume and
container for this repository; registration state cannot be shared across
repositories. No Docker socket, host bind mount, or provider credential is
required for these checks.

Open the repository's [runner settings](https://github.com/DiogoRibeiro7/medium-research-lab/settings/actions/runners).
If a matching online runner already exists, do not create a duplicate.
Otherwise choose New self-hosted runner, Linux x64, and obtain a fresh registration
token. Run these commands from PowerShell or WSL with Docker Desktop running:

```bash
docker volume create diogo-ghrunner-medium-research-lab
docker run --rm -it -v diogo-ghrunner-medium-research-lab:/home/runner -w /home/runner --entrypoint ./config.sh ghcr.io/actions/actions-runner:2.338.2 --url https://github.com/DiogoRibeiro7/medium-research-lab --name Lenovo-Medium-Research-Docker --labels diogo-linux-container --work _work
```

Paste the token at the interactive prompt, never in the terminal command,
repository or chat. Accept the default runner group if prompted.

```bash
docker run --rm -v diogo-ghrunner-medium-research-lab:/home/runner -w /home/runner --entrypoint /bin/sh ghcr.io/actions/actions-runner:2.338.2 -c 'mkdir -p _work/_temp _work/_tool'
docker run -d --init --restart unless-stopped --name diogo-gh-medium-research-runner -e RUNNER_TOOL_CACHE=/home/runner/_work/_tool -e TMPDIR=/home/runner/_work/_temp -v diogo-ghrunner-medium-research-lab:/home/runner -w /home/runner --entrypoint ./run.sh ghcr.io/actions/actions-runner:2.338.2
docker logs --tail 50 diogo-gh-medium-research-runner
```

Confirm the runner shows Idle in GitHub settings before submitting a PR.
If it was already registered, start its existing container instead.
A laptop shutdown or stopped Docker Desktop makes the runner unavailable.

## Dependency lock

Generate and check the lock once using Poetry 2.2.1 in a checked-out branch:

```bash
poetry lock --no-interaction
poetry check --lock
git add poetry.lock
git commit -m "Lock research dependencies"
git push
```

Alternatively, the existing bootstrap step can produce the lock artifact
during the first successful CI run. Review and commit it. The temporary
bootstrap and upload steps should then be removed in a reviewed change.

## CI budget and public release

Keep the existing single validation job and five-minute execution limit.
On the persistent private runner, dependency caches are local rather than
uploaded to GitHub. Hosted CI can use the normal pip cache.

Before changing repository visibility, stop the dedicated local container,
remove its registration in GitHub Settings, and confirm the repository has no
self-hosted runner attached. Only then make the repository public. A workflow
condition is not a sufficient security boundary against arbitrary public fork
code. Keep the volume protected; do not delete it until retirement is verified.

GitHub documentation:
[Billing and usage](https://docs.github.com/en/actions/concepts/billing-and-usage),
[Secure use](https://docs.github.com/en/actions/reference/security/secure-use).
