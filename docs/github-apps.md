# GitHub Apps for the team workflows

Three [workflows](workflows.md) use a GitHub App, each its own, kept apart in its own environment. All three are optional until you need the workflow.

Each environment holds secrets of the same names, so the names alone do not say which App a secret belongs to. The environment does.

- `CI_APP_CLIENT_ID`: the App's client ID
- `CI_APP_PRIVATE_KEY`: its private key

Each workflow's header repeats the steps for its own App, so a brain's copy describes itself at the km version it pins.

| Workflow | Environment | App permissions | Installed on | Needed |
| --- | --- | --- | --- | --- |
| `bump-mounted-pins` | `mounted-pins` | Contents: read, Actions: read | the owner of the brain, for the mounted repositories (or all) | before the first mount; until then the workflow does nothing |
| `automerge` | `automerge` | Contents: read and write (a merge needs no more) | this brain only | optional; without it the merge starts no workflow |
| `signoff` (from 1.28.0) | `signoff` | Checks: read and write | this brain only | for the [approval bot](sign-off.md#the-approval-bot); its App ID goes into the repository variable `KM_SIGNOFF_APP_ID` |

## Steps

Set each one up in this order:

1. Create the GitHub App with the permissions in the table, install it as the table says, and generate a private key. Never give one App both roles: the read App reaches the mounted repositories, the write App only this brain.
2. In a private repository, environments need a paid GitHub plan. Settings, Environments, New environment, named as in the table. Deployment branches: selected branches, the default branch only (`main` for `mounted-pins`, as its workflow names it). Create it before the workflow first names it: GitHub creates a missing environment on a workflow's first run, open to every branch. For an existing one, check its branches first.
3. In that environment, add the secrets `CI_APP_CLIENT_ID` and `CI_APP_PRIVATE_KEY` of that workflow's App.
4. Set what the workflow itself still needs:

| Workflow | Still needed |
| --- | --- |
| `bump-mounted-pins` | Settings, Actions, General: "Allow GitHub Actions to create and approve pull requests". And in the ruleset or branch protection of `main`: "Require approval of the most recent reviewable push", so a commit that someone pushes onto the bump branch needs a review by someone else. |
| `automerge` | The repository variable `KM_AUTOMERGE_APP` set to `1`, beside `KM_AUTOMERGE`, which switches automerge on. Unset, no job names the environment. Leave the App off the bypass list of the default branch, else its merges bypass the rules too. |
| `signoff` | The `people` map in `schema.local.yaml` and the repository variable `KM_SIGNOFF_APP_ID` set to the App's ID. You may make `km/signoff` a required check: read [Making km/signoff a required check](sign-off.md#making-kmsignoff-a-required-check) first. |

## Check it

`km doctor` notes a missing `mounted-pins` environment in a brain with mounts. It also notes any of these environments that is open to more than the default branch.
